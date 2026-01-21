#!/usr/bin/env python3
"""Integration tests for tag-based filters in simulation.

Tests TagFilter, ObjectTypeFilter variants:
- hasTag: target has specific tag
- isA: target has type tag (type:value)
"""

import pytest

from mettagrid.config.event_config import EventConfig
from mettagrid.config.filter_config import (
    ObjectTypeFilter,
    TagFilter,
    isA,
    typeTag,
)
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    CollectiveConfig,
    GameConfig,
    GridObjectConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    WallConfig,
)
from mettagrid.config.mutation_config import alignTo
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator import Action, Simulation


def make_config(map_data: list[list[str]], char_to_map_name: dict[str, str]) -> MettaGridConfig:
    """Create a basic test configuration."""
    return MettaGridConfig(
        game=GameConfig(
            num_agents=1,
            obs=ObsConfig(width=len(map_data[0]) * 2 + 1, height=len(map_data) * 2 + 1, num_tokens=100),
            max_steps=100,
            actions=ActionsConfig(noop=NoopActionConfig()),
            resource_names=["energy"],
            objects={"wall": WallConfig(tags=["type:wall"])},
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name=char_to_map_name,
            ),
        ),
    )


def get_objects_by_type(sim: Simulation, type_name: str) -> list[dict]:
    """Get all grid objects of a specific type."""
    objects = sim.grid_objects()
    return [obj for obj in objects.values() if obj.get("type_name") == type_name]


def count_by_collective(sim: Simulation, type_name: str) -> dict[int, int]:
    """Count objects by collective_id. -1 = unaligned."""
    objects = get_objects_by_type(sim, type_name)
    counts: dict[int, int] = {}
    for obj in objects:
        cid = obj.get("collective_id", -1)
        counts[cid] = counts.get(cid, 0) + 1
    return counts


class TestIsAFilter:
    """Test isA() filter - matches objects with type:value tag."""

    def test_event_only_affects_matching_type(self):
        """Event with isA filter only affects objects with matching type tag."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "T", "O", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "T": "target_obj", "O": "other_obj"},
        )

        cfg.game.objects["target_obj"] = GridObjectConfig(
            name="target_obj", map_name="target_obj", tags=["type:target"]
        )
        cfg.game.objects["other_obj"] = GridObjectConfig(name="other_obj", map_name="other_obj", tags=["type:other"])
        cfg.game.collectives = {"clips": CollectiveConfig()}

        cfg.game.events = {
            "align_targets_only": EventConfig(
                name="align_targets_only",
                target_tag=typeTag("target"),
                timesteps=[3],
                filters=[isA("target")],
                mutations=[alignTo("clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        targets = get_objects_by_type(sim, "target_obj")
        others = get_objects_by_type(sim, "other_obj")

        target_aligned = all(t.get("collective_id", -1) != -1 for t in targets)
        other_unaligned = all(o.get("collective_id", -1) == -1 for o in others)

        assert target_aligned, "target_obj should be aligned"
        assert other_unaligned, "other_obj should remain unaligned"

    def test_event_with_multiple_type_objects(self):
        """Event isA filter works with multiple objects of same type."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "T", "T", "T", "#"],
                ["#", "O", "@", "O", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "T": "target", "O": "other"},
        )

        cfg.game.objects["target"] = GridObjectConfig(name="target", map_name="target", tags=["type:beacon"])
        cfg.game.objects["other"] = GridObjectConfig(name="other", map_name="other", tags=["type:generator"])
        cfg.game.collectives = {"cogs": CollectiveConfig()}

        cfg.game.events = {
            "align_beacons": EventConfig(
                name="align_beacons",
                target_tag=typeTag("beacon"),
                timesteps=[3],
                filters=[isA("beacon")],
                mutations=[alignTo("cogs")],
                max_targets=0,  # All beacons
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        counts = count_by_collective(sim, "target")
        aligned = sum(c for cid, c in counts.items() if cid != -1)
        assert aligned == 3, "All 3 beacons should be aligned"


class TestHasTagFilter:
    """Test hasTag() filter - matches objects with specific tag."""

    def test_event_only_affects_tagged_objects(self):
        """Event with hasTag filter only affects objects with specific tag."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "S", "R", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "special_wall", "R": "regular_wall"},
        )

        cfg.game.objects["special_wall"] = GridObjectConfig(
            name="special_wall",
            map_name="special_wall",
            tags=["type:target_wall", "special:yes"],
        )
        cfg.game.objects["regular_wall"] = GridObjectConfig(
            name="regular_wall",
            map_name="regular_wall",
            tags=["type:target_wall"],
        )
        cfg.game.collectives = {"clips": CollectiveConfig()}

        cfg.game.events = {
            "affect_special_only": EventConfig(
                name="affect_special_only",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall"), ObjectTypeFilter(tag="special:yes")],
                mutations=[alignTo("clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        special_walls = get_objects_by_type(sim, "special_wall")
        regular_walls = get_objects_by_type(sim, "regular_wall")

        special_aligned = all(w.get("collective_id", -1) != -1 for w in special_walls)
        regular_unaligned = all(w.get("collective_id", -1) == -1 for w in regular_walls)

        assert special_aligned, "special_wall should be aligned"
        assert regular_unaligned, "regular_wall should remain unaligned"


class TestTagFilterDirectUsage:
    """Test TagFilter class directly."""

    def test_tag_filter_with_name_value(self):
        """Test TagFilter configuration with name and value."""
        f = TagFilter(name="status", value="active")
        assert f.filter_type == "tag"
        assert f.name == "status"
        assert f.value == "active"

    def test_tag_filter_serialization(self):
        """Test TagFilter serialization/deserialization."""
        f = TagFilter(name="category", value="important")
        data = f.model_dump()
        assert data["filter_type"] == "tag"
        assert data["name"] == "category"
        assert data["value"] == "important"

        restored = TagFilter.model_validate(data)
        assert restored.name == "category"
        assert restored.value == "important"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
