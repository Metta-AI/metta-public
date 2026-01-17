"""Tests for mechanic-based curriculum."""

import pytest

from metta.cogworks.curriculum.mechanic_curriculum import (
    MechanicCurriculumAlgorithm,
    MechanicCurriculumConfig,
    MechanicState,
)
from metta.cogworks.curriculum.mechanics import GameMechanic, get_mechanics
from mettagrid.builder.envs import make_arena


@pytest.fixture
def arena_env():
    """Create a basic arena environment."""
    return make_arena(num_agents=4)


@pytest.fixture
def simple_mechanic():
    """Create a simple test mechanic."""
    return GameMechanic(
        name="test_attack",
        stat_keys=["agent.attack_count"],
        threshold=1.0,
        use_more_fn=lambda cfg: cfg,  # No-op for testing
    )


class TestGameMechanic:
    """Test GameMechanic base class."""

    def test_use_amount_single_stat(self, simple_mechanic):
        """Test use_amount with a single stat key."""
        stats = {"agent": {"attack_count": 5.0}}
        assert simple_mechanic.use_amount(stats) == 5.0

    def test_use_amount_missing_stat(self, simple_mechanic):
        """Test use_amount with missing stat returns 0."""
        stats = {"agent": {"other_stat": 10.0}}
        assert simple_mechanic.use_amount(stats) == 0.0

    def test_use_amount_nested_stat(self):
        """Test use_amount with deeply nested stats."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["game.chest.heart.deposited"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
        )
        stats = {"game": {"chest": {"heart": {"deposited": 3.5}}}}
        assert mechanic.use_amount(stats) == 3.5

    def test_use_amount_aggregation_sum(self):
        """Test sum aggregation."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.a", "agent.b"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
            aggregation="sum",
        )
        stats = {"agent": {"a": 2.0, "b": 3.0}}
        assert mechanic.use_amount(stats) == 5.0

    def test_use_amount_aggregation_mean(self):
        """Test mean aggregation."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.a", "agent.b"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
            aggregation="mean",
        )
        stats = {"agent": {"a": 2.0, "b": 4.0}}
        assert mechanic.use_amount(stats) == 3.0

    def test_use_amount_aggregation_max(self):
        """Test max aggregation."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.a", "agent.b"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
            aggregation="max",
        )
        stats = {"agent": {"a": 2.0, "b": 4.0}}
        assert mechanic.use_amount(stats) == 4.0

    def test_use_amount_aggregation_min(self):
        """Test min aggregation."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.a", "agent.b"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
            aggregation="min",
        )
        stats = {"agent": {"a": 2.0, "b": 4.0}}
        assert mechanic.use_amount(stats) == 2.0

    def test_use_more_modifies_config(self, arena_env):
        """Test that use_more can modify config."""

        def add_reward(cfg):
            if cfg.game.agent.rewards.inventory is None:
                cfg.game.agent.rewards.inventory = {}
            cfg.game.agent.rewards.inventory["test_resource"] = 0.5
            return cfg

        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.test"],
            threshold=1.0,
            use_more_fn=add_reward,
        )

        modified = mechanic.use_more(arena_env)

        # Original should not be modified (deep copy)
        orig_inv = arena_env.game.agent.rewards.inventory or {}
        assert "test_resource" not in orig_inv
        # Modified should have the reward
        assert modified.game.agent.rewards.inventory["test_resource"] == 0.5


class TestMechanicsRegistry:
    """Test mechanics registry."""

    def test_get_mechanics_returns_list(self):
        """Test that get_mechanics returns a list."""
        mechanics = get_mechanics()
        assert isinstance(mechanics, list)
        assert len(mechanics) > 0

    def test_mechanics_have_required_fields(self):
        """Test that all mechanics have required fields."""
        for m in get_mechanics():
            assert m.name
            assert m.stat_keys
            assert m.threshold > 0
            assert callable(m.use_more_fn)


class TestMechanicState:
    """Test MechanicState dataclass."""

    def test_default_values(self):
        """Test default state values."""
        state = MechanicState()
        assert state.graduated is False
        assert state.active is False
        assert state.recent_usage == 0.0


class TestMechanicCurriculumAlgorithm:
    """Test MechanicCurriculumAlgorithm."""

    def test_initialization(self, arena_env):
        """Test algorithm initializes correctly."""
        config = MechanicCurriculumConfig(batch_size=2)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        # Should have selected initial batch
        assert algo.active_mechanics
        assert len(algo.active_mechanics) <= config.batch_size

    def test_graduation_removes_mechanic(self, arena_env):
        """Test that hitting threshold graduates a mechanic."""
        # Create simple mechanic with low threshold
        mechanic = GameMechanic(
            name="easy_mechanic",
            stat_keys=["agent.test_stat"],
            threshold=0.5,
            use_more_fn=lambda cfg: cfg,
        )

        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=1.0)  # No smoothing
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=[mechanic])
        algo.set_base_config(arena_env)

        # Mechanic should be active
        assert "easy_mechanic" in algo.active_mechanics

        # Update with high usage
        algo.update_task_performance(0, 1.0, {"agent": {"test_stat": 1.0}})

        # Should be graduated
        assert "easy_mechanic" in algo.graduated_mechanics
        assert "easy_mechanic" not in algo.active_mechanics

    def test_batch_refill_on_graduation(self, arena_env):
        """Test that new mechanics are selected when one graduates."""
        mechanics = [
            GameMechanic(name=f"mechanic_{i}", stat_keys=["agent.stat"], threshold=0.5, use_more_fn=lambda cfg: cfg)
            for i in range(3)
        ]

        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=1.0)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=mechanics)
        algo.set_base_config(arena_env)

        initial_active = algo.active_mechanics[0]

        # Graduate the active mechanic
        algo.update_task_performance(0, 1.0, {"agent": {"stat": 1.0}})

        # Should have new active mechanic
        assert len(algo.active_mechanics) == 1
        assert algo.active_mechanics[0] != initial_active

    def test_all_graduated_state(self, arena_env):
        """Test behavior when all mechanics graduate."""
        mechanic = GameMechanic(
            name="only_mechanic",
            stat_keys=["agent.stat"],
            threshold=0.5,
            use_more_fn=lambda cfg: cfg,
        )

        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=1.0)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=[mechanic])
        algo.set_base_config(arena_env)

        # Graduate the only mechanic
        algo.update_task_performance(0, 1.0, {"agent": {"stat": 1.0}})

        assert algo.all_graduated
        assert len(algo.active_mechanics) == 0

    def test_stats_output(self, arena_env):
        """Test that stats are properly formatted."""
        config = MechanicCurriculumConfig(batch_size=1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        stats = algo.stats()

        assert "mechanic/graduated_count" in stats
        assert "mechanic/active_count" in stats
        assert "mechanic/total_count" in stats

    def test_checkpoint_restore(self, arena_env):
        """Test state can be saved and restored."""
        config = MechanicCurriculumConfig(batch_size=1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        # Modify state
        first_active = algo.active_mechanics[0]
        algo._states[first_active].recent_usage = 0.3

        # Save state
        state = algo.get_state()

        # Create new algorithm and restore
        algo2 = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo2.set_base_config(arena_env)
        algo2.load_state(state)

        assert algo2._states[first_active].recent_usage == 0.3

    def test_config_changes_on_graduation(self, arena_env):
        """Test that config changes when mechanics graduate."""

        def add_test_reward(cfg):
            if cfg.game.agent.rewards.inventory is None:
                cfg.game.agent.rewards.inventory = {}
            cfg.game.agent.rewards.inventory["test_item"] = 999.0
            return cfg

        mechanic = GameMechanic(
            name="reward_mechanic",
            stat_keys=["agent.stat"],
            threshold=0.5,
            use_more_fn=add_test_reward,
        )

        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=1.0)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=[mechanic])
        algo.set_base_config(arena_env)

        # Before graduation, config should have the reward
        cfg_before = algo.get_current_config()
        assert cfg_before.game.agent.rewards.inventory.get("test_item") == 999.0

        # Graduate
        algo.update_task_performance(0, 1.0, {"agent": {"stat": 1.0}})

        # After graduation, config should NOT have the reward (scaffolding removed)
        cfg_after = algo.get_current_config()
        after_inv = cfg_after.game.agent.rewards.inventory or {}
        assert after_inv.get("test_item") is None

    def test_score_tasks_returns_equal_scores(self, arena_env):
        """Test that score_tasks returns equal scores for all tasks."""
        config = MechanicCurriculumConfig(batch_size=1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        scores = algo.score_tasks([1, 2, 3])
        assert scores == {1: 1.0, 2: 1.0, 3: 1.0}

    def test_recommend_eviction_returns_none(self, arena_env):
        """Test that recommend_eviction returns None."""
        config = MechanicCurriculumConfig(batch_size=1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        assert algo.recommend_eviction([1, 2, 3]) is None
