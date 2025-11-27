import logging
from typing import Sequence

from cogames.cogs_vs_clips.missions import Machina1OpenWorldMission
from metta.app_backend.leaderboard_constants import LEADERBOARD_SIM_NAME_EPISODE_KEY
from metta.sim.runner import SimulationRunConfig
from metta.sim.simulation_config import SimulationConfig
from metta.tools.multi_versioned_policy_eval import MultiPolicyVersionEvalTool, _normalize_to_uri
from metta.tools.play import PlayTool
from metta.tools.utils.auto_config import auto_stats_server_uri

logger = logging.getLogger(__name__)


THINKY_URI = "metta://policy/674fc022-5f1f-41e5-ab9e-551fa329b723"
LADYBUG_URI = "metta://policy/5a491d05-7fb7-41a0-a250-fe476999edcd"


def simulations(num_episodes: int = 1, map_seed: int | None = None) -> Sequence[SimulationRunConfig]:
    # Setup Environment: Machina 1 Open World
    num_cogs = 4
    mission = Machina1OpenWorldMission.model_copy(deep=True)
    mission.num_cogs = num_cogs
    if map_seed is not None and hasattr(mission.site.map_builder, "seed"):
        mission.site.map_builder.seed = map_seed
    env_config = mission.make_env()

    # We have 3 policies in the list: [Candidate, Thinky, Ladybug]
    # Indices: 0=Candidate, 1=Thinky, 2=Ladybug

    # 1. Self-Play: Candidate vs Candidate
    # Proportions: All Candidate
    sp_config = SimulationRunConfig(
        env=env_config,
        num_episodes=num_episodes,
        proportions=[1.0, 0.0, 0.0],
        episode_tags={
            LEADERBOARD_SIM_NAME_EPISODE_KEY: "machina1-self-play",
            "type": "self_play",
        },
    )

    # 2. With Thinky: Candidate vs Thinky
    # Proportions: 50% Candidate, 50% Thinky
    thinky_config = SimulationRunConfig(
        env=env_config,
        num_episodes=num_episodes,
        proportions=[1.0, 1.0, 0.0],
        episode_tags={
            LEADERBOARD_SIM_NAME_EPISODE_KEY: "machina1-with-thinky",
            "type": "with_thinky",
        },
    )

    # 3. With Ladybug: Candidate vs Ladybug
    # Proportions: 50% Candidate, 50% Ladybug
    ladybug_config = SimulationRunConfig(
        env=env_config,
        num_episodes=num_episodes,
        proportions=[1.0, 0.0, 1.0],
        episode_tags={
            LEADERBOARD_SIM_NAME_EPISODE_KEY: "machina1-with-ladybug",
            "type": "with_ladybug",
        },
    )

    return [sp_config, thinky_config, ladybug_config]


# ./tools/run.py recipes.experiment.v0_leaderboard.evaluate policy_uri=metta://policy/f32ca3a3-b6f0-479f-8105-27ce02b873cb
# ./tools/run.py recipes.experiment.v0_leaderboard.evaluate policy_uri=s3://bucket/path/to/checkpoint.mpt
# ./tools/run.py recipes.experiment.v0_leaderboard.evaluate policy_version_id=f32ca3a3-b6f0-479f-8105-27ce02b873cb
def evaluate(
    policy_version_id: str | None = None,
    policy_uri: str | None = None,
    result_file_path: str | None = None,
    stats_server_uri: str | None = None,
    seed: int = 50,
) -> MultiPolicyVersionEvalTool:
    """
    Run the V0 Leaderboard Evaluation.

    Compares the candidate policy against known baselines (Thinky and Ladybug)
    in the Machina 1 Open World environment.

    Args:
        policy_version_id: Observatory policy version UUID (legacy parameter)
        policy_uri: Policy URI (e.g., metta://policy/<uuid>, metta://policy/<name>, s3://..., file://...)
    """
    if policy_uri:
        candidate_uri = policy_uri
    elif policy_version_id:
        candidate_uri = _normalize_to_uri(policy_version_id)
    else:
        raise ValueError("Either policy_version_id or policy_uri is required")

    if (api_url := stats_server_uri or auto_stats_server_uri()) is None:
        raise ValueError("stats_server_uri is required")

    policy_uris = [candidate_uri, THINKY_URI, LADYBUG_URI]

    tool = MultiPolicyVersionEvalTool(
        result_file_path=result_file_path or f"leaderboard_eval_{candidate_uri.replace('/', '_')}.json",
        simulations=simulations(map_seed=seed),
        policy_uris=policy_uris,
        primary_policy_uri=candidate_uri,
        verbose=True,
        stats_server_uri=api_url,
    )

    tool.system.seed = seed

    return tool


# ./tools/run.py recipes.experiment.v0_leaderboard.play policy_version_id=f32ca3a3-b6f0-479f-8105-27ce02b873cb
def play(policy_version_id: str | None = None, s3_path: str | None = None) -> PlayTool:
    return PlayTool(
        sim=SimulationConfig(env=simulations()[0].env, suite="v0_leaderboard", name="play"),
        policy_version_id=policy_version_id,
        s3_path=s3_path,
    )
