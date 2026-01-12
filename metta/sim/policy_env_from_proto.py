import gymnasium as gym

from metta.protobuf.sim.policy_v1 import policy_pb2
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.config.mettagrid_config import MinimalActionsConfig
from mettagrid.mettagrid_c import dtype_observations
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action


# TODO: this, and the proto specs, should eventually go in a tournament package imported by both this and cogames
def policy_env_from_game_rules(game_rules: policy_pb2.GameRules) -> PolicyEnvInterface:
    """Create PolicyEnvInterface from a GameRules protobuf message."""
    obs_features = [
        ObservationFeatureSpec(id=f.id, name=f.name, normalization=f.normalization) for f in game_rules.features
    ]

    actions_list = [Action(name=a.name) for a in game_rules.actions]

    assembler_protocols = [
        {
            "input_resources": {r.resource: r.amount for r in proto.input_resources},
            "output_resources": {r.resource: r.amount for r in proto.output_resources},
        }
        for proto in game_rules.assembler_protocols
    ]

    observation_shape = tuple(game_rules.observation_shape)
    tag_id_to_name = {i: name for i, name in enumerate(game_rules.tags)}

    return PolicyEnvInterface(
        obs_features=obs_features,
        tags=list(game_rules.tags),
        actions=MinimalActionsConfig(actions_list),
        num_agents=game_rules.num_agents,
        observation_space=gym.spaces.Box(0, 255, observation_shape, dtype=dtype_observations),
        action_space=gym.spaces.Discrete(len(game_rules.actions)),
        obs_width=game_rules.obs_width,
        obs_height=game_rules.obs_height,
        assembler_protocols=assembler_protocols,
        tag_id_to_name=tag_id_to_name,
    )
