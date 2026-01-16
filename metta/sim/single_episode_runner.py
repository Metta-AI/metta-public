import json
import logging
import os
import subprocess
import sys
import tempfile
import uuid
from uuid import UUID

import requests
from alo.rollout import PureSingleEpisodeJob, PureSingleEpisodeResult, SingleEpisodeJob

from metta.app_backend.clients.stats_client import StatsClient
from metta.app_backend.models.job_request import JobRequestUpdate
from metta.common.auth.auth_config_reader_writer import observatory_auth_config
from metta.common.util.log_config import init_logging, suppress_noisy_logs
from metta.rl.metta_scheme_resolver import MettaSchemeResolver
from metta.sim.handle_results import write_single_episode_to_observatory
from mettagrid.policy.prepare_policy_spec import download_policy_spec_from_s3_as_zip
from mettagrid.util.file import copy_data, read
from mettagrid.util.uri_resolvers.schemes import parse_uri, resolve_uri

logger = logging.getLogger(__name__)


def _localize_policy_uris(policy_uris: list[str]) -> list[str]:
    local_uris: list[str] = []
    for uri in policy_uris:
        resolved = resolve_uri(uri)
        if resolved.scheme == "file":
            if resolved.local_path is None or not resolved.local_path.exists():
                raise FileNotFoundError(f"Policy path does not exist: {uri}")
            local_uris.append(resolved.local_path.as_uri())
            continue
        if resolved.scheme == "s3":
            local_path = download_policy_spec_from_s3_as_zip(
                resolved.canonical,
                remove_downloaded_copy_on_exit=True,
            )
            local_uris.append(local_path.as_uri())
            continue
        raise ValueError(f"Unsupported policy URI for sandboxed run: {uri}")
    return local_uris


def load_job_spec_from_url(url: str) -> dict:
    response = requests.get(url)
    response.raise_for_status()
    return response.json()


def upload_results_to_url(url: str, results: dict) -> None:
    response = requests.put(
        url,
        data=json.dumps(results),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()


def main():
    job_spec_uri = os.environ.get("JOB_SPEC_URI")
    results_uri = os.environ.get("RESULTS_URI")
    replay_uri = os.environ.get("REPLAY_URI")

    if job_spec_uri:
        run_with_presigned_urls(job_spec_uri, results_uri, replay_uri)
        return

    if len(sys.argv) < 2:
        print("Usage: python -m metta.sim.single_episode_runner <job_id>")
        print("Or set JOB_SPEC_URI, RESULTS_URI, REPLAY_URI env vars")
        sys.exit(1)

    job_id = UUID(sys.argv[1])
    run_with_observatory(job_id)


def run_with_presigned_urls(job_spec_uri: str, results_uri: str | None, replay_uri: str | None):
    logger.info(f"Running with presigned URLs: spec={job_spec_uri[:50]}...")

    job_data = load_job_spec_from_url(job_spec_uri)
    job = SingleEpisodeJob.model_validate(job_data)

    local_results_uri = "file://results.json"
    local_replay_uri = "file://replay.json.z" if replay_uri else None

    with tempfile.NamedTemporaryFile(delete=True) as temp_file:
        pure_job_spec = {
            "job": PureSingleEpisodeJob(
                policy_uris=job.policy_uris,
                assignments=job.assignments,
                env=job.env,
                results_uri=local_results_uri,
                replay_uri=local_replay_uri,
                seed=job.seed,
                max_action_time_ms=job.max_action_time_ms,
            ).model_dump(),
            "device": "cpu",
            "allow_network": True,
        }
        temp_file.write(json.dumps(pure_job_spec).encode("utf-8"))
        temp_file.flush()
        result = subprocess.run(
            [sys.executable, "-m", "metta.sim.pure_single_episode_runner", temp_file.name],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            if result.returncode < 0:
                signal_num = -result.returncode
                raise RuntimeError(f"Killed by signal {signal_num}")
            error_output = result.stderr or result.stdout or "No output"
            if len(error_output) > 200000:
                error_output = error_output[:200000] + "\n... (truncated)"
            raise RuntimeError(f"pure_single_episode_runner failed (exit {result.returncode}):\n{error_output}")

    results = PureSingleEpisodeResult.model_validate_json(read(local_results_uri))

    if results_uri:
        upload_results_to_url(results_uri, results.model_dump())
        logger.info("Uploaded results to presigned URL")

    if replay_uri and local_replay_uri:
        with open("replay.json.z", "rb") as f:
            replay_data = f.read()
        response = requests.put(
            replay_uri,
            data=replay_data,
            headers={"Content-Type": "application/x-compress"},
        )
        response.raise_for_status()
        logger.info("Uploaded replay to presigned URL")

    logger.info("Job completed successfully")


def run_with_observatory(job_id: UUID):
    observatory_auth_config.save_token(os.environ["MACHINE_TOKEN"], os.environ["STATS_SERVER_URI"])

    stats_client = StatsClient.create(os.environ["STATS_SERVER_URI"])

    try:
        job_data = stats_client.get_job(job_id)
        logger.info(f"Started job {job_id}")

        job = SingleEpisodeJob.model_validate(job_data.job)

        local_results_uri = "file://results.json"
        local_replay_uri = "file://replay.json.z" if job.replay_uri else None
        local_policy_uris = _localize_policy_uris(job.policy_uris)

        with tempfile.NamedTemporaryFile(delete=True) as temp_file:
            pure_job_spec = {
                "job": PureSingleEpisodeJob(
                    policy_uris=local_policy_uris,
                    assignments=job.assignments,
                    env=job.env,
                    results_uri=local_results_uri,
                    replay_uri=local_replay_uri,
                    seed=job.seed,
                    max_action_time_ms=job.max_action_time_ms,
                ).model_dump(),
                "device": "cpu",
                "allow_network": False,
            }
            temp_file.write(json.dumps(pure_job_spec).encode("utf-8"))
            temp_file.flush()
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "alo.pure_single_episode_runner",
                    temp_file.name,
                ],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                if result.returncode < 0:
                    signal_num = -result.returncode
                    raise RuntimeError(f"Killed by signal {signal_num}")
                error_output = result.stderr or result.stdout or "No output"
                if len(error_output) > 200000:
                    error_output = error_output[:200000] + "\n... (truncated)"
                raise RuntimeError(f"alo.pure_single_episode_runner failed (exit {result.returncode}):\n{error_output}")

        for src, dest, content_type in [
            (local_replay_uri, job.replay_uri, "application/x-compress"),
            (local_results_uri, job.results_uri, "application/json"),
        ]:
            if dest is not None:
                copy_data(src, dest, content_type=content_type)

        results = PureSingleEpisodeResult.model_validate_json(read(local_results_uri))

        policy_version_ids: list[uuid.UUID | None] = []
        stats_server_uri = os.environ["STATS_SERVER_URI"]
        for policy_uri in job.policy_uris:
            parsed = parse_uri(policy_uri, allow_none=False)
            if parsed.scheme != "metta":
                policy_version_ids.append(None)
            else:
                policy_version = MettaSchemeResolver(stats_server_uri).get_policy_version(policy_uri)
                policy_version_ids.append(policy_version.id)

        episode_tags = {"job_id": str(job_id), **job.episode_tags}
        episode_id = write_single_episode_to_observatory(
            replay_uri=job.replay_uri,
            assignments=job.assignments,
            episode_tags=episode_tags,
            policy_version_ids=policy_version_ids,
            results=results,
            stats_client=stats_client,
        )

        stats_client.update_job(job_id, JobRequestUpdate(result={"episode_id": str(episode_id)}))
        logger.info(f"Completed job {job_id}")

    except Exception as e:
        logger.exception(f"Job {job_id} failed")
        stats_client.update_job(job_id, JobRequestUpdate(result={"error": str(e)}))
        raise
    finally:
        stats_client.close()


if __name__ == "__main__":
    init_logging()
    suppress_noisy_logs()
    main()
