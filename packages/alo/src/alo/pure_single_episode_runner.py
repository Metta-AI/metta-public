import json
import multiprocessing
import os
import queue
import socket
import sys
import traceback
from contextlib import contextmanager, nullcontext
from typing import Any, Callable

from pydantic import BaseModel, model_validator

from alo.replay import write_replay
from mettagrid import MettaGridConfig
from mettagrid.policy.loader import AgentPolicy, PolicyEnvInterface, initialize_or_load_policy
from mettagrid.policy.policy import PolicySpec
from mettagrid.policy.prepare_policy_spec import download_policy_spec_from_s3_as_zip
from mettagrid.renderer.renderer import RenderMode
from mettagrid.simulator.replay_log_writer import EpisodeReplay, InMemoryReplayWriter
from mettagrid.simulator.rollout import Rollout
from mettagrid.types import EpisodeStats
from mettagrid.util.file import write_data
from mettagrid.util.uri_resolvers.schemes import parse_uri, policy_spec_from_uri, resolve_uri


class PureSingleEpisodeJob(BaseModel):
    policy_uris: list[str]

    # It is important that this is explicit, else the results will have to include the choices we made
    # when randomizing
    assignments: list[int]

    env: MettaGridConfig

    # For now, this only supports file:// scheme. Will eventually support https:// to send to s3
    results_uri: str | None  # Contains EpisodeRolloutResult
    replay_uri: str | None  # Where to place replay file. If missing, do not generate a replay

    # There's no way to ask us to generate a seed; the caller has to pick one
    seed: int = 0

    max_action_time_ms: int = 10000

    @model_validator(mode="after")
    def validate_replay_uri(self) -> "PureSingleEpisodeJob":
        # replay_uri and results_uri are both file:// URIs and point to local directories
        for uri in [self.replay_uri, self.results_uri]:
            if uri is None:
                continue

            parsed = parse_uri(uri, allow_none=False)
            if parsed.scheme != "file":
                raise ValueError(f"URI {uri} must be a file:// URI")

            if not parsed.local_path.parent.exists():
                raise ValueError(f"Directory {parsed.local_path.parent} does not exist")

        if self.replay_uri is not None:
            if self.replay_uri.endswith(".json.z"):
                pass
            elif self.replay_uri.endswith(".json.gz"):
                pass
            else:
                raise ValueError("Replay URI must end with .json.z or .json.gz")

        if not all(0 <= assignment < len(self.policy_uris) for assignment in self.assignments):
            raise ValueError("Assignment index out of range")

        if len(self.assignments) != self.env.game.num_agents:
            raise ValueError("Number of assignments must match number of agents")

        return self


class PureSingleEpisodeSpecJob(BaseModel):
    policy_specs: list[PolicySpec]
    assignments: list[int]
    env: MettaGridConfig
    replay_uri: str | None = None
    seed: int = 0
    max_action_time_ms: int = 10000

    @model_validator(mode="after")
    def validate_assignments(self) -> "PureSingleEpisodeSpecJob":
        if not all(0 <= assignment < len(self.policy_specs) for assignment in self.assignments):
            raise ValueError("Assignment index out of range")
        if len(self.assignments) != self.env.game.num_agents:
            raise ValueError("Number of assignments must match number of agents")
        return self


class PureSingleEpisodeResult(BaseModel):
    rewards: list[float]
    action_timeouts: list[int]
    stats: EpisodeStats
    steps: int


@contextmanager
def _no_python_sockets():
    _real_socket = socket.socket
    _real_getaddrinfo = socket.getaddrinfo

    def _blocked(*args, **kwargs):
        raise RuntimeError("Network access disabled")

    socket.socket = _blocked
    socket.getaddrinfo = _blocked

    try:
        yield
    finally:
        socket.socket = _real_socket
        socket.getaddrinfo = _real_getaddrinfo


def _run_pure_single_episode(
    *,
    policy_specs: list[PolicySpec],
    job_env: MettaGridConfig,
    assignments: list[int],
    max_action_time_ms: int,
    seed: int,
    replay_uri: str | None,
    device: str | None,
    render_mode: RenderMode | None = None,
) -> tuple[PureSingleEpisodeResult, EpisodeReplay | None]:
    env_interface = PolicyEnvInterface.from_mg_cfg(job_env)
    agent_policies: list[AgentPolicy] = [
        initialize_or_load_policy(env_interface, policy_specs[assignment], device_override=device).agent_policy(
            agent_id
        )
        for agent_id, assignment in enumerate(assignments)
    ]
    replay_writer: InMemoryReplayWriter | None = None
    if replay_uri is not None:
        replay_writer = InMemoryReplayWriter()

    rollout = Rollout(
        job_env,
        agent_policies,
        max_action_time_ms=max_action_time_ms,
        render_mode=render_mode,
        seed=seed,
        event_handlers=[replay_writer] if replay_writer is not None else None,
    )
    rollout.run_until_done()

    results = PureSingleEpisodeResult(
        rewards=list(rollout._sim.episode_rewards),
        action_timeouts=list(rollout.timeout_counts),
        stats=rollout._sim.episode_stats,
        steps=rollout._sim.current_step,
    )
    replay: EpisodeReplay | None = None
    if replay_writer is not None:
        replays = replay_writer.get_completed_replays()
        if len(replays) != 1:
            raise ValueError(f"Expected 1 replay, got {len(replays)}")
        replay = replays[0]

    return results, replay


def _run_in_subprocess(
    *,
    payload: dict[str, Any],
    worker: Callable[[dict[str, Any], multiprocessing.Queue], None],
) -> PureSingleEpisodeResult:
    ctx = multiprocessing.get_context("spawn")
    result_queue: multiprocessing.Queue = ctx.Queue()
    process = ctx.Process(target=worker, args=(payload, result_queue))
    process.start()
    process.join()

    if process.exitcode not in (0, None):
        raise RuntimeError(f"Episode worker exited with code {process.exitcode}.")
    try:
        message = result_queue.get(timeout=5)
    except queue.Empty:
        message = None
    if message is None:
        raise RuntimeError("Episode worker exited without returning a result.")
    if not message["ok"]:
        raise RuntimeError(f"Episode worker failed:\n{message['error']}")
    return PureSingleEpisodeResult.model_validate(message["result"])


def run_single_episode(
    job: PureSingleEpisodeJob,
    allow_network: bool = False,
    device: str = "cpu",
    render_mode: RenderMode | None = None,
) -> None:
    job = job.model_copy()
    # Pull each policy onto the local filesystem, leave them as zip files
    local_uris: list[str] = []
    for uri in job.policy_uris:
        resolved = resolve_uri(uri)
        local: str | None = None
        if resolved.scheme == "file":
            local = resolved.local_path.as_uri()
        elif resolved.scheme == "s3":
            local = download_policy_spec_from_s3_as_zip(
                resolved.canonical,
                remove_downloaded_copy_on_exit=True,
            ).as_uri()
        if local is None:
            raise RuntimeError(f"could not resolve policy {uri}")
        local_uris.append(local)
    job.policy_uris = local_uris
    if render_mode is None and not os.getenv("METTAGRID_DISABLE_EPISODE_ISOLATION"):
        payload = {
            "job": job.model_dump(mode="json"),
            "device": device,
            "allow_network": allow_network,
            "render_mode": render_mode,
        }

        def _worker(payload: dict[str, Any], result_queue: multiprocessing.Queue) -> None:
            try:
                worker_job = PureSingleEpisodeJob.model_validate(payload["job"])
                policy_specs = [policy_spec_from_uri(uri) for uri in worker_job.policy_uris]
                with (_no_python_sockets if not payload["allow_network"] else nullcontext)():
                    result, replay = _run_pure_single_episode(
                        policy_specs=policy_specs,
                        job_env=worker_job.env,
                        assignments=worker_job.assignments,
                        max_action_time_ms=worker_job.max_action_time_ms,
                        seed=worker_job.seed,
                        replay_uri=worker_job.replay_uri,
                        device=payload["device"],
                        render_mode=payload["render_mode"],
                    )
                if worker_job.replay_uri is not None and replay is not None:
                    write_replay(replay, worker_job.replay_uri)
                result_queue.put({"ok": True, "result": result.model_dump(mode="json")})
            except Exception:
                result_queue.put({"ok": False, "error": traceback.format_exc()})

        results, replay = _run_in_subprocess(payload=payload, worker=_worker), None
    else:
        with (_no_python_sockets if not allow_network else nullcontext)():
            results, replay = run_pure_single_episode(job, device, render_mode=render_mode)

    if job.replay_uri is not None and replay is not None:
        write_replay(replay, job.replay_uri)
    if job.results_uri is not None:
        write_data(job.results_uri, results.model_dump_json(), content_type="application/json")


def run_pure_single_episode(
    job: PureSingleEpisodeJob,
    device: str,
    render_mode: RenderMode | None = None,
) -> tuple[PureSingleEpisodeResult, EpisodeReplay | None]:
    policy_specs = [policy_spec_from_uri(uri) for uri in job.policy_uris]

    return _run_pure_single_episode(
        policy_specs=policy_specs,
        job_env=job.env,
        assignments=job.assignments,
        max_action_time_ms=job.max_action_time_ms,
        seed=job.seed,
        replay_uri=job.replay_uri,
        device=device,
        render_mode=render_mode,
    )


def run_pure_single_episode_from_specs(
    job: PureSingleEpisodeSpecJob,
    device: str | None = None,
    render_mode: RenderMode | None = None,
) -> tuple[PureSingleEpisodeResult, EpisodeReplay | None]:
    if render_mode is None and not os.getenv("METTAGRID_DISABLE_EPISODE_ISOLATION"):
        payload = {
            "job": job.model_dump(mode="json"),
            "device": device,
            "render_mode": render_mode,
        }

        def _worker(payload: dict[str, Any], result_queue: multiprocessing.Queue) -> None:
            try:
                worker_job = PureSingleEpisodeSpecJob.model_validate(payload["job"])
                result, replay = _run_pure_single_episode(
                    policy_specs=worker_job.policy_specs,
                    job_env=worker_job.env,
                    assignments=worker_job.assignments,
                    max_action_time_ms=worker_job.max_action_time_ms,
                    seed=worker_job.seed,
                    replay_uri=worker_job.replay_uri,
                    device=payload["device"],
                    render_mode=payload["render_mode"],
                )
                if worker_job.replay_uri is not None and replay is not None:
                    write_replay(replay, worker_job.replay_uri)
                result_queue.put({"ok": True, "result": result.model_dump(mode="json")})
            except Exception:
                result_queue.put({"ok": False, "error": traceback.format_exc()})

        return _run_in_subprocess(payload=payload, worker=_worker), None
    return _run_pure_single_episode(
        policy_specs=job.policy_specs,
        job_env=job.env,
        assignments=job.assignments,
        max_action_time_ms=job.max_action_time_ms,
        seed=job.seed,
        replay_uri=job.replay_uri,
        device=device,
        render_mode=render_mode,
    )


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        args = json.load(f)
    job = PureSingleEpisodeJob.model_validate(args["job"])
    device = args["device"]
    allow_network = args.get("allow_network", False)
    run_single_episode(job, allow_network=allow_network, device=device)
