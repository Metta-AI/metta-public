"""Integration tests for mechanic curriculum with real environments."""

import pytest

from metta.cogworks.curriculum import CurriculumConfig, SingleTaskGenerator
from metta.cogworks.curriculum.mechanic_curriculum import (
    MechanicCurriculumAlgorithm,
    MechanicCurriculumConfig,
)
from metta.cogworks.curriculum.mechanics import GameMechanic
from mettagrid.builder.envs import make_arena


@pytest.fixture
def arena_env():
    """Create a basic arena environment."""
    return make_arena(num_agents=4)


class TestMechanicCurriculumIntegration:
    """Integration tests with CurriculumConfig."""

    def test_curriculum_config_accepts_mechanic_algorithm(self, arena_env):
        """Test that CurriculumConfig works with MechanicCurriculumConfig."""
        config = CurriculumConfig(
            task_generator=SingleTaskGenerator.Config(env=arena_env),
            algorithm_config=MechanicCurriculumConfig(batch_size=2),
        )

        curriculum = config.make()
        assert curriculum is not None
        assert curriculum._algorithm is not None

    def test_curriculum_task_generation(self, arena_env):
        """Test that curriculum generates tasks correctly."""
        config = CurriculumConfig(
            task_generator=SingleTaskGenerator.Config(env=arena_env),
            algorithm_config=MechanicCurriculumConfig(batch_size=1),
        )

        curriculum = config.make()
        task = curriculum.get_task()

        assert task is not None
        assert task.get_env_cfg() is not None

    def test_ema_smoothing_affects_graduation(self, arena_env):
        """Test that EMA smoothing delays graduation appropriately."""
        mechanic = GameMechanic(
            name="smoothed",
            stat_keys=["agent.stat"],
            threshold=0.8,
            use_more_fn=lambda cfg: cfg,
        )

        # High smoothing (slow adaptation)
        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=0.1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=[mechanic])
        algo.set_base_config(arena_env)

        # Single high reading shouldn't graduate immediately
        algo.update_task_performance(0, 1.0, {"agent": {"stat": 1.0}})
        assert not algo.all_graduated

        # Multiple readings should eventually graduate
        for _ in range(20):
            algo.update_task_performance(0, 1.0, {"agent": {"stat": 1.0}})

        assert algo.all_graduated

    def test_multiple_mechanics_batch(self, arena_env):
        """Test promoting multiple mechanics simultaneously."""
        mechanics = [
            GameMechanic(name=f"m{i}", stat_keys=[f"agent.stat{i}"], threshold=0.5, use_more_fn=lambda cfg: cfg)
            for i in range(5)
        ]

        config = MechanicCurriculumConfig(batch_size=3, ema_alpha=1.0)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=mechanics)
        algo.set_base_config(arena_env)

        # Should have 3 active
        assert len(algo.active_mechanics) == 3

        # Graduate one by finding which mechanic is active and using its stat
        active_name = algo.active_mechanics[0]
        # Extract the stat key index from the mechanic
        active_mechanic = next(m for m in mechanics if m.name == active_name)
        stat_key = active_mechanic.stat_keys[0]  # e.g., "agent.stat0"
        parts = stat_key.split(".")
        stats = {parts[0]: {parts[1]: 1.0}}
        algo.update_task_performance(0, 1.0, stats)

        # Should still have 3 active (refilled)
        assert len(algo.active_mechanics) == 3

    def test_curriculum_stats_include_mechanic_stats(self, arena_env):
        """Test that curriculum stats include mechanic algorithm stats."""
        config = CurriculumConfig(
            task_generator=SingleTaskGenerator.Config(env=arena_env),
            algorithm_config=MechanicCurriculumConfig(batch_size=1),
        )

        curriculum = config.make()
        stats = curriculum.stats()

        # Should include algorithm stats with prefix
        assert any("mechanic" in k for k in stats.keys())

    def test_empty_stats_does_not_crash(self, arena_env):
        """Test that passing None stats doesn't crash."""
        config = MechanicCurriculumConfig(batch_size=1)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config)
        algo.set_base_config(arena_env)

        # Should not raise
        algo.update_task_performance(0, 1.0, None)
        algo.update_task_performance(0, 1.0, {})

    def test_zero_usage_stays_at_zero(self, arena_env):
        """Test that missing stats result in zero usage (not accumulation)."""
        mechanic = GameMechanic(
            name="test",
            stat_keys=["agent.stat"],
            threshold=1.0,
            use_more_fn=lambda cfg: cfg,
        )

        config = MechanicCurriculumConfig(batch_size=1, ema_alpha=0.5)
        algo = MechanicCurriculumAlgorithm(num_tasks=10, hypers=config, mechanics=[mechanic])
        algo.set_base_config(arena_env)

        # Update with empty stats
        for _ in range(10):
            algo.update_task_performance(0, 1.0, {"agent": {"other": 5.0}})

        # Usage should stay at 0
        assert algo._states["test"].recent_usage == 0.0
