import functools
import logging
import time
from typing import Literal, TypedDict
from uuid import UUID

from kubernetes import (
    client,
    watch,  # type: ignore[attr-defined]
)
from kubernetes import config as kubernetes_config
from kubernetes.client.rest import ApiException
from opentelemetry import trace as otel_trace

from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.health_server import start_health_server, update_heartbeat
from metta.app_backend.job_runner.config import (
    JOB_NAMESPACE,
    LABEL_APP,
    LABEL_APP_VALUE,
    LABEL_JOB_ID,
    get_dispatch_config,
)
from metta.app_backend.models.job_request import JobRequestUpdate, JobStatus
from metta.common.otel.tracing import init_otel_tracing, trace
from metta.common.util.log_config import init_logging, suppress_noisy_logs

logger = logging.getLogger(__name__)

WATCH_TIMEOUT_SECONDS = 30
RECONCILE_INTERVAL_SECONDS = 60


@functools.cache
def _get_k8s_clients() -> tuple[client.CoreV1Api, client.BatchV1Api]:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        kubernetes_config.load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
    else:
        kubernetes_config.load_incluster_config()
    return client.CoreV1Api(), client.BatchV1Api()


# ADDED: Job created
# MODIFIED: Job state changed (status updates)
# DELETED: Job removed from cluster
# BOOKMARK: Internal watch checkpoint (no actual change, just resourceVersion update)
# ERROR: Watch stream error
K8sJobWatchEventType = Literal["ADDED", "MODIFIED", "DELETED", "BOOKMARK", "ERROR"]


class K8sJobWatchEvent(TypedDict):
    type: K8sJobWatchEventType
    object: client.V1Job


def run_watcher():
    cfg = get_dispatch_config()
    _get_k8s_clients()

    start_health_server()

    stats_client = StatsClient(backend_url=cfg.STATS_SERVER_URI, machine_token=cfg.MACHINE_TOKEN)
    stats_client._validate_authenticated()
    logger.info(f"Watcher started: stats_server_uri={cfg.STATS_SERVER_URI}, namespace={JOB_NAMESPACE}")

    last_reconcile = 0.0

    try:
        while True:
            try:
                _watch_jobs(stats_client)

                now = time.monotonic()
                if now - last_reconcile >= RECONCILE_INTERVAL_SECONDS:
                    _reconcile_stale_jobs(stats_client)
                    last_reconcile = now
            except Exception as e:
                logger.error(f"Watch error, restarting: {e}", exc_info=True)
                time.sleep(1)
    finally:
        stats_client.close()


def _watch_jobs(stats_client: StatsClient):
    label_selector = f"{LABEL_APP}={LABEL_APP_VALUE}"
    _, batch_v1 = _get_k8s_clients()

    job_list = batch_v1.list_namespaced_job(namespace=JOB_NAMESPACE, label_selector=label_selector)
    if not job_list.metadata or not job_list.metadata.resource_version:
        logger.error(f"Invalid job list: {job_list}")
        return

    for k8s_job in job_list.items:
        _handle_job_state(stats_client, k8s_job)

    resource_version = job_list.metadata.resource_version
    logger.info(f"Starting job watch from resourceVersion={resource_version}")
    update_heartbeat()

    w = watch.Watch()
    event: K8sJobWatchEvent
    for event in w.stream(  # type: ignore[assignment]
        batch_v1.list_namespaced_job,
        namespace=JOB_NAMESPACE,
        label_selector=label_selector,
        resource_version=resource_version,
        timeout_seconds=WATCH_TIMEOUT_SECONDS,
    ):
        update_heartbeat()
        event_type, k8s_job = event["type"], event["object"]
        if event_type in ("ADDED", "MODIFIED"):
            _handle_job_state(stats_client, k8s_job)
        elif event_type == "DELETED":
            _handle_job_deleted(stats_client, k8s_job)


@trace("tournament.job.reconcile")
def _reconcile_stale_jobs(stats_client: StatsClient):
    """Check for jobs marked running that have no corresponding K8s job."""
    _, batch_v1 = _get_k8s_clients()
    label_selector = f"{LABEL_APP}={LABEL_APP_VALUE}"

    try:
        k8s_jobs = batch_v1.list_namespaced_job(namespace=JOB_NAMESPACE, label_selector=label_selector)
    except Exception as e:
        logger.error(f"Failed to list k8s jobs for reconciliation: {e}")
        return

    active_job_ids: set[UUID] = set()
    for k8s_job in k8s_jobs.items:
        info = _get_job_info(k8s_job)
        if info:
            active_job_ids.add(info[0])

    try:
        running_jobs = stats_client.list_jobs(statuses=[JobStatus.running, JobStatus.dispatched])
    except Exception as e:
        logger.error(f"Failed to list running jobs for reconciliation: {e}")
        return

    stale_count = 0
    for job in running_jobs:
        if job.id not in active_job_ids:
            logger.warning(f"Reconciliation: job {job.id} marked {job.status} but no k8s job found, marking failed")
            _update_job_status(stats_client, job.id, JobStatus.failed, error="K8s job not found (reconciliation)")
            stale_count += 1

    if stale_count > 0:
        logger.info(f"Reconciliation complete: marked {stale_count} stale jobs as failed")


def _get_job_info(k8s_job: client.V1Job) -> tuple[UUID, str] | None:
    if not k8s_job.metadata or not k8s_job.metadata.labels:
        return None
    job_id_str = k8s_job.metadata.labels.get(LABEL_JOB_ID)
    if not job_id_str:
        return None
    return UUID(job_id_str), k8s_job.metadata.name or "unknown"


def _is_job_complete(k8s_job: client.V1Job) -> bool:
    if not k8s_job.status or not k8s_job.status.conditions:
        return False
    return any(c.type == "Complete" and c.status == "True" for c in k8s_job.status.conditions)


def _is_job_failed(k8s_job: client.V1Job) -> bool:
    if not k8s_job.status or not k8s_job.status.conditions:
        return False
    return any(c.type == "Failed" and c.status == "True" for c in k8s_job.status.conditions)


def _get_job_error(k8s_job: client.V1Job) -> str:
    if k8s_job.status and k8s_job.status.conditions:
        for c in k8s_job.status.conditions:
            if c.type == "Failed" and c.status == "True":
                if c.message:
                    return c.message
                if c.reason:
                    return c.reason
    return "Job failed"


@trace("tournament.job.status_update")
def _handle_job_state(stats_client: StatsClient, k8s_job: client.V1Job):
    info = _get_job_info(k8s_job)
    if not info:
        return

    job_id, k8s_job_name = info

    span = otel_trace.get_current_span()
    if span.is_recording():
        span.set_attribute("job.id", str(job_id))
        span.set_attribute("k8s_job.name", k8s_job_name)

    if _is_job_complete(k8s_job):
        _update_job_status(stats_client, job_id, JobStatus.completed)
        _delete_k8s_job(k8s_job_name)
        logger.info(f"Job {job_id} completed (k8s job {k8s_job_name})")
    elif _is_job_failed(k8s_job):
        error = _get_job_error(k8s_job)
        _update_job_status(stats_client, job_id, JobStatus.failed, error=error)
        _delete_k8s_job(k8s_job_name)
        logger.info(f"Job {job_id} failed (k8s job {k8s_job_name}): {error}")
    elif k8s_job.status and k8s_job.status.active:
        _update_job_status(stats_client, job_id, JobStatus.running, worker=k8s_job_name)
        logger.debug(f"Job {job_id} running (k8s job {k8s_job_name})")


def _handle_job_deleted(stats_client: StatsClient, k8s_job: client.V1Job):
    info = _get_job_info(k8s_job)
    if not info:
        return

    if _is_job_complete(k8s_job) or _is_job_failed(k8s_job):
        return

    job_id, k8s_job_name = info
    _update_job_status(stats_client, job_id, JobStatus.failed, error="K8s job deleted unexpectedly")
    logger.warning(f"Job {job_id} failed: k8s job {k8s_job_name} deleted unexpectedly")


def _delete_k8s_job(job_name: str):
    try:
        _, batch_v1 = _get_k8s_clients()
        batch_v1.delete_namespaced_job(name=job_name, namespace=JOB_NAMESPACE, propagation_policy="Background")
    except ApiException as e:
        if e.status == 404:
            logger.debug(f"K8s job {job_name} already deleted")
        else:
            logger.error(f"Failed to delete k8s job {job_name}: {e}")
    except Exception as e:
        logger.error(f"Failed to delete k8s job {job_name}: {e}")


def _update_job_status(
    stats_client: StatsClient,
    job_id: UUID,
    status: JobStatus,
    error: str | None = None,
    worker: str | None = None,
):
    try:
        current = stats_client.get_job(job_id)
        if current.status == status:
            return
        if current.status in (JobStatus.completed, JobStatus.failed):
            # Job already in terminal state, but still update error if we have one (e.g., OOMKilled)
            if error and not current.error:
                stats_client.update_job(job_id, JobRequestUpdate(error=error))
            return
        stats_client.update_job(job_id, JobRequestUpdate(status=status, error=error, worker=worker))
    except Exception as e:
        logger.error(f"Failed to update job {job_id} status to {status}: {e}")


if __name__ == "__main__":
    init_logging()
    suppress_noisy_logs()
    init_otel_tracing(service_name="job-watcher")
    run_watcher()
