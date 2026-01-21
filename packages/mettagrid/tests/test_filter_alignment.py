#!/usr/bin/env python3
"""Integration tests for AlignmentFilter in simulation.

Tests AlignmentFilter with all conditions:
- ALIGNED: target has any collective
- UNALIGNED: target has no collective
- SAME_COLLECTIVE: target has same collective as actor
- DIFFERENT_COLLECTIVE: target has different collective than actor
- NOT_SAME_COLLECTIVE: target is unaligned OR different collective
"""

import pytest

from mettagrid.config.event_config import EventConfig
from mettagrid.config.filter_config import (
    AlignmentCondition,
    AlignmentFilter,
    isA,
    isAlignedTo,
    typeTag,
)
from mettagrid.config.handler_config import AOEConfig
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    CollectiveConfig,
    GameConfig,
    GridObjectConfig,
    InventoryConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.mutation_config import alignTo, updateTarget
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


class TestAlignmentFilterUnaligned:
    """Test AlignmentFilter with UNALIGNED condition (isAlignedTo(None))."""

    def test_event_only_affects_unaligned_targets(self):
        """Event with isAlignedTo(None) only affects unaligned objects."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "U", "A", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "U": "unaligned_wall", "A": "aligned_wall"},
        )

        # Use GridObjectConfig with explicit name/map_name matching the char_to_map_name
        cfg.game.objects["unaligned_wall"] = GridObjectConfig(
            name="unaligned_wall",
            map_name="unaligned_wall",
            tags=["type:target_wall"],
        )
        cfg.game.objects["aligned_wall"] = GridObjectConfig(
            name="aligned_wall",
            map_name="aligned_wall",
            tags=["type:target_wall"],
            collective="cogs",
        )
        cfg.game.collectives = {
            "cogs": CollectiveConfig(),
            "clips": CollectiveConfig(),
        }

        cfg.game.events = {
            "align_unaligned": EventConfig(
                name="align_unaligned",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall"), isAlignedTo(None)],
                mutations=[alignTo("clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        # Verify initial state
        counts_before = count_by_collective(sim, "unaligned_wall")
        assert counts_before.get(-1, 0) == 1, "Should have 1 unaligned wall initially"

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        counts_after = count_by_collective(sim, "unaligned_wall")
        assert counts_after.get(-1, 0) == 0, "Unaligned wall should now be aligned"


class TestAlignmentFilterAligned:
    """Test AlignmentFilter with ALIGNED condition."""

    def test_event_only_affects_aligned_targets(self):
        """Event with ALIGNED condition only affects objects with a collective."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "U", "A", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "U": "unaligned_wall", "A": "aligned_wall"},
        )

        cfg.game.objects["unaligned_wall"] = GridObjectConfig(
            name="unaligned_wall",
            map_name="unaligned_wall",
            tags=["type:target_wall"],
        )
        cfg.game.objects["aligned_wall"] = GridObjectConfig(
            name="aligned_wall",
            map_name="aligned_wall",
            tags=["type:target_wall"],
            collective="cogs",
        )
        cfg.game.collectives = {
            "cogs": CollectiveConfig(),
            "clips": CollectiveConfig(),
        }

        # Event that aligns only already-aligned objects to clips
        cfg.game.events = {
            "realign_aligned": EventConfig(
                name="realign_aligned",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall"), AlignmentFilter(alignment=AlignmentCondition.ALIGNED)],
                mutations=[alignTo("clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Only the aligned wall should have been re-aligned
        # Unaligned wall should still be unaligned
        counts = count_by_collective(sim, "unaligned_wall")
        assert counts.get(-1, 0) == 1, "Unaligned wall should remain unaligned"


class TestAlignmentFilterSameCollective:
    """Test AlignmentFilter with SAME_COLLECTIVE condition in AOE."""

    def test_aoe_same_collective_only_affects_allies(self):
        """AOE with SAME_COLLECTIVE filter only affects same-collective targets."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.agent.collective = "cogs"
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.collectives = {"cogs": CollectiveConfig(inventory=InventoryConfig())}

        # AOE source in same collective as agent
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="cogs",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.SAME_COLLECTIVE)],
                    mutations=[updateTarget(deltas={"energy": 10})],
                ),
            ],
        )

        sim = Simulation(cfg)
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 10, "Same collective agent should receive AOE"


class TestAlignmentFilterDifferentCollective:
    """Test AlignmentFilter with DIFFERENT_COLLECTIVE condition in AOE."""

    def test_aoe_different_collective_only_affects_enemies(self):
        """AOE with DIFFERENT_COLLECTIVE filter only affects enemy targets."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.agent.collective = "cogs"
        cfg.game.agent.inventory.initial = {"energy": 100}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.collectives = {
            "cogs": CollectiveConfig(inventory=InventoryConfig()),
            "clips": CollectiveConfig(inventory=InventoryConfig()),
        }

        # AOE source in different collective (enemy)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="clips",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.DIFFERENT_COLLECTIVE)],
                    mutations=[updateTarget(deltas={"energy": -10})],
                ),
            ],
        )

        sim = Simulation(cfg)
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 90, "Different collective agent should take damage"


class TestAlignmentFilterNotSameCollective:
    """Test AlignmentFilter with NOT_SAME_COLLECTIVE condition.

    NOT_SAME_COLLECTIVE should affect targets that are either:
    - UNALIGNED (no collective), OR
    - Have a DIFFERENT collective than the actor
    """

    def test_aoe_not_same_collective_affects_unaligned(self):
        """AOE with NOT_SAME_COLLECTIVE affects unaligned targets."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        # Agent is unaligned (no collective)
        cfg.game.agent.inventory.initial = {"energy": 100}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.collectives = {"clips": CollectiveConfig(inventory=InventoryConfig())}

        # AOE source targets NOT_SAME_COLLECTIVE (should affect unaligned agent)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="clips",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.NOT_SAME_COLLECTIVE)],
                    mutations=[updateTarget(deltas={"energy": -10})],
                ),
            ],
        )

        sim = Simulation(cfg)
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 90, (
            "Unaligned agent should be affected by NOT_SAME_COLLECTIVE"
        )

    def test_aoe_not_same_collective_affects_different_collective(self):
        """AOE with NOT_SAME_COLLECTIVE affects different collective targets."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        # Agent is aligned to cogs (different from clips)
        cfg.game.agent.collective = "cogs"
        cfg.game.agent.inventory.initial = {"energy": 100}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.collectives = {
            "clips": CollectiveConfig(inventory=InventoryConfig()),
            "cogs": CollectiveConfig(inventory=InventoryConfig()),
        }

        # AOE source targets NOT_SAME_COLLECTIVE (should affect cogs agent since source is clips)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="clips",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.NOT_SAME_COLLECTIVE)],
                    mutations=[updateTarget(deltas={"energy": -10})],
                ),
            ],
        )

        sim = Simulation(cfg)
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 90, (
            "Different collective agent should be affected by NOT_SAME_COLLECTIVE"
        )

    def test_aoe_not_same_collective_does_not_affect_same_collective(self):
        """AOE with NOT_SAME_COLLECTIVE should NOT affect same collective targets."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        # Agent is in SAME collective as AOE source
        cfg.game.agent.collective = "clips"
        cfg.game.agent.inventory.initial = {"energy": 100}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.collectives = {"clips": CollectiveConfig(inventory=InventoryConfig())}

        # AOE source targets NOT_SAME_COLLECTIVE - should NOT affect same collective agent
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="clips",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.NOT_SAME_COLLECTIVE)],
                    mutations=[updateTarget(deltas={"energy": -10})],
                ),
            ],
        )

        sim = Simulation(cfg)
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent should NOT take damage since they're in the same collective
        assert sim.agent(0).inventory.get("energy", 0) == 100, (
            "Same collective agent should NOT be affected by NOT_SAME_COLLECTIVE"
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
