import functools
import logging
import time
from typing import Any, Literal, TypedDict
from uuid import UUID

from kubernetes import client, watch
from kubernetes import config as kubernetes_config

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

ARGO_GROUP = "argoproj.io"
ARGO_VERSION = "v1alpha1"
ARGO_PLURAL = "workflows"

WorkflowPhase = Literal["Pending", "Running", "Succeeded", "Failed", "Error"]


class WorkflowStatus(TypedDict, total=False):
    phase: WorkflowPhase
    message: str
    startedAt: str
    finishedAt: str


class WorkflowMetadata(TypedDict, total=False):
    name: str
    namespace: str
    labels: dict[str, str]
    resourceVersion: str


class Workflow(TypedDict, total=False):
    metadata: WorkflowMetadata
    status: WorkflowStatus


class WorkflowWatchEvent(TypedDict):
    type: Literal["ADDED", "MODIFIED", "DELETED", "BOOKMARK", "ERROR"]
    object: Workflow


@functools.cache
def _get_k8s_client() -> client.CustomObjectsApi:
    cfg = get_dispatch_config()
    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        kubernetes_config.load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
    else:
        kubernetes_config.load_incluster_config()
    return client.CustomObjectsApi()


def run_watcher():
    cfg = get_dispatch_config()
    _get_k8s_client()

    start_health_server()

    stats_client = StatsClient(backend_url=cfg.STATS_SERVER_URI, machine_token=cfg.MACHINE_TOKEN)
    stats_client._validate_authenticated()
    logger.info(f"Argo watcher started: stats_server_uri={cfg.STATS_SERVER_URI}, namespace={JOB_NAMESPACE}")

    last_reconcile = 0.0

    try:
        while True:
            try:
                _watch_workflows(stats_client)

                now = time.monotonic()
                if now - last_reconcile >= RECONCILE_INTERVAL_SECONDS:
                    _reconcile_stale_jobs(stats_client)
                    last_reconcile = now
            except Exception as e:
                logger.error(f"Watch error, restarting: {e}", exc_info=True)
                time.sleep(1)
    finally:
        stats_client.close()


def _watch_workflows(stats_client: StatsClient):
    label_selector = f"{LABEL_APP}={LABEL_APP_VALUE}"
    custom_api = _get_k8s_client()

    workflow_list: dict[str, Any] = custom_api.list_namespaced_custom_object(
        group=ARGO_GROUP,
        version=ARGO_VERSION,
        namespace=JOB_NAMESPACE,
        plural=ARGO_PLURAL,
        label_selector=label_selector,
    )

    resource_version = workflow_list.get("metadata", {}).get("resourceVersion")
    if not resource_version:
        logger.error(f"Invalid workflow list: {workflow_list}")
        return

    for workflow in workflow_list.get("items", []):
        _handle_workflow_state(stats_client, workflow)

    logger.info(f"Starting workflow watch from resourceVersion={resource_version}")
    update_heartbeat()

    w = watch.Watch()
    for event in w.stream(
        custom_api.list_namespaced_custom_object,
        group=ARGO_GROUP,
        version=ARGO_VERSION,
        namespace=JOB_NAMESPACE,
        plural=ARGO_PLURAL,
        label_selector=label_selector,
        resource_version=resource_version,
        timeout_seconds=WATCH_TIMEOUT_SECONDS,
    ):
        update_heartbeat()
        event_type = event["type"]
        workflow: Workflow = event["object"]
        if event_type in ("ADDED", "MODIFIED"):
            _handle_workflow_state(stats_client, workflow)
        elif event_type == "DELETED":
            _handle_workflow_deleted(stats_client, workflow)


@trace("tournament.job.reconcile")
def _reconcile_stale_jobs(stats_client: StatsClient):
    label_selector = f"{LABEL_APP}={LABEL_APP_VALUE}"
    custom_api = _get_k8s_client()

    try:
        workflow_list: dict[str, Any] = custom_api.list_namespaced_custom_object(
            group=ARGO_GROUP,
            version=ARGO_VERSION,
            namespace=JOB_NAMESPACE,
            plural=ARGO_PLURAL,
            label_selector=label_selector,
        )
    except Exception as e:
        logger.error(f"Failed to list workflows for reconciliation: {e}")
        return

    active_job_ids: set[UUID] = set()
    for workflow in workflow_list.get("items", []):
        info = _get_workflow_info(workflow)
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
            logger.warning(f"Reconciliation: job {job.id} marked {job.status} but no workflow found, marking failed")
            _update_job_status(stats_client, job.id, JobStatus.failed, error="Workflow not found (reconciliation)")
            stale_count += 1

    if stale_count > 0:
        logger.info(f"Reconciliation complete: marked {stale_count} stale jobs as failed")


def _get_workflow_info(workflow: Workflow) -> tuple[UUID, str] | None:
    metadata = workflow.get("metadata", {})
    labels = metadata.get("labels", {})
    job_id_str = labels.get(LABEL_JOB_ID)
    if not job_id_str:
        return None
    return UUID(job_id_str), metadata.get("name", "unknown")


@trace("tournament.job.status_update")
def _handle_workflow_state(stats_client: StatsClient, workflow: Workflow):
    info = _get_workflow_info(workflow)
    if not info:
        return

    job_id, workflow_name = info
    status = workflow.get("status", {})
    phase = status.get("phase")

    if phase == "Succeeded":
        _update_job_status(stats_client, job_id, JobStatus.completed)
        logger.info(f"Job {job_id} completed (workflow {workflow_name})")
    elif phase in ("Failed", "Error"):
        error = status.get("message") or f"Workflow {phase.lower()}"
        _update_job_status(stats_client, job_id, JobStatus.failed, error=error)
        logger.info(f"Job {job_id} failed (workflow {workflow_name}): {error}")
    elif phase == "Running":
        _update_job_status(stats_client, job_id, JobStatus.running, worker=workflow_name)
        logger.debug(f"Job {job_id} running (workflow {workflow_name})")
    elif phase == "Pending":
        logger.debug(f"Job {job_id} pending (workflow {workflow_name})")


def _handle_workflow_deleted(stats_client: StatsClient, workflow: Workflow):
    info = _get_workflow_info(workflow)
    if not info:
        return

    status = workflow.get("status", {})
    phase = status.get("phase")
    if phase in ("Succeeded", "Failed", "Error"):
        return

    job_id, workflow_name = info
    _update_job_status(stats_client, job_id, JobStatus.failed, error="Workflow deleted unexpectedly")
    logger.warning(f"Job {job_id} failed: workflow {workflow_name} deleted unexpectedly")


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
            if error and not current.error:
                stats_client.update_job(job_id, JobRequestUpdate(error=error))
            return
        stats_client.update_job(job_id, JobRequestUpdate(status=status, error=error, worker=worker))
    except Exception as e:
        logger.error(f"Failed to update job {job_id} status to {status}: {e}")


if __name__ == "__main__":
    init_logging()
    suppress_noisy_logs()
    init_otel_tracing(service_name="argo-job-watcher")
    run_watcher()
