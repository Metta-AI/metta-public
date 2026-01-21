#!/usr/bin/env python3

"""Test StatsMutation configuration."""

import pytest

from mettagrid.config.mutation_config import StatsMutation, StatsTarget, logStat


class TestStatsMutation:
    """Tests for StatsMutation configuration."""

    def test_stats_mutation_creation(self):
        """Test creating StatsMutation directly."""
        m = StatsMutation(stat="event.boundary_crossed", delta=1)
        assert m.mutation_type == "stats"
        assert m.stat == "event.boundary_crossed"
        assert m.delta == 1

    def test_log_stat_helper(self):
        """Test logStat helper function."""
        m = logStat("event.fired", delta=5)
        assert isinstance(m, StatsMutation)
        assert m.mutation_type == "stats"
        assert m.stat == "event.fired"
        assert m.delta == 5

    def test_log_stat_helper_default_delta(self):
        """Test logStat helper with default delta."""
        m = logStat("event.count")
        assert m.mutation_type == "stats"
        assert m.stat == "event.count"
        assert m.delta == 1

    def test_stats_mutation_serialization(self):
        """Test StatsMutation serialization."""
        m = StatsMutation(stat="test.stat", delta=10)
        data = m.model_dump()
        assert data["mutation_type"] == "stats"
        assert data["stat"] == "test.stat"
        assert data["delta"] == 10

    def test_stats_mutation_deserialization(self):
        """Test StatsMutation deserialization."""
        m = StatsMutation(stat="test.stat", delta=3)
        json_str = m.model_dump_json()
        restored = StatsMutation.model_validate_json(json_str)
        assert restored.mutation_type == "stats"
        assert restored.stat == "test.stat"
        assert restored.delta == 3


class TestStatsTarget:
    """Tests for StatsTarget enum and integration with StatsMutation."""

    def test_default_target_is_collective(self):
        """Default target should be COLLECTIVE."""
        m = StatsMutation(stat="test.stat", delta=1)
        assert m.target == StatsTarget.COLLECTIVE

    def test_explicit_target_game(self):
        """Can explicitly set target to GAME."""
        m = StatsMutation(stat="test.stat", delta=1, target=StatsTarget.GAME)
        assert m.target == StatsTarget.GAME

    def test_explicit_target_agent(self):
        """Can explicitly set target to AGENT."""
        m = StatsMutation(stat="test.stat", delta=1, target=StatsTarget.AGENT)
        assert m.target == StatsTarget.AGENT

    def test_explicit_target_collective(self):
        """Can explicitly set target to COLLECTIVE."""
        m = StatsMutation(stat="test.stat", delta=1, target=StatsTarget.COLLECTIVE)
        assert m.target == StatsTarget.COLLECTIVE

    def test_target_persists_through_serialization(self):
        """Target should persist through serialization/deserialization."""
        m = StatsMutation(stat="test.stat", delta=1, target=StatsTarget.GAME)
        data = m.model_dump()
        restored = StatsMutation.model_validate(data)
        assert restored.target == StatsTarget.GAME

    def test_target_persists_through_json_serialization(self):
        """Target should persist through JSON serialization/deserialization."""
        m = StatsMutation(stat="test.stat", delta=1, target=StatsTarget.AGENT)
        json_str = m.model_dump_json()
        restored = StatsMutation.model_validate_json(json_str)
        assert restored.target == StatsTarget.AGENT


class TestLogStatHelper:
    """Tests for logStat helper function with target parameter."""

    def test_log_stat_default_target(self):
        """logStat should default to COLLECTIVE target."""
        m = logStat("event.fired")
        assert m.target == StatsTarget.COLLECTIVE

    def test_log_stat_with_game_target(self):
        """logStat should accept GAME target."""
        m = logStat("event.fired", target=StatsTarget.GAME)
        assert m.target == StatsTarget.GAME
        assert m.stat == "event.fired"

    def test_log_stat_with_agent_target(self):
        """logStat should accept AGENT target."""
        m = logStat("event.fired", delta=5, target=StatsTarget.AGENT)
        assert m.target == StatsTarget.AGENT
        assert m.delta == 5

    @pytest.mark.parametrize(
        "target",
        [
            StatsTarget.GAME,
            StatsTarget.AGENT,
            StatsTarget.COLLECTIVE,
        ],
    )
    def test_log_stat_all_targets(self, target):
        """logStat should work with all target types."""
        m = logStat("event.test", delta=1, target=target)
        assert m.target == target
        # Verify serialization round-trip
        restored = StatsMutation.model_validate_json(m.model_dump_json())
        assert restored.target == target


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
