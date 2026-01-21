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
    NearFilter,
    hasTag,
    isAlignedTo,
    isNear,
    typeTag,
)
from mettagrid.config.mettagrid_config import (
    CollectiveConfig,
    GridObjectConfig,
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
            filters=[hasTag("building"), isNear(target_tag="building", range=2, filters=[isAlignedTo("team_b")])],
            mutations=[alignTo("team_b")],
        )
        assert event.name == "expand_territory"
        assert event.timesteps == [100, 200, 300, 400, 500]
        assert len(event.filters) == 2
        assert event.filters[0].filter_type == "object_type"
        assert event.filters[0].tag == "building"
        assert event.filters[1].filter_type == "near"
        assert event.filters[1].range == 2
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
                filters=[hasTag("building"), isNear(target_tag="building", range=1, filters=[isAlignedTo("team_b")])],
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
        # Add a building object so the "building" tag exists
        cfg.game.objects["building"] = GridObjectConfig(name="building", tags=["building"])
        cfg.game.events = {
            "capture_territory": EventConfig(
                name="capture_territory",
                target_tag="building",
                timesteps=[100, 200],
                filters=[
                    hasTag("building"),
                    isNear(target_tag="building", range=1, filters=[isAlignedTo("attackers")]),
                ],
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
        assert e2.filters[1].filter_type == "near"
        assert e2.filters[1].range == 1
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


class TestNearFilterCppConversion:
    """Tests for NearFilter conversion to C++ configs."""

    def test_near_filter_cpp_conversion(self):
        """Test that NearFilter is properly converted to C++ config."""
        from mettagrid.config.mettagrid_c_config import convert_to_cpp_game_config

        cfg = MettaGridConfig.EmptyRoom(num_agents=2, with_walls=True)
        cfg.game.collectives = {
            "team_a": CollectiveConfig(),
            "team_b": CollectiveConfig(),
        }
        cfg.game.events = {
            "spread_territory": EventConfig(
                name="spread_territory",
                target_tag=typeTag("wall"),
                timesteps=[10, 20, 30],
                filters=[
                    hasTag("type:wall"),
                    isNear(target_tag=typeTag("wall"), range=3, filters=[isAlignedTo("team_b")]),
                ],
                mutations=[alignTo("team_b")],
                max_targets=1,
            ),
        }

        # Convert to C++ - should not raise
        cpp_config = convert_to_cpp_game_config(cfg.game)
        assert cpp_config is not None

    def test_near_filter_in_event_with_collective_inner_filter(self):
        """Test NearFilter with collective alignment as inner filter."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True)
        cfg.game.collectives = {
            "cogs": CollectiveConfig(),
            "clips": CollectiveConfig(),
        }
        cfg.game.events = {
            "clips_spread": EventConfig(
                name="clips_spread",
                target_tag=typeTag("wall"),
                timesteps=[100],
                filters=[
                    hasTag("type:wall"),
                    isNear(
                        target_tag=typeTag("wall"),
                        range=5,
                        filters=[isAlignedTo("clips")],
                    ),
                    isAlignedTo(None),  # Only unaligned walls
                ],
                mutations=[alignTo("clips")],
                max_targets=2,
            ),
        }

        # Serialize and deserialize to ensure config is valid
        json_str = cfg.model_dump_json()
        restored = MettaGridConfig.model_validate_json(json_str)
        assert len(restored.game.events) == 1

        event = restored.game.events["clips_spread"]
        assert len(event.filters) == 3
        assert event.filters[1].filter_type == "near"
        assert event.filters[1].range == 5
        assert len(event.filters[1].inner_filters) == 1

    def test_near_filter_target_tag_preserved(self):
        """Test that NearFilter target_tag is preserved through serialization."""
        f = isNear(target_tag=typeTag("junction"), range=10, filters=[isAlignedTo("clips")])
        data = f.model_dump()
        assert data["target_tag"] == "type:junction"
        assert data["range"] == 10

        restored = NearFilter.model_validate(data)
        assert restored.target_tag == "type:junction"
        assert restored.range == 10


class TestNearFilterSimulation:
    """Integration tests for NearFilter in actual simulation."""

    def test_near_filter_only_affects_objects_near_beacons(self):
        """Test event with NearFilter only affects targets near specific objects."""
        from mettagrid.config.mettagrid_config import (
            ActionsConfig,
            CollectiveConfig,
            GameConfig,
            GridObjectConfig,
            NoopActionConfig,
            ObsConfig,
            WallConfig,
        )
        from mettagrid.config.mutation_config import alignTo
        from mettagrid.map_builder.ascii import AsciiMapBuilder
        from mettagrid.simulator import Action, Simulation

        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=15, height=13, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                resource_names=["energy"],
                objects={
                    "wall": WallConfig(tags=["type:wall"]),
                    "target_wall": GridObjectConfig(
                        name="target_wall", map_name="target_wall", tags=["type:target_wall"]
                    ),
                    "beacon": GridObjectConfig(name="beacon", map_name="beacon", tags=["type:beacon"]),
                },
                collectives={"clips": CollectiveConfig()},
                events={
                    "align_near_beacon": EventConfig(
                        name="align_near_beacon",
                        target_tag=typeTag("target_wall"),
                        timesteps=[5],
                        filters=[
                            hasTag("type:target_wall"),
                            isNear(typeTag("beacon"), range=2),
                        ],
                        mutations=[alignTo("clips")],
                        max_targets=0,
                    ),
                },
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        ["#", "#", "#", "#", "#", "#", "#"],
                        ["#", "W", "B", ".", ".", "W", "#"],
                        ["#", ".", ".", ".", ".", ".", "#"],
                        ["#", ".", ".", "@", ".", ".", "#"],
                        ["#", ".", ".", ".", ".", ".", "#"],
                        ["#", "#", "#", "#", "#", "#", "#"],
                    ],
                    char_to_map_name={
                        "#": "wall",
                        "@": "agent.agent",
                        ".": "empty",
                        "W": "target_wall",
                        "B": "beacon",
                    },
                ),
            ),
        )

        sim = Simulation(cfg)

        # Step past the event timestep
        for _ in range(6):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Get target_wall objects and check their alignment
        objects = sim.grid_objects()
        target_walls = [obj for obj in objects.values() if obj.get("type_name") == "target_wall"]

        # Count aligned vs unaligned
        aligned = sum(1 for w in target_walls if w.get("collective_id", -1) != -1)
        unaligned = sum(1 for w in target_walls if w.get("collective_id", -1) == -1)

        # Wall at (1,1) is near beacon at (2,1) - should be aligned
        # Wall at (5,1) is far from beacon - should remain unaligned
        assert aligned >= 1, f"At least 1 wall near beacon should be aligned, got {aligned}"
        assert unaligned >= 1, f"At least 1 wall far from beacon should stay unaligned, got {unaligned}"

    def test_near_filter_with_alignment_inner_filter(self):
        """Test NearFilter with inner alignment filter."""
        from mettagrid.config.mettagrid_config import (
            ActionsConfig,
            CollectiveConfig,
            GameConfig,
            GridObjectConfig,
            NoopActionConfig,
            ObsConfig,
            WallConfig,
        )
        from mettagrid.config.mutation_config import alignTo
        from mettagrid.map_builder.ascii import AsciiMapBuilder
        from mettagrid.simulator import Action, Simulation

        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=15, height=13, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                resource_names=["energy"],
                objects={
                    "wall": WallConfig(tags=["type:wall"]),
                    "target_wall": GridObjectConfig(
                        name="target_wall", map_name="target_wall", tags=["type:target_wall"]
                    ),
                    "clips_beacon": GridObjectConfig(
                        name="clips_beacon",
                        map_name="clips_beacon",
                        tags=["type:beacon"],
                        collective="clips",
                    ),
                    "neutral_beacon": GridObjectConfig(
                        name="neutral_beacon",
                        map_name="neutral_beacon",
                        tags=["type:beacon"],
                    ),
                },
                collectives={"clips": CollectiveConfig(), "cogs": CollectiveConfig()},
                events={
                    "align_near_clips_beacon": EventConfig(
                        name="align_near_clips_beacon",
                        target_tag=typeTag("target_wall"),
                        timesteps=[5],
                        filters=[
                            hasTag("type:target_wall"),
                            # Only near CLIPS-aligned beacons
                            isNear(typeTag("beacon"), range=2, filters=[isAlignedTo("clips")]),
                        ],
                        mutations=[alignTo("cogs")],
                        max_targets=0,
                    ),
                },
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        ["#", "#", "#", "#", "#", "#", "#"],
                        ["#", "W", "C", ".", "N", "W", "#"],
                        ["#", ".", ".", ".", ".", ".", "#"],
                        ["#", ".", ".", "@", ".", ".", "#"],
                        ["#", ".", ".", ".", ".", ".", "#"],
                        ["#", "#", "#", "#", "#", "#", "#"],
                    ],
                    char_to_map_name={
                        "#": "wall",
                        "@": "agent.agent",
                        ".": "empty",
                        "W": "target_wall",
                        "C": "clips_beacon",
                        "N": "neutral_beacon",
                    },
                ),
            ),
        )

        sim = Simulation(cfg)

        for _ in range(6):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Get target_wall objects
        objects = sim.grid_objects()
        target_walls = [obj for obj in objects.values() if obj.get("type_name") == "target_wall"]

        # Count aligned
        aligned = sum(1 for w in target_walls if w.get("collective_id", -1) != -1)

        # Only wall near clips_beacon should be aligned
        # Wall near neutral_beacon should NOT be aligned (beacon not aligned to clips)
        assert aligned == 1, f"Only 1 wall (near clips beacon) should be aligned, got {aligned}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
