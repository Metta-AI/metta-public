"""Integration tests for vibe prediction rewards.

Tests the full pipeline from Python config through C++ evaluation.
"""

import math

from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    AgentConfig,
    AssemblerConfig,
    ChangeVibeActionConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    MoveActionConfig,
    NoopActionConfig,
    ProtocolConfig,
    WallConfig,
)
from mettagrid.config.vibe_prediction_config import (
    EndStatePredictionRule,
    EventPredictionRule,
    RangePredictionRule,
)
from mettagrid.config.vibes import Vibe
from mettagrid.simulator import Simulation
from mettagrid.test_support.map_builders import ObjectNameMapBuilder


def create_vibe_prediction_env(
    vibe_predictions: dict,
    max_steps: int = 100,
    initial_carbon: int = 10,
    with_assembler: bool = False,
) -> Simulation:
    """Create env with vibe prediction config.

    Args:
        vibe_predictions: Dict mapping vibe name to VibePredictionRule
        max_steps: Maximum steps per episode
        initial_carbon: Initial carbon in agent inventory
        with_assembler: If True, include an assembler that produces carbon

    Returns:
        Configured Simulation instance
    """
    # Map layout changes based on whether we need an assembler
    if with_assembler:
        game_map = [
            ["wall", "wall", "wall", "wall", "wall", "wall"],
            ["wall", "agent.red", "empty", "assembler", "empty", "wall"],
            ["wall", "empty", "empty", "empty", "empty", "wall"],
            ["wall", "wall", "wall", "wall", "wall", "wall"],
        ]
    else:
        game_map = [
            ["wall", "wall", "wall", "wall", "wall"],
            ["wall", "agent.red", "empty", "empty", "wall"],
            ["wall", "empty", "empty", "empty", "wall"],
            ["wall", "wall", "wall", "wall", "wall"],
        ]

    objects = {"wall": WallConfig()}

    if with_assembler:
        objects["assembler"] = AssemblerConfig(
            name="assembler",
            protocols=[
                # Protocol that produces 1 carbon with no cooldown
                ProtocolConfig(input_resources={}, output_resources={"carbon": 1}, cooldown=0)
            ],
        )

    game_config = GameConfig(
        max_steps=max_steps,
        num_agents=1,
        resource_names=["carbon", "heart"],
        actions=ActionsConfig(
            noop=NoopActionConfig(enabled=True),
            move=MoveActionConfig(enabled=True),
            change_vibe=ChangeVibeActionConfig(
                enabled=True,
                vibes=[
                    Vibe(symbol="X", name="default"),
                    Vibe(symbol="C", name="carbon_a"),
                    Vibe(symbol="H", name="heart_a"),
                ],
            ),
        ),
        objects=objects,
        agent=AgentConfig(
            inventory=InventoryConfig(default_limit=100, initial={"carbon": initial_carbon}),
            vibe_predictions=vibe_predictions,
        ),
    )

    cfg = MettaGridConfig(game=game_config)
    cfg.game.map_builder = ObjectNameMapBuilder.Config(map_data=game_map)
    return Simulation(cfg, seed=42)


class TestVibePredictionIntegration:
    """Integration tests for vibe prediction rewards."""

    def test_no_reward_for_default_vibe(self):
        """Default vibe (ID 0) does not trigger predictions."""
        sim = create_vibe_prediction_env(
            vibe_predictions={"carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=1.0)},
            with_assembler=True,
        )

        agent = sim.agent(0)
        cumulative_reward = 0.0

        # Move to assembler and collect carbon while keeping default vibe
        agent.set_action("move_east")
        sim.step()
        cumulative_reward += agent.step_reward

        agent.set_action("move_east")
        sim.step()
        cumulative_reward += agent.step_reward

        # Even if we gain carbon, no vibe prediction reward should be given
        # because we're on default vibe (vibe ID 0)
        # Check episode stats for vibe_prediction.reward
        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        # vibe_prediction.reward should be 0 or not exist
        assert agent_stats.get("vibe_prediction.reward", 0) == 0, (
            f"Default vibe should not trigger predictions, got reward: {agent_stats.get('vibe_prediction.reward', 0)}"
        )

    def test_event_prediction_triggers_on_stat_change(self):
        """EventPredictionRule triggers when stat changes."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EventPredictionRule(
                    stat="carbon.gained",
                    min_delta=0,
                    base_reward=1.0,
                    max_horizon=100,
                )
            },
            initial_carbon=0,
            with_assembler=True,
        )

        agent = sim.agent(0)

        # First, change vibe to carbon_a
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Wait a step to establish prediction window
        agent.set_action("noop")
        sim.step()

        # Move towards assembler to gain carbon
        agent.set_action("move_east")
        sim.step()

        # Move onto assembler to collect carbon
        agent.set_action("move_east")
        sim.step()

        # Check episode stats for vibe prediction reward
        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        # Should have triggered the prediction
        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward > 0, (
            f"Event prediction should trigger on carbon.gained, got reward: {prediction_reward}"
        )

    def test_range_prediction_triggers_when_in_range(self):
        """RangePredictionRule triggers while stat is within range."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": RangePredictionRule(
                    stat="carbon.amount",
                    min_value=5,
                    max_value=20,
                    base_reward=1.0,
                    max_horizon=100,
                )
            },
            initial_carbon=10,  # Within range [5, 20]
        )

        agent = sim.agent(0)

        # Change vibe to carbon_a
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Wait a step for prediction window
        agent.set_action("noop")
        sim.step()

        # Check episode stats
        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward > 0, (
            f"Range prediction should trigger when carbon.amount=10 is in range [5,20], got reward: {prediction_reward}"
        )

    def test_range_prediction_does_not_trigger_outside_range(self):
        """RangePredictionRule does not trigger when stat is outside range."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": RangePredictionRule(
                    stat="carbon.amount",
                    min_value=50,  # Agent only has 10
                    max_value=100,
                    base_reward=1.0,
                    max_horizon=100,
                )
            },
            initial_carbon=10,  # Below min_value of 50
        )

        agent = sim.agent(0)

        # Change vibe to carbon_a
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Wait a step
        agent.set_action("noop")
        sim.step()

        # Check episode stats
        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward == 0, (
            f"Range prediction should NOT trigger when carbon.amount=10 is outside range [50,100], "
            f"got reward: {prediction_reward}"
        )

    def test_reward_scales_with_lead_time(self):
        """Longer lead time gives higher reward (logarithmic scaling)."""
        # Test that reward increases with lead time using the formula:
        # reward = base * log(1 + lead_time) / log(1 + max_horizon)
        base_reward = 1.0
        max_horizon = 100

        # Create env for short lead time test
        sim_short = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EventPredictionRule(
                    stat="carbon.gained",
                    min_delta=0,
                    base_reward=base_reward,
                    max_horizon=max_horizon,
                )
            },
            initial_carbon=0,
            with_assembler=True,
        )

        agent = sim_short.agent(0)

        # Set vibe immediately before gaining carbon (lead time = 1)
        agent.set_action("change_vibe_carbon_a")
        sim_short.step()

        # Move to assembler quickly
        agent.set_action("move_east")
        sim_short.step()
        agent.set_action("move_east")
        sim_short.step()

        stats_short = sim_short.episode_stats
        reward_short = stats_short["agent"][0].get("vibe_prediction.reward", 0)

        # Create env for longer lead time test
        sim_long = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EventPredictionRule(
                    stat="carbon.gained",
                    min_delta=0,
                    base_reward=base_reward,
                    max_horizon=max_horizon,
                )
            },
            initial_carbon=0,
            with_assembler=True,
        )

        agent = sim_long.agent(0)

        # Set vibe early
        agent.set_action("change_vibe_carbon_a")
        sim_long.step()

        # Wait several steps before gaining carbon (longer lead time)
        for _ in range(10):
            agent.set_action("noop")
            sim_long.step()

        # Now gain carbon
        agent.set_action("move_east")
        sim_long.step()
        agent.set_action("move_east")
        sim_long.step()

        stats_long = sim_long.episode_stats
        reward_long = stats_long["agent"][0].get("vibe_prediction.reward", 0)

        # Longer lead time should give higher reward
        assert reward_long > reward_short, (
            f"Longer lead time should give higher reward. "
            f"Short lead time reward: {reward_short}, Long lead time reward: {reward_long}"
        )

    def test_vibe_change_resets_lead_time(self):
        """Changing vibe resets the lead time counter."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EventPredictionRule(
                    stat="carbon.gained",
                    min_delta=0,
                    base_reward=1.0,
                    max_horizon=100,
                )
            },
            initial_carbon=0,
            with_assembler=True,
        )

        agent = sim.agent(0)

        # Set vibe to carbon_a
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Wait several steps
        for _ in range(5):
            agent.set_action("noop")
            sim.step()

        # Change to heart_a (no prediction configured)
        agent.set_action("change_vibe_heart_a")
        sim.step()

        # Change back to carbon_a - this resets the lead time
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Immediately gain carbon (short lead time)
        agent.set_action("move_east")
        sim.step()
        agent.set_action("move_east")
        sim.step()

        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        # The reward should reflect the short lead time since vibe change reset it
        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward > 0, f"Should still get prediction reward after vibe change, got: {prediction_reward}"


class TestVibePredictionEndState:
    """Tests for EndStatePredictionRule which evaluates at episode end."""

    def test_end_state_rule_triggers_at_episode_end(self):
        """EndStatePredictionRule is evaluated at episode end."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EndStatePredictionRule(
                    stat="carbon.amount",
                    min_value=5,
                    base_reward=10.0,
                    max_horizon=100,
                )
            },
            initial_carbon=10,  # Above min_value
            max_steps=5,  # Short episode
        )

        agent = sim.agent(0)

        # Set vibe to carbon_a at start
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Run until episode ends
        while not sim.is_done():
            agent.set_action("noop")
            sim.step()

        # At episode end, EndStatePredictionRule should have been evaluated
        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward > 0, (
            f"EndStatePredictionRule should trigger at episode end when carbon.amount > 5, "
            f"got reward: {prediction_reward}"
        )


class TestVibePredictionLogarithmicReward:
    """Test the logarithmic reward calculation formula."""

    def test_reward_formula_matches_expected(self):
        """Verify the reward calculation matches the expected formula.

        Uses EventPredictionRule since it triggers exactly once, making
        it easier to verify the exact reward formula.
        """
        # Formula: reward = base * log(1 + lead_time) / log(1 + max_horizon)
        base_reward = 2.0
        max_horizon = 50
        lead_time = 10

        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": EventPredictionRule(
                    stat="carbon.gained",
                    min_delta=0,
                    base_reward=base_reward,
                    max_horizon=max_horizon,
                )
            },
            initial_carbon=0,
            with_assembler=True,
        )

        agent = sim.agent(0)

        # Set vibe to carbon_a
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        # Wait for lead_time steps before gaining carbon
        for _ in range(lead_time - 1):
            agent.set_action("noop")
            sim.step()

        # Now gain carbon - this triggers the event prediction
        # Move towards assembler
        agent.set_action("move_east")
        sim.step()
        agent.set_action("move_east")
        sim.step()

        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        actual_reward = agent_stats.get("vibe_prediction.reward", 0)

        # Allow small floating point tolerance
        # Note: lead_time is actually lead_time + 2 due to the two move steps
        # So we need to recalculate the expected reward
        actual_lead_time = lead_time + 1  # +1 for the first move step
        recalculated_expected = base_reward * math.log(1 + actual_lead_time) / math.log(1 + max_horizon)

        assert abs(actual_reward - recalculated_expected) < 0.01, (
            f"Reward formula mismatch. Expected: {recalculated_expected:.4f}, Got: {actual_reward:.4f}"
        )

    def test_zero_lead_time_gives_zero_reward(self):
        """Lead time of 0 gives no reward."""
        # This tests the edge case where prediction triggers immediately
        # after vibe change (same step) - should give 0 reward

        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_a": RangePredictionRule(
                    stat="carbon.amount",
                    min_value=0,  # Always in range
                    base_reward=1.0,
                    max_horizon=100,
                )
            },
            initial_carbon=10,
        )

        agent = sim.agent(0)

        # After vibe change, range rule should trigger but lead_time = 0
        # because vibe_set_step == current_step
        # This actually gives lead_time = 0 which returns 0 reward
        agent.set_action("change_vibe_carbon_a")
        sim.step()

        stats = sim.episode_stats
        agent_stats = stats["agent"][0]

        # On the same step as vibe change, lead_time = 0, so reward should be 0
        prediction_reward = agent_stats.get("vibe_prediction.reward", 0)
        assert prediction_reward == 0, f"Zero lead time should give zero reward, got: {prediction_reward}"
