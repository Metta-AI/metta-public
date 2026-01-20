#!/usr/bin/env python3

"""Tests for NearFilter (isNear) and related event configurations.

These tests verify:
1. NearFilter configuration and serialization
2. Event configurations using isNear with alignTo
3. Serialization/deserialization of events with these filters
"""

import pytest

from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter_config import (
    NearCollective,
    NearFilter,
    hasTag,
    isAlignedTo,
    isNear,
    typeTag,
)
from mettagrid.config.mettagrid_config import (
    CollectiveConfig,
    MettaGridConfig,
)
from mettagrid.config.mutation_config import alignTo


class TestNearFilter:
    """Tests for NearFilter configuration."""

    def test_near_filter_creation(self):
        """Test creating NearFilter directly."""
        inner = isAlignedTo("clips")
        f = NearFilter(target_tag=typeTag("agent"), inner_filters=[inner], range=2)
        assert f.filter_type == "near"
        assert len(f.inner_filters) == 1
        assert f.range == 2

    def test_is_near_helper(self):
        """Test isNear helper function."""
        f = isNear(typeTag("agent"), range=3, filters=[isAlignedTo("cogs")])
        assert isinstance(f, NearFilter)
        assert f.filter_type == "near"
        assert len(f.inner_filters) == 1
        assert f.range == 3

    def test_is_near_default_range(self):
        """Test isNear with default range."""
        f = isNear(typeTag("agent"), filters=[isAlignedTo("team_a")])
        assert f.range == 1

    def test_near_filter_serialization(self):
        """Test NearFilter serialization."""
        f = isNear(typeTag("agent"), range=5, filters=[isAlignedTo("team_red")])
        data = f.model_dump()
        assert data["filter_type"] == "near"
        assert data["range"] == 5
        assert len(data["inner_filters"]) == 1

    def test_near_filter_deserialization(self):
        """Test NearFilter deserialization."""
        f = isNear(typeTag("agent"), range=3, filters=[isAlignedTo("team_blue")])
        json_str = f.model_dump_json()
        restored = NearFilter.model_validate_json(json_str)
        assert len(restored.inner_filters) == 1
        assert restored.range == 3


class TestAlignToMutation:
    """Tests for alignTo mutation helper."""

    def test_align_to_collective(self):
        """Test alignTo with a collective name."""
        m = alignTo("clips")
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "clips"

    def test_align_to_none_removes_alignment(self):
        """Test alignTo(None) removes alignment."""
        m = alignTo(None)
        assert m.mutation_type == "alignment"
        assert m.target == "target"
        assert m.align_to == "none"

    def test_align_to_serialization(self):
        """Test alignTo mutation serialization."""
        m = alignTo(None)
        data = m.model_dump()
        assert data["mutation_type"] == "alignment"
        assert data["align_to"] == "none"


class TestTakeoverEventConfigs:
    """Tests for event configurations used in territorial takeover mechanics."""

    def test_event_config_with_near_filter_and_align(self):
        """Test EventConfig with isNear filter and alignTo mutation."""
        event = EventConfig(
            name="expand_territory",
            target_tag="building",
            timesteps=periodic(start=100, period=100, end=500),
            filters=[hasTag("building"), NearCollective("team_b", radius=2)],
            mutations=[alignTo("team_b")],
        )
        assert event.name == "expand_territory"
        assert event.timesteps == [100, 200, 300, 400, 500]
        assert len(event.filters) == 2
        assert event.filters[0].filter_type == "object_type"
        assert event.filters[0].tag == "building"
        assert event.filters[1].filter_type == "near_collective"
        assert event.filters[1].collective == "team_b"
        assert event.filters[1].radius == 2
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
                target_tag="building",
                timesteps=periodic(start=100, period=100, end=500),
                filters=[hasTag("building"), NearCollective("team_b", radius=1)],
                mutations=[alignTo("team_b")],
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
                target_tag="building",
                timesteps=[100, 200],
                filters=[hasTag("building"), NearCollective("attackers", radius=1)],
                mutations=[alignTo("attackers")],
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
        assert len(e2.filters) == 2
        assert e2.filters[0].filter_type == "object_type"
        assert e2.filters[0].tag == "building"
        assert e2.filters[1].filter_type == "near_collective"
        assert e2.filters[1].collective == "attackers"
        assert e2.filters[1].radius == 1
        assert len(e2.mutations) == 1
        assert e2.mutations[0].mutation_type == "align_to_collective"
        assert e2.mutations[0].collective == "attackers"


class TestFilterPolymorphismWithNearFilter:
    """Tests for filter type polymorphism including NearFilter."""

    def test_mixed_filters_with_near_filter(self):
        """Test serialization of events with mixed filter types including NearFilter."""

        event = EventConfig(
            name="mixed_filters",
            target_tag=typeTag("building"),
            timesteps=[100],
            filters=[
                hasTag("type:building"),  # ObjectTypeFilter required for events
                isAlignedTo("team_a"),
                isNear(typeTag("agent"), range=2, filters=[isAlignedTo("team_b")]),
            ],
            mutations=[],
        )
        data = event.model_dump()
        assert len(data["filters"]) == 3
        assert data["filters"][0]["filter_type"] == "object_type"
        assert data["filters"][1]["filter_type"] == "collective"  # isAlignedTo returns CollectiveFilter
        assert data["filters"][2]["filter_type"] == "near"

    def test_mixed_filters_deserialization(self):
        """Test deserialization restores correct filter types including NearFilter."""
        from mettagrid.config.filter_config import CollectiveFilter, ObjectTypeFilter

        event = EventConfig(
            name="mixed_filters",
            target_tag=typeTag("junction"),
            timesteps=[100],
            filters=[
                hasTag("type:junction"),  # ObjectTypeFilter required for events
                isAlignedTo("cogs"),
                isNear(typeTag("agent"), range=1, filters=[isAlignedTo("clips")]),
            ],
            mutations=[],
        )
        json_str = event.model_dump_json()
        restored = EventConfig.model_validate_json(json_str)
        assert len(restored.filters) == 3
        assert isinstance(restored.filters[0], ObjectTypeFilter)
        assert isinstance(restored.filters[1], CollectiveFilter)
        assert isinstance(restored.filters[2], NearFilter)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
