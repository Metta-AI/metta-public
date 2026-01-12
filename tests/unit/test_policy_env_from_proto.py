from metta.protobuf.sim.policy_v1 import policy_pb2
from metta.sim.policy_env_from_proto import policy_env_from_game_rules


def test_minimal_game_rules():
    """Test conversion with only required fields."""
    game_rules = policy_pb2.GameRules(
        features=[
            policy_pb2.GameRules.Feature(id=0, name="health", normalization=100.0),
            policy_pb2.GameRules.Feature(id=1, name="energy", normalization=50.0),
        ],
        actions=[
            policy_pb2.GameRules.Action(id=0, name="noop"),
            policy_pb2.GameRules.Action(id=1, name="move_north"),
        ],
        num_agents=2,
        obs_width=5,
        obs_height=5,
        observation_shape=[100, 3],
    )

    env_interface = policy_env_from_game_rules(game_rules)

    assert env_interface.num_agents == 2
    assert env_interface.obs_width == 5
    assert env_interface.obs_height == 5
    assert env_interface.observation_space.shape == (100, 3)

    assert len(env_interface.obs_features) == 2
    assert env_interface.obs_features[0].name == "health"
    assert env_interface.obs_features[0].normalization == 100.0
    assert env_interface.obs_features[1].name == "energy"

    assert env_interface.action_names == ["noop", "move_north"]
    assert env_interface.action_space.n == 2


def test_full_game_rules():
    """Test conversion with all fields including tags and assembler_protocols."""
    game_rules = policy_pb2.GameRules(
        features=[
            policy_pb2.GameRules.Feature(id=0, name="tag", normalization=10.0),
        ],
        actions=[
            policy_pb2.GameRules.Action(id=0, name="noop"),
        ],
        num_agents=4,
        obs_width=7,
        obs_height=7,
        tags=["agent", "wall", "chest"],
        observation_shape=[200, 4],
        assembler_protocols=[
            policy_pb2.GameRules.AssemblerProtocol(
                input_resources=[
                    policy_pb2.GameRules.ResourceAmount(resource="ore", amount=2),
                    policy_pb2.GameRules.ResourceAmount(resource="energy", amount=1),
                ],
                output_resources=[
                    policy_pb2.GameRules.ResourceAmount(resource="gear", amount=1),
                ],
            ),
        ],
    )

    env_interface = policy_env_from_game_rules(game_rules)

    assert env_interface.num_agents == 4
    assert env_interface.obs_width == 7
    assert env_interface.obs_height == 7
    assert env_interface.observation_space.shape == (200, 4)

    assert env_interface.tags == ["agent", "wall", "chest"]
    assert env_interface.tag_id_to_name == {0: "agent", 1: "wall", 2: "chest"}

    assert len(env_interface.assembler_protocols) == 1
    proto = env_interface.assembler_protocols[0]
    assert proto.input_resources == {"ore": 2, "energy": 1}
    assert proto.output_resources == {"gear": 1}


def test_action_names_field():
    """Test that action_names field contains correct action names."""
    game_rules = policy_pb2.GameRules(
        features=[],
        actions=[
            policy_pb2.GameRules.Action(id=0, name="noop"),
            policy_pb2.GameRules.Action(id=1, name="move_north"),
            policy_pb2.GameRules.Action(id=2, name="move_south"),
        ],
        num_agents=1,
        obs_width=3,
        obs_height=3,
        observation_shape=[50, 2],
    )

    env_interface = policy_env_from_game_rules(game_rules)

    assert env_interface.action_names == ["noop", "move_north", "move_south"]
    assert env_interface.action_space.n == 3


def test_actions_sorted_by_id():
    """Test that actions are sorted by id even when provided out of order."""
    game_rules = policy_pb2.GameRules(
        features=[],
        actions=[
            policy_pb2.GameRules.Action(id=2, name="move_south"),
            policy_pb2.GameRules.Action(id=0, name="noop"),
            policy_pb2.GameRules.Action(id=1, name="move_north"),
        ],
        num_agents=1,
        obs_width=3,
        obs_height=3,
        observation_shape=[50, 2],
    )

    env_interface = policy_env_from_game_rules(game_rules)

    assert env_interface.action_names == ["noop", "move_north", "move_south"]
