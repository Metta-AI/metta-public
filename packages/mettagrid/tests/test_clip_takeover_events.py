#!/usr/bin/env python3

"""Tests for NearCollective filter and related event configurations.

These tests verify:
1. NearCollective filter configuration and serialization
2. Event configurations using NearCollective with AlignToCollective
3. Serialization/deserialization of events with these filters
"""

import pytest

from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter_config import NearCollective
from mettagrid.config.mettagrid_config import (
    CollectiveConfig,
    MettaGridConfig,
)
from mettagrid.config.mutation_config import AlignToCollective, RemoveAlignment


class TestNearCollectiveFilter:
    """Tests for NearCollective filter configuration."""

    def test_near_collective_filter_creation(self):
        """Test creating NearCollectiveFilter directly."""
        from mettagrid.config.filter_config import NearCollectiveFilter

        f = NearCollectiveFilter(collective="clips", radius=2)
        assert f.filter_type == "near_collective"
        assert f.collective == "clips"
        assert f.radius == 2

    def test_near_collective_helper(self):
        """Test NearCollective helper function."""
        from mettagrid.config.filter_config import NearCollectiveFilter

        f = NearCollective("cogs", radius=3)
        assert isinstance(f, NearCollectiveFilter)
        assert f.filter_type == "near_collective"
        assert f.collective == "cogs"
        assert f.radius == 3

    def test_near_collective_default_radius(self):
        """Test NearCollective with default radius."""
        f = NearCollective("team_a")
        assert f.radius == 1

    def test_near_collective_serialization(self):
        """Test NearCollective filter serialization."""
        from mettagrid.config.filter_config import NearCollectiveFilter

        f = NearCollectiveFilter(collective="team_red", radius=5)
        data = f.model_dump()
        assert data["filter_type"] == "near_collective"
        assert data["collective"] == "team_red"
        assert data["radius"] == 5

    def test_near_collective_deserialization(self):
        """Test NearCollective filter deserialization."""
        from mettagrid.config.filter_config import NearCollectiveFilter

        f = NearCollectiveFilter(collective="team_blue", radius=3)
        json_str = f.model_dump_json()
        restored = NearCollectiveFilter.model_validate_json(json_str)
        assert restored.collective == "team_blue"
        assert restored.radius == 3


class TestRemoveAlignmentMutation:
    """Tests for RemoveAlignment mutation configuration."""

    def test_remove_alignment_creation(self):
        """Test creating RemoveAlignment mutation."""
        m = RemoveAlignment()
        assert m.mutation_type == "alignment"
        assert m.target == "target"

    def test_remove_alignment_serialization(self):
        """Test RemoveAlignment mutation serialization."""
        m = RemoveAlignment()
        data = m.model_dump()
        assert data["mutation_type"] == "alignment"
        assert data["align_to"] == "none"


class TestTakeoverEventConfigs:
    """Tests for event configurations used in territorial takeover mechanics."""

    def test_event_config_with_near_collective_and_align(self):
        """Test EventConfig with NearCollective filter and AlignToCollective mutation."""
        event = EventConfig(
            name="expand_territory",
            timesteps=periodic(start=100, period=100, end=500),
            filters=[NearCollective("team_b", radius=2)],
            mutations=[AlignToCollective("team_b")],
        )
        assert event.name == "expand_territory"
        assert event.timesteps == [100, 200, 300, 400, 500]
        assert len(event.filters) == 1
        assert event.filters[0].filter_type == "near_collective"
        assert event.filters[0].collective == "team_b"
        assert event.filters[0].radius == 2
        assert len(event.mutations) == 1
        assert event.mutations[0].mutation_type == "align_to_collective"
        assert event.mutations[0].collective == "team_b"

    def test_game_config_with_takeover_events(self):
        """Test GameConfig with territorial takeover events configured."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True)
        cfg.game.collectives = {
            "team_a": CollectiveConfig(),
            "team_b": CollectiveConfig(),
        }
        cfg.game.events = {
            "expand_territory": EventConfig(
                name="expand_territory",
                timesteps=periodic(start=100, period=100, end=500),
                filters=[NearCollective("team_b", radius=1)],
                mutations=[AlignToCollective("team_b")],
            ),
        }
        assert len(cfg.game.events) == 1
        assert "expand_territory" in cfg.game.events

    def test_events_serialization_roundtrip(self):
        """Test that takeover events survive serialization/deserialization."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True)
        cfg.game.collectives = {
            "attackers": CollectiveConfig(),
            "defenders": CollectiveConfig(),
        }
        cfg.game.events = {
            "capture_territory": EventConfig(
                name="capture_territory",
                timesteps=[100, 200],
                filters=[NearCollective("attackers", radius=1)],
                mutations=[AlignToCollective("attackers")],
            ),
        }

        # Serialize and deserialize
        json_str = cfg.model_dump_json()
        restored = MettaGridConfig.model_validate_json(json_str)

        # Verify events are preserved
        assert len(restored.game.events) == 1

        # Verify capture_territory event
        e2 = restored.game.events["capture_territory"]
        assert e2.timesteps == [100, 200]
        assert len(e2.filters) == 1
        assert e2.filters[0].filter_type == "near_collective"
        assert e2.filters[0].collective == "attackers"
        assert e2.filters[0].radius == 1
        assert len(e2.mutations) == 1
        assert e2.mutations[0].mutation_type == "align_to_collective"
        assert e2.mutations[0].collective == "attackers"


class TestFilterPolymorphismWithNearCollective:
    """Tests for filter type polymorphism including NearCollective."""

    def test_mixed_filters_with_near_collective(self):
        """Test serialization of events with mixed filter types including NearCollective."""
        from mettagrid.config.filter_config import (
            BelongsToCollective,
            HasTag,
        )

        event = EventConfig(
            name="mixed_filters",
            timesteps=[100],
            filters=[
                HasTag("building"),
                BelongsToCollective("team_a"),
                NearCollective("team_b", radius=2),
            ],
            mutations=[],
        )
        data = event.model_dump()
        assert len(data["filters"]) == 3
        assert data["filters"][0]["filter_type"] == "object_type"
        assert data["filters"][1]["filter_type"] == "collective"
        assert data["filters"][2]["filter_type"] == "near_collective"

    def test_mixed_filters_deserialization(self):
        """Test deserialization restores correct filter types including NearCollective."""
        from mettagrid.config.filter_config import (
            CollectiveFilter,
            NearCollectiveFilter,
            ObjectTypeFilter,
        )

        event = EventConfig(
            name="mixed_filters",
            timesteps=[100],
            filters=[
                ObjectTypeFilter(tag="junction"),
                CollectiveFilter(collective="cogs"),
                NearCollectiveFilter(collective="clips", radius=1),
            ],
            mutations=[],
        )
        json_str = event.model_dump_json()
        restored = EventConfig.model_validate_json(json_str)
        assert len(restored.filters) == 3
        assert isinstance(restored.filters[0], ObjectTypeFilter)
        assert isinstance(restored.filters[1], CollectiveFilter)
        assert isinstance(restored.filters[2], NearCollectiveFilter)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
