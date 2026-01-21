"""Tests for TagFilter on handlers.

These tests verify that:
1. TagFilter correctly gates handler execution based on entity tags
2. hasTag() and isA() helper functions work correctly
"""

from mettagrid.config.filter_config import TagFilter, hasTag, isA
from mettagrid.config.handler_config import Handler, HandlerTarget
from mettagrid.config.mettagrid_config import (
    GridObjectConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
)
from mettagrid.config.mutation_config import EntityTarget, ResourceDeltaMutation
from mettagrid.simulator import Simulation


class TestTagFilter:
    """Test tag filter on AOE handlers."""

    def test_tag_filter_only_affects_matching_objects(self):
        """AOE handler with tag filter should only affect entities with matching tag."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent
                ["#", ".", "S", ".", "#"],  # AOE source
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["energy"]
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Add tags to agent
        cfg.game.agent.tags = ["mobile", "type:unit"]

        # AOE source with tag filter - only affects objects with "type:unit" tag
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoe_handlers={
                "unit_boost": Handler(
                    radius=2,
                    filters=[TagFilter(target=HandlerTarget.TARGET, tag="type:unit")],
                    mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
                ),
            },
        )

        sim = Simulation(cfg)

        # Step - agent has type:unit tag, should get energy
        sim.agent(0).set_action("noop")
        sim.step()

        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 10, f"Agent with matching tag should get energy, got {energy}"

    def test_tag_filter_blocks_non_matching_objects(self):
        """AOE handler with tag filter should NOT affect entities without matching tag."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent
                ["#", ".", "S", ".", "#"],  # AOE source
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["energy"]
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Agent has different tags - no type:structure tag
        cfg.game.agent.tags = ["mobile", "type:unit"]

        # AOE source with tag filter - only affects objects with "type:structure" tag
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoe_handlers={
                "structure_boost": Handler(
                    radius=2,
                    filters=[TagFilter(target=HandlerTarget.TARGET, tag="type:structure")],
                    mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
                ),
            },
        )

        sim = Simulation(cfg)

        # Step - agent does NOT have type:structure tag, should NOT get energy
        sim.agent(0).set_action("noop")
        sim.step()

        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 0, f"Agent without matching tag should NOT get energy, got {energy}"


class TestTagFilterHelpers:
    """Test hasTag() and isA() helper functions."""

    def test_has_tag_helper(self):
        """hasTag() should create a TagFilter with the given tag."""
        f = hasTag("type:junction")
        assert isinstance(f, TagFilter)
        assert f.tag == "type:junction"

    def test_is_a_helper(self):
        """isA() should create a TagFilter with type:value format."""
        f = isA("assembler")
        assert isinstance(f, TagFilter)
        assert f.tag == "type:assembler"

    def test_is_a_helper_with_junction(self):
        """isA() should work with junction type."""
        f = isA("junction")
        assert f.tag == "type:junction"
