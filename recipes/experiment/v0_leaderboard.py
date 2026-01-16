"""V0 Leaderboard evaluation recipe for Machina 1 Open World."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Sequence

from cogames.cogs_vs_clips.missions import Machina1OpenWorldMission
from metta.doxascope.doxascope_data import DoxascopeLogger
from metta.sim.runner import SimulationRunConfig
from metta.sim.simulation_config import SimulationConfig
from metta.tools.eval import EvaluateTool, EvalWithResultTool
from metta.tools.play import PlayTool
from metta.tools.utils.auto_config import auto_stats_server_uri

logger = logging.getLogger(__name__)

# Leaderboard constants
NUM_COGS = 4
THINKY_UUID = "674fc022-5f1f-41e5-ab9e-551fa329b723"
LADYBUG_UUID = "5a491d05-7fb7-41a0-a250-fe476999edcd"

# Episode tag keys for leaderboard metrics
LEADERBOARD_SIM_NAME_EPISODE_KEY = "sim_name"
LEADERBOARD_SCENARIO_KEY = "scenario"
LEADERBOARD_SCENARIO_KIND_KEY = "scenario_kind"
LEADERBOARD_CANDIDATE_COUNT_KEY = "candidate_count"
LEADERBOARD_THINKY_COUNT_KEY = "thinky_count"
LEADERBOARD_LADYBUG_COUNT_KEY = "ladybug_count"


def _episode_tags(
    *,
    scenario_name: str,
    scenario_kind: str,
    candidate_count: int,
    thinky_count: int,
    ladybug_count: int,
) -> dict[str, str]:
    return {
        LEADERBOARD_SIM_NAME_EPISODE_KEY: scenario_name,
        LEADERBOARD_SCENARIO_KEY: scenario_name,
        LEADERBOARD_SCENARIO_KIND_KEY: scenario_kind,
        LEADERBOARD_CANDIDATE_COUNT_KEY: str(candidate_count),
        LEADERBOARD_THINKY_COUNT_KEY: str(thinky_count),
        LEADERBOARD_LADYBUG_COUNT_KEY: str(ladybug_count),
        "type": scenario_kind,
        "category": "machina1_open_world",
    }


@dataclass(frozen=True)
class LeaderboardScenario:
    candidate_count: int
    thinky_count: int
    ladybug_count: int
    scenario_kind: str

    @property
    def sim_name(self) -> str:
        return f"machina1-c{self.candidate_count}-t{self.thinky_count}-l{self.ladybug_count}"

    @property
    def proportions(self) -> list[float]:
        return [float(self.candidate_count), float(self.thinky_count), float(self.ladybug_count)]

    def episode_tags(self) -> dict[str, str]:
        return _episode_tags(
            scenario_name=self.sim_name,
            scenario_kind=self.scenario_kind,
            candidate_count=self.candidate_count,
            thinky_count=self.thinky_count,
            ladybug_count=self.ladybug_count,
        )


def _scenario_kind(cand: int, thinky: int, lady: int) -> str:
    if cand == NUM_COGS:
        return "candidate_self_play"
    if cand == 0:
        if thinky == NUM_COGS:
            return "thinky_self_play"
        if lady == NUM_COGS:
            return "ladybug_self_play"
        return "thinky_ladybug_dual"
    return "candidate_mix"


def _generate_scenarios(
    num_cogs: int, *, include_candidate: bool = True, include_replacement: bool = True
) -> list[LeaderboardScenario]:
    """Generate scenario combinations for leaderboard evaluation."""
    scenarios: list[LeaderboardScenario] = []
    for cand in range(num_cogs, -1, -1):
        if cand > 0 and not include_candidate:
            continue
        if cand == 0 and not include_replacement:
            continue
        for thinky in range(num_cogs - cand, -1, -1):
            lady = num_cogs - cand - thinky
            scenarios.append(
                LeaderboardScenario(
                    candidate_count=cand,
                    thinky_count=thinky,
                    ladybug_count=lady,
                    scenario_kind=_scenario_kind(cand, thinky, lady),
                )
            )
    return scenarios


def _make_env(seed: int | None = None):
    """Create the Machina 1 Open World environment."""
    mission = Machina1OpenWorldMission.model_copy(deep=True)
    mission.num_cogs = NUM_COGS
    if seed and (mb := getattr(mission.site, "map_builder", None)) and hasattr(mb, "seed"):
        mb.seed = seed
    return mission.make_env()


def simulations(
    num_episodes: int = 1, map_seed: int | None = None, minimal: bool = False
) -> Sequence[SimulationRunConfig]:
    """Generate simulation configs for leaderboard evaluation."""
    env_config = _make_env(map_seed)
    scenarios = _generate_scenarios(NUM_COGS, include_replacement=not minimal)
    return [
        SimulationRunConfig(
            env=env_config,
            num_episodes=num_episodes,
            proportions=scenario.proportions,
            episode_tags=scenario.episode_tags(),
        )
        for scenario in scenarios
    ]


# ./tools/run.py recipes.experiment.v0_leaderboard.evaluate policy_uri=metta://policy/f32ca3a3-b6f0-479f-8105-27ce02b873cb
def evaluate(
    policy_uri: str | None = None,
    policy_version_id: str | None = None,
    policy_uris: list[str] | None = None,
    include_baselines: bool = True,
    seed: int = 50,
    result_file_path: str | None = None,
    enable_doxascope: bool = False,
    doxascope_output_dir: str = "./train_dir/doxascope/raw_data/",
    num_episodes: int = 1,
    max_steps: int | None = None,
) -> EvalWithResultTool:
    """
    Run the V0 Leaderboard Evaluation.

    Compares policies in the Machina 1 Open World environment. Can evaluate:
    - Single policy against baselines (Thinky and Ladybug)
    - Multiple custom policies against each other
    - Multiple custom policies with or without baselines

    Args:
        policy_uri: Single policy URI (e.g., metta://policy/<uuid>, s3://..., file://...)
        policy_version_id: Observatory policy version UUID (legacy parameter)
        policy_uris: List of policy URIs for multi-policy evaluation
        include_baselines: Include Thinky and Ladybug baselines (default: True)
        seed: Random seed for map generation
        result_file_path: Path to write result JSON file
        enable_doxascope: Enable doxascope logging for data collection
        doxascope_output_dir: Directory for doxascope output files
        num_episodes: Number of episodes per scenario (default: 1)
        max_steps: Maximum steps per episode (default: None, uses env default)

    Examples:
        # Evaluate single policy against baselines
        uv run ./tools/run.py recipes.experiment.v0_leaderboard.evaluate \\
            policy_uri=metta://policy/f32ca3a3-b6f0-479f-8105-27ce02b873cb

        # Evaluate multiple custom policies (no baselines)
        uv run ./tools/run.py recipes.experiment.v0_leaderboard.evaluate \\
            policy_uris='["metta://policy/policy1:v10","metta://policy/policy2:v15"]' \\
            include_baselines=false

        # Evaluate two policies with baselines and doxascope
        uv run ./tools/run.py recipes.experiment.v0_leaderboard.evaluate \\
            policy_uris='["metta://policy/policy1:v10","metta://policy/policy2:v15"]' \\
            include_baselines=true \\
            enable_doxascope=true
    """
    # Handle different input modes
    if policy_uris is None:
        # Single policy mode
        if policy_version_id and not policy_uri:
            policy_uri = f"metta://policy/{policy_version_id}"
        if not policy_uri:
            raise ValueError("Either policy_uri, policy_version_id, or policy_uris is required")

        # Extract policy_version_id from URI if it's a metta:// URI
        if policy_uri.startswith("metta://policy/"):
            policy_version_id = policy_uri.split("/")[-1]

        # Start with the single policy
        final_policy_uris = [policy_uri]
    else:
        # Multiple policy mode
        final_policy_uris = list(policy_uris)
        # Use first policy for version_id if not specified
        if not policy_version_id and final_policy_uris[0].startswith("metta://policy/"):
            policy_version_id = final_policy_uris[0].split("/")[-1]

    # Add baselines if requested
    if include_baselines:
        final_policy_uris.extend([
            f"metta://policy/{THINKY_UUID}",
            f"metta://policy/{LADYBUG_UUID}",
        ])

    # Validate we have the right number of policies for the scenarios
    if len(final_policy_uris) != 3:
        logger.warning(
            f"Leaderboard scenarios are designed for 3 policies (got {len(final_policy_uris)}). "
            f"Proportions may not match expectations."
        )

    # Create doxascope logger if enabled
    doxascope_logger: DoxascopeLogger | None = None
    if enable_doxascope:
        doxascope_logger = DoxascopeLogger(
            enabled=True,
            simulation_id=f"leaderboard_{policy_version_id or 'unknown'}",
            output_dir=doxascope_output_dir,
        )
        logger.info(f"Doxascope logging enabled, output dir: {doxascope_output_dir}")

    # Get simulations and override num_episodes if specified
    sims = simulations(map_seed=seed, minimal=True)
    for sim in sims:
        sim.num_episodes = num_episodes
        if max_steps is not None:
            sim.env.game.max_steps = max_steps

        # Adjust proportions to match policy count
        if sim.proportions and len(sim.proportions) != len(final_policy_uris):
            # Truncate or pad proportions to match policy count
            if len(sim.proportions) > len(final_policy_uris):
                # More proportions than policies: sum the extra ones into the last policy
                adjusted = list(sim.proportions[:len(final_policy_uris)])
                adjusted[-1] += sum(sim.proportions[len(final_policy_uris):])
                sim.proportions = adjusted
            else:
                # Fewer proportions than policies: pad with zeros
                sim.proportions = list(sim.proportions) + [0.0] * (len(final_policy_uris) - len(sim.proportions))

    # Log the evaluation configuration
    logger.info(f"Evaluating {len(final_policy_uris)} policies across {len(sims)} scenarios")
    logger.info(f"Policies: {final_policy_uris}")

    tool = EvalWithResultTool(
        simulations=sims,
        policy_uris=final_policy_uris,
        verbose=True,
        result_file_path=result_file_path or f"leaderboard_eval_{policy_version_id or 'multi'}.json",
        doxascope_logger=doxascope_logger,
    )
    tool.system.seed = seed
    return tool


# ./tools/run.py recipes.experiment.v0_leaderboard.play policy_version_id=f32ca3a3-b6f0-479f-8105-27ce02b873cb
def play(policy_version_id: str | None = None, s3_path: str | None = None) -> PlayTool:
    return PlayTool(
        sim=SimulationConfig(env=_make_env(), suite="v0_leaderboard", name="play"),
        policy_version_id=policy_version_id,
        s3_path=s3_path,
    )


# This is similar to what evaluate_remote() ultimately calls within remote_eval_worker
# ./tools/run.py recipes.experiment.v0_leaderboard.test_remote_eval
#   policy_version_id=99810f21-d73d-4e72-8082-70516f2b6b2a
def test_remote_eval(policy_version_id: str) -> EvaluateTool:
    sims = simulations()
    for sim in sims:
        sim.proportions = [1.0]
    return EvaluateTool(
        simulations=sims,
        policy_uris=[f"metta://policy/{policy_version_id}"],
        stats_server_uri=auto_stats_server_uri(),
        max_workers=3,
    )
