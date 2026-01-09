import functools
import logging

from kubernetes import client
from kubernetes import config as kubernetes_config

from metta.app_backend.job_runner.config import (
    JOB_NAMESPACE,
    LABEL_APP,
    LABEL_APP_VALUE,
    LABEL_JOB_ID,
    get_dispatch_config,
)
from metta.app_backend.models.job_request import JobRequest, JobType

logger = logging.getLogger(__name__)

ARGO_GROUP = "argoproj.io"
ARGO_VERSION = "v1alpha1"
ARGO_PLURAL = "workflows"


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


def dispatch_job(job: JobRequest) -> str:
    if job.job_type == JobType.episode:
        return create_episode_workflow(job)
    raise ValueError(f"Unknown job type: {job.job_type}")


def create_episode_workflow(job: JobRequest) -> str:
    cfg = get_dispatch_config()
    custom_api = _get_k8s_client()
    workflow_name = f"episode-{job.id.hex[:8]}"

    labels = {
        LABEL_APP: LABEL_APP_VALUE,
        LABEL_JOB_ID: str(job.id),
    }

    tolerations = None
    node_selector = None
    service_account = None
    volume_mounts = []
    volumes = []

    if cfg.LOCAL_DEV:
        if cfg.LOCAL_DEV_MOUNTS:
            for i, mount in enumerate(cfg.LOCAL_DEV_MOUNTS.split(",")):
                parts = mount.strip().split(":")
                if len(parts) != 2:
                    logger.warning(f"Invalid mount format: {mount}, expected 'host:container'")
                    continue
                host_path, container_path = parts
                vol_name = f"local-mount-{i}"
                volumes.append({
                    "name": vol_name,
                    "hostPath": {"path": host_path},
                })
                volume_mounts.append({
                    "name": vol_name,
                    "mountPath": container_path,
                })
    else:
        tolerations = [{
            "key": "workload-type",
            "operator": "Equal",
            "value": "jobs",
            "effect": "NoSchedule",
        }]
        node_selector = {"workload-type": "jobs"}
        service_account = "episode-runner"

    env = [
        {"name": "STATS_SERVER_URI", "value": cfg.STATS_SERVER_URI},
        {"name": "MACHINE_TOKEN", "value": cfg.MACHINE_TOKEN},
    ]
    if cfg.LOCAL_DEV and cfg.LOCAL_DEV_AWS_PROFILE:
        env.append({"name": "AWS_PROFILE", "value": cfg.LOCAL_DEV_AWS_PROFILE})

    workflow = {
        "apiVersion": f"{ARGO_GROUP}/{ARGO_VERSION}",
        "kind": "Workflow",
        "metadata": {
            "name": workflow_name,
            "namespace": JOB_NAMESPACE,
            "labels": labels,
        },
        "spec": {
            "entrypoint": "main",
            "activeDeadlineSeconds": 3600,
            "ttlStrategy": {
                "secondsAfterCompletion": 3600,
                "secondsAfterSuccess": 3600,
                "secondsAfterFailure": 3600,
            },
            "serviceAccountName": service_account,
            "templates": [{
                "name": "main",
                "container": {
                    "name": "worker",
                    "image": cfg.EPISODE_RUNNER_IMAGE,
                    "imagePullPolicy": "IfNotPresent" if cfg.LOCAL_DEV else "Always",
                    "command": [
                        "uv", "run", "--no-sync", "python", "-m",
                        "metta.sim.single_episode_runner", str(job.id),
                    ],
                    "env": env,
                    "volumeMounts": volume_mounts or None,
                    "resources": {
                        "requests": {
                            "cpu": "3",
                            "memory": "8Gi" if cfg.LOCAL_DEV else "16Gi",
                        },
                        "limits": {
                            "cpu": "4",
                            "memory": "12Gi" if cfg.LOCAL_DEV else "24Gi",
                        },
                    },
                },
                "tolerations": tolerations,
                "nodeSelector": node_selector,
            }],
            "volumes": volumes or None,
        },
    }

    custom_api.create_namespaced_custom_object(
        group=ARGO_GROUP,
        version=ARGO_VERSION,
        namespace=JOB_NAMESPACE,
        plural=ARGO_PLURAL,
        body=workflow,
    )
    logger.info(f"Created Argo Workflow {workflow_name} for job {job.id}")
    return workflow_name
