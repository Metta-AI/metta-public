from metta.protobuf.sim.policy_v1 import policy_pb2
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.config.mettagrid_config import ProtocolConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def policy_env_from_game_rules(game_rules: policy_pb2.GameRules) -> PolicyEnvInterface:
    obs_features = [
        ObservationFeatureSpec(id=f.id, name=f.name, normalization=f.normalization) for f in game_rules.features
    ]

    assembler_protocols = [
        ProtocolConfig(
            input_resources={r.resource: r.amount for r in proto.input_resources},
            output_resources={r.resource: r.amount for r in proto.output_resources},
            min_agents=proto.min_agents,
            vibes=list(proto.vibes),
            cooldown=proto.cooldown,
        )
        for proto in game_rules.assembler_protocols
    ]

    sorted_actions = sorted(game_rules.actions, key=lambda a: a.id)

    expected_ids = list(range(len(sorted_actions)))
    actual_ids = [a.id for a in sorted_actions]
    if actual_ids != expected_ids:
        raise ValueError(f"Action IDs must be dense starting at 0. Expected {expected_ids}, got {actual_ids}")

    return PolicyEnvInterface(
        obs_features=obs_features,
        tags=list(game_rules.tags),
        action_names=[a.name for a in sorted_actions],
        num_agents=game_rules.num_agents,
        observation_shape=(game_rules.max_observation_tokens, 3),
        egocentric_shape=(game_rules.obs_height, game_rules.obs_width),
        assembler_protocols=assembler_protocols,
    )
