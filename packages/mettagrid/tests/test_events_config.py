#!/usr/bin/env python3

"""Test event configuration classes and helper functions."""

from mettagrid.config.event_config import EventConfig, once, periodic
from mettagrid.config.filter_config import (
    NearFilter,
    TagFilter,
    hasTag,
    isAlignedTo,
    isNear,
)
from mettagrid.config.mettagrid_config import GameConfig, MettaGridConfig
from mettagrid.config.mutation_config import (
    AlignToCollectiveMutation,
    LogStat,
    StatsMutation,
    alignTo,
)


class TestPeriodicHelper:
    """Tests for the periodic() helper function."""

    def test_periodic_basic(self):
        """Test basic periodic timestep generation."""
        result = periodic(start=100, period=50, end=300)
        assert result == [100, 150, 200, 250, 300]

    def test_periodic_no_end(self):
        """Test periodic without explicit end defaults to 100000."""
        result = periodic(start=0, period=10000)
        # Should generate: 0, 10000, 20000, ..., 100000
        assert result[0] == 0
        assert result[-1] == 100000
        assert len(result) == 11

    def test_periodic_single_step(self):
        """Test periodic with period larger than range."""
        result = periodic(start=50, period=100, end=50)
        assert result == [50]


class TestOnceHelper:
    """Tests for the once() helper function."""

    def test_once_basic(self):
        """Test once returns single-element list."""
        result = once(500)
        assert result == [500]


class TestTagFilter:
    """Tests for TagFilter configuration."""

    def test_tag_filter_creation(self):
        """Test creating TagFilter directly."""
        f = TagFilter(name="type", value="assembler")
        assert f.filter_type == "tag"
        assert f.name == "type"
        assert f.value == "assembler"

    def test_has_tag_helper(self):
        """Test hasTag helper function."""
        f = hasTag("type", "charger")
        assert isinstance(f, TagFilter)
        assert f.filter_type == "tag"
        assert f.name == "type"
        assert f.value == "charger"

    def test_tag_filter_serialization(self):
        """Test TagFilter serialization."""
        f = TagFilter(name="type", value="battery_station")
        data = f.model_dump()
        assert data["filter_type"] == "tag"
        assert data["name"] == "type"
        assert data["value"] == "battery_station"


class TestIsAlignedToHelper:
    """Tests for isAlignedTo helper function (creates TagFilter with collective)."""

    def test_is_aligned_to_creation(self):
        """Test isAlignedTo creates TagFilter with collective name."""
        f = isAlignedTo("cogs")
        assert isinstance(f, TagFilter)
        assert f.filter_type == "tag"
        assert f.name == "collective"
        assert f.value == "cogs"

    def test_is_aligned_to_serialization(self):
        """Test isAlignedTo result serialization."""
        f = isAlignedTo("clips")
        data = f.model_dump()
        assert data["filter_type"] == "tag"
        assert data["name"] == "collective"
        assert data["value"] == "clips"


class TestNearFilter:
    """Tests for NearFilter configuration."""

    def test_near_filter_creation(self):
        """Test creating NearFilter directly."""
        f = isNear(isAlignedTo("clips"), radius=2)
        assert f.filter_type == "near"
        assert len(f.inner_filters) == 1
        assert f.radius == 2

    def test_is_near_helper(self):
        """Test isNear helper function."""
        f = isNear(isAlignedTo("cogs"), radius=3)
        assert isinstance(f, NearFilter)
        assert f.filter_type == "near"
        assert len(f.inner_filters) == 1
        assert f.radius == 3

    def test_near_filter_default_radius(self):
        """Test isNear with default radius."""
        f = isNear(isAlignedTo("team_a"))
        assert f.radius == 1

    def test_near_filter_serialization(self):
        """Test NearFilter serialization."""
        f = isNear(isAlignedTo("team_a"), radius=2)
        data = f.model_dump()
        assert data["filter_type"] == "near"
        assert len(data["inner_filters"]) == 1
        assert data["radius"] == 2


class TestAlignToCollectiveMutation:
    """Tests for AlignToCollectiveMutation configuration."""

    def test_align_to_collective_mutation_creation(self):
        """Test creating AlignToCollectiveMutation directly."""
        m = AlignToCollectiveMutation(collective="cogs")
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "cogs"
        assert m.target == "target"

    def test_align_to_collective_helper(self):
        """Test alignTo helper function."""
        m = alignTo("clips")
        assert isinstance(m, AlignToCollectiveMutation)
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "clips"

    def test_align_to_collective_mutation_serialization(self):
        """Test AlignToCollectiveMutation serialization."""
        m = AlignToCollectiveMutation(collective="team_red")
        data = m.model_dump()
        assert data["mutation_type"] == "align_to_collective"
        assert data["collective"] == "team_red"
        assert data["target"] == "target"


class TestStatsMutation:
    """Tests for StatsMutation configuration."""

    def test_stats_mutation_creation(self):
        """Test creating StatsMutation directly."""
        m = StatsMutation(stat="event.boundary_crossed", delta=1)
        assert m.mutation_type == "stats"
        assert m.stat == "event.boundary_crossed"
        assert m.delta == 1

    def test_stats_mutation_default_delta(self):
        """Test StatsMutation with default delta."""
        m = StatsMutation(stat="custom.metric")
        assert m.delta == 1

    def test_log_stat_helper(self):
        """Test LogStat helper function."""
        m = LogStat("event.test")
        assert isinstance(m, StatsMutation)
        assert m.mutation_type == "stats"
        assert m.stat == "event.test"
        assert m.delta == 1

    def test_log_stat_helper_with_delta(self):
        """Test LogStat helper function with custom delta."""
        m = LogStat("event.damage", delta=5)
        assert m.stat == "event.damage"
        assert m.delta == 5

    def test_stats_mutation_serialization(self):
        """Test StatsMutation serialization."""
        m = StatsMutation(stat="event.test", delta=3)
        data = m.model_dump()
        assert data["mutation_type"] == "stats"
        assert data["stat"] == "event.test"
        assert data["delta"] == 3


class TestEventConfig:
    """Tests for EventConfig configuration."""

    def test_event_config_creation(self):
        """Test creating EventConfig."""
        event = EventConfig(
            name="test_event",
            timesteps=[100, 200, 300],
            filters=[hasTag("type", "charger")],
            mutations=[LogStat("event.test")],
        )
        assert event.name == "test_event"
        assert event.timesteps == [100, 200, 300]
        assert len(event.filters) == 1
        assert len(event.mutations) == 1

    def test_event_config_with_periodic(self):
        """Test EventConfig with periodic timesteps."""
        event = EventConfig(
            name="periodic_event",
            timesteps=periodic(start=0, period=100, end=500),
            filters=[HasTag("agent"), BelongsToCollective("cogs")],
            mutations=[AlignToCollective("clips")],
        )
        assert event.timesteps == [0, 100, 200, 300, 400, 500]

    def test_event_config_with_once(self):
        """Test EventConfig with once timestep."""
        event = EventConfig(
            name="one_time_event",
            timesteps=once(1000),
            filters=[HasTag("agent")],
            mutations=[LogStat("event.triggered")],
        )
        assert event.timesteps == [1000]

    def test_event_config_serialization(self):
        """Test EventConfig serialization."""
        event = EventConfig(
            name="proximity_event",
            timesteps=[50, 100],
            filters=[HasTag("agent"), NearCollective("cogs", radius=2)],
            mutations=[LogStat("proximity.touched")],
        )
        data = event.model_dump()
        assert data["name"] == "proximity_event"
        assert data["timesteps"] == [50, 100]
        assert len(data["filters"]) == 2
        assert data["filters"][0]["filter_type"] == "object_type"
        assert data["filters"][1]["filter_type"] == "near_collective"
        assert len(data["mutations"]) == 1
        assert data["mutations"][0]["mutation_type"] == "stats"

    def test_event_config_deserialization(self):
        """Test EventConfig deserialization."""
        event = EventConfig(
            name="test",
            timesteps=[100],
            filters=[hasTag("type", "agent"), isAlignedTo("team1")],
            mutations=[LogStat("test.stat")],
        )
        json_str = event.model_dump_json()
        restored = EventConfig.model_validate_json(json_str)
        assert restored.name == "test"
        assert restored.timesteps == [100]
        assert len(restored.filters) == 2
        assert len(restored.mutations) == 1


class TestEventsInGameConfig:
    """Tests for events integration in GameConfig."""

    def test_game_config_with_events(self):
        """Test GameConfig with events field."""
        config = GameConfig(
            num_agents=4,
            events={
                "periodic_stat": EventConfig(
                    name="periodic_stat",
                    timesteps=periodic(0, 100, 500),
                    filters=[HasTag("agent")],
                    mutations=[LogStat("tick.marker")],
                ),
                "proximity_check": EventConfig(
                    name="proximity_check",
                    timesteps=once(250),
                    filters=[HasTag("assembler"), NearCollective("team_a", radius=2)],
                    mutations=[AlignToCollective("neutral")],
                ),
            },
        )
        assert len(config.events) == 2
        assert config.events["periodic_stat"].name == "periodic_stat"
        assert config.events["proximity_check"].name == "proximity_check"

    def test_game_config_events_serialization(self):
        """Test GameConfig events serialization."""
        config = GameConfig(
            num_agents=2,
            events={
                "test_event": EventConfig(
                    name="test_event",
                    timesteps=[100],
                    filters=[hasTag("type", "charger")],
                    mutations=[LogStat("event.test")],
                )
            },
        )
        data = config.model_dump()
        assert "events" in data
        assert len(data["events"]) == 1
        assert data["events"]["test_event"]["name"] == "test_event"

    def test_metta_grid_config_with_events(self):
        """Test MettaGridConfig with events."""
        config = MettaGridConfig.EmptyRoom(num_agents=4)
        config.game.events = {
            "room_event": EventConfig(
                name="room_event",
                timesteps=once(500),
                filters=[HasTag("agent")],
                mutations=[LogStat("event.room")],
            )
        }
        # Serialize and deserialize
        json_str = config.model_dump_json()
        restored = MettaGridConfig.model_validate_json(json_str)
        assert len(restored.game.events) == 1
        assert restored.game.events["room_event"].name == "room_event"


class TestFilterPolymorphism:
    """Tests for filter type polymorphism in events."""

    def test_mixed_filters_serialization(self):
        """Test serialization of events with mixed filter types."""
        event = EventConfig(
            name="mixed_filters",
            timesteps=[100],
            filters=[
                hasTag("type", "charger"),
                isAlignedTo("cogs"),
                isNear(isAlignedTo("team_b"), radius=2),
            ],
            mutations=[],
        )
        data = event.model_dump()
        assert len(data["filters"]) == 3
        assert data["filters"][0]["filter_type"] == "tag"
        assert data["filters"][1]["filter_type"] == "tag"  # isAlignedTo returns TagFilter
        assert data["filters"][2]["filter_type"] == "near"

    def test_mixed_filters_deserialization(self):
        """Test deserialization restores correct filter types."""
        event = EventConfig(
            name="mixed_filters",
            timesteps=[100],
            filters=[
                hasTag("type", "charger"),
                isAlignedTo("cogs"),
                isNear(isAlignedTo("team_a"), radius=1),
            ],
            mutations=[],
        )
        json_str = event.model_dump_json()
        restored = EventConfig.model_validate_json(json_str)
        assert len(restored.filters) == 3
        assert isinstance(restored.filters[0], TagFilter)
        assert isinstance(restored.filters[1], TagFilter)  # isAlignedTo returns TagFilter
        assert isinstance(restored.filters[2], NearFilter)


class TestMutationPolymorphism:
    """Tests for mutation type polymorphism in events."""

    def test_mixed_mutations_serialization(self):
        """Test serialization of events with mixed mutation types."""
        event = EventConfig(
            name="mixed_mutations",
            timesteps=[100],
            filters=[HasTag("agent")],
            mutations=[
                alignTo("team_a"),
                LogStat("event.test", delta=5),
            ],
        )
        data = event.model_dump()
        assert len(data["mutations"]) == 2
        assert data["mutations"][0]["mutation_type"] == "align_to_collective"
        assert data["mutations"][1]["mutation_type"] == "stats"

    def test_mixed_mutations_deserialization(self):
        """Test deserialization restores correct mutation types."""
        event = EventConfig(
            name="mixed_mutations",
            timesteps=[100],
            filters=[HasTag("agent")],
            mutations=[
                alignTo("team_a"),
                LogStat("event.test", delta=5),
            ],
        )
        json_str = event.model_dump_json()
        restored = EventConfig.model_validate_json(json_str)
        assert len(restored.mutations) == 2
        assert isinstance(restored.mutations[0], AlignToCollectiveMutation)
        assert isinstance(restored.mutations[1], StatsMutation)
        assert restored.mutations[0].collective == "team_a"
        assert restored.mutations[1].delta == 5


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
