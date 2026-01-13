from metta.protobuf.sim.policy_v1 import policy_pb2
from mettagrid.config.id_map import ObservationFeatureSpec
from mettagrid.config.mettagrid_config import ProtocolConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def policy_env_from_game_rules(game_rules: policy_pb2.GameRules) -> PolicyEnvInterface:
    obs_features = [
        ObservationFeatureSpec(id=i, name=f.name, normalization=f.normalization)
        for i, f in enumerate(game_rules.features)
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

    return PolicyEnvInterface(
        obs_features=obs_features,
        tags=list(game_rules.tags),
        action_names=list(game_rules.action_names),
        num_agents=game_rules.num_agents,
        observation_shape=(game_rules.max_observation_tokens, 3),
        egocentric_shape=(game_rules.obs_height, game_rules.obs_width),
        assembler_protocols=assembler_protocols,
    )
