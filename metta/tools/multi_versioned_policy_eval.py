import logging
import uuid
from contextlib import ExitStack
from typing import Sequence

from pydantic import Field

from metta.app_backend.clients.stats_client import StatsClient
from metta.common.s3_policy_spec_loader import policy_spec_from_s3_submission
from metta.common.tool.tool import ToolResult, ToolWithResult
from metta.sim.handle_results import render_eval_summary
from metta.sim.runner import SimulationRunConfig
from metta.sim.simulate_and_record import ObservatoryWriter, simulate_and_record
from metta.tools.utils.auto_config import auto_replay_dir
from mettagrid.util.url_schemes import policy_spec_from_uri, resolve_uri

logger = logging.getLogger(__name__)


def _extract_policy_version_id_from_uri(uri: str) -> str | None:
    if uri.startswith("metta://policy/"):
        identifier = uri.split("/")[-1]
        if ":" in identifier:
            identifier = identifier.split(":")[0]
        try:
            uuid.UUID(identifier)
            return identifier
        except ValueError:
            return None
    return None


def _normalize_to_uri(policy_id_or_uri: str) -> str:
    if "://" in policy_id_or_uri:
        return policy_id_or_uri
    try:
        uuid.UUID(policy_id_or_uri)
        return f"metta://policy/{policy_id_or_uri}"
    except ValueError:
        return f"metta://policy/{policy_id_or_uri}"


class MultiPolicyVersionEvalTool(ToolWithResult):
    simulations: Sequence[SimulationRunConfig] = Field(description="Simulations to evaluate")
    replay_dir: str = Field(default_factory=auto_replay_dir)
    verbose: bool = Field(default=True, description="Whether to log verbose output")

    stats_server_uri: str
    policy_uris: list[str] = Field(description="Policy URIs or version IDs to evaluate")
    primary_policy_uri: str = Field(description="Primary policy URI or version ID")

    def _load_policy_spec_from_uri(self, uri: str, stats_client: StatsClient, stack: ExitStack):
        policy_version_id = _extract_policy_version_id_from_uri(uri)
        if policy_version_id:
            policy_version = stats_client.get_policy_version(uuid.UUID(policy_version_id))
            if policy_version.s3_path:
                return stack.enter_context(policy_spec_from_s3_submission(policy_version.s3_path))
        resolved_uri = resolve_uri(uri)
        return policy_spec_from_uri(resolved_uri)

    def run_job(self) -> ToolResult:
        stats_client = StatsClient.create(self.stats_server_uri)

        uris = [_normalize_to_uri(u) for u in self.policy_uris]
        primary_uri = _normalize_to_uri(self.primary_policy_uri)

        policy_version_ids = [_extract_policy_version_id_from_uri(u) for u in uris]
        primary_version_id = _extract_policy_version_id_from_uri(primary_uri)

        observatory_writer: ObservatoryWriter | None = None
        if primary_version_id and all(policy_version_ids):
            observatory_writer = ObservatoryWriter(
                stats_client=stats_client,
                policy_version_ids=[v for v in policy_version_ids if v],
                primary_policy_version_id=primary_version_id,
            )

        with ExitStack() as stack:
            policy_specs = [self._load_policy_spec_from_uri(u, stats_client, stack) for u in uris]
            rollout_results = simulate_and_record(
                policy_specs=policy_specs,
                simulations=self.simulations,
                replay_dir=self.replay_dir,
                seed=self.system.seed,
                observatory_writer=observatory_writer,
                wandb_writer=None,
                on_progress=logger.info,
            )
            render_eval_summary(
                rollout_results, policy_names=[spec.name for spec in policy_specs], verbose=self.verbose
            )
        return ToolResult(result="success")
