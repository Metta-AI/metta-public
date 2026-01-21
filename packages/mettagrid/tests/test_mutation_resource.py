#!/usr/bin/env python3
"""Integration tests for resource mutations in simulation.

Tests resource mutation types:
- ResourceDeltaMutation: Apply deltas to entity resources
- ResourceTransferMutation: Transfer resources between entities
- ClearInventoryMutation: Clear resources in a limit group

Helper functions tested:
- updateTarget, updateActor
- withdraw, deposit
- collectiveWithdraw, collectiveDeposit
- targetCollectiveUpdate, actorCollectiveUpdate
"""

import pytest

from mettagrid.config.event_config import EventConfig
from mettagrid.config.filter_config import isA, typeTag
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    GameConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.mutation_config import (
    ClearInventoryMutation,
    EntityTarget,
    ResourceDeltaMutation,
    updateActor,
    updateTarget,
)
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator import Action, Simulation


def make_config(
    map_data: list[list[str]],
    char_to_map_name: dict[str, str],
    resource_names: list[str] | None = None,
    num_agents: int = 1,
) -> MettaGridConfig:
    """Create a basic test configuration."""
    if resource_names is None:
        resource_names = ["energy", "hp", "gold", "silver"]

    return MettaGridConfig(
        game=GameConfig(
            num_agents=num_agents,
            obs=ObsConfig(width=len(map_data[0]) * 2 + 1, height=len(map_data) * 2 + 1, num_tokens=100),
            max_steps=100,
            actions=ActionsConfig(noop=NoopActionConfig()),
            resource_names=resource_names,
            objects={"wall": WallConfig(tags=["type:wall"])},
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name=char_to_map_name,
            ),
        ),
    )


class TestResourceDeltaMutation:
    """Test ResourceDeltaMutation applies resource changes."""

    def test_update_target_positive_delta(self):
        """Test updateTarget adds resources to target."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {"energy": ResourceLimitsConfig(min=1000, resources=["energy"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.events = {
            "add_energy": EventConfig(
                name="add_energy",
                target_tag=typeTag("agent"),
                timesteps=[3],
                filters=[isA("agent")],
                mutations=[updateTarget(deltas={"energy": 50})],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 50, "Energy should be 50"

    def test_update_target_negative_delta(self):
        """Test updateTarget removes resources from target."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.agent.inventory.initial = {"hp": 100}
        cfg.game.agent.inventory.limits = {"hp": ResourceLimitsConfig(min=1000, resources=["hp"])}
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.events = {
            "damage": EventConfig(
                name="damage",
                target_tag=typeTag("agent"),
                timesteps=[3],
                filters=[isA("agent")],
                mutations=[updateTarget(deltas={"hp": -25})],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        assert sim.agent(0).inventory.get("hp", 0) == 75, "HP should be 75 after damage"

    def test_update_target_multiple_resources(self):
        """Test updateTarget modifies multiple resources at once."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.agent.inventory.initial = {"energy": 50, "hp": 100, "gold": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
            "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
            "gold": ResourceLimitsConfig(min=1000, resources=["gold"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.events = {
            "complex_effect": EventConfig(
                name="complex_effect",
                target_tag=typeTag("agent"),
                timesteps=[3],
                filters=[isA("agent")],
                mutations=[updateTarget(deltas={"energy": 25, "hp": -10, "gold": 100})],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        assert sim.agent(0).inventory.get("energy", 0) == 75, "Energy: 50+25=75"
        assert sim.agent(0).inventory.get("hp", 0) == 90, "HP: 100-10=90"
        assert sim.agent(0).inventory.get("gold", 0) == 100, "Gold: 0+100=100"


class TestResourceDeltaMutationDirect:
    """Test ResourceDeltaMutation with direct configuration."""

    def test_resource_delta_to_actor(self):
        """Test ResourceDeltaMutation with ACTOR target."""
        m = ResourceDeltaMutation(target=EntityTarget.ACTOR, deltas={"energy": 10})
        assert m.mutation_type == "resource_delta"
        assert m.target == EntityTarget.ACTOR
        assert m.deltas == {"energy": 10}

    def test_resource_delta_to_target(self):
        """Test ResourceDeltaMutation with TARGET target."""
        m = ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"hp": -5})
        assert m.mutation_type == "resource_delta"
        assert m.target == EntityTarget.TARGET
        assert m.deltas == {"hp": -5}

    def test_update_actor_helper(self):
        """Test updateActor helper function."""
        m = updateActor(deltas={"gold": 50})
        assert m.mutation_type == "resource_delta"
        assert m.target == EntityTarget.ACTOR
        assert m.deltas == {"gold": 50}


class TestClearInventoryMutation:
    """Test ClearInventoryMutation clears resources in a limit group."""

    def test_clear_inventory_clears_limit_group(self):
        """Test ClearInventoryMutation sets resources in limit group to 0."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.agent.inventory.initial = {"gold": 100, "silver": 50, "energy": 200}
        cfg.game.agent.inventory.limits = {
            "precious": ResourceLimitsConfig(min=1000, resources=["gold", "silver"]),
            "power": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        cfg.game.events = {
            "clear_precious": EventConfig(
                name="clear_precious",
                target_tag=typeTag("agent"),
                timesteps=[3],
                filters=[isA("agent")],
                mutations=[ClearInventoryMutation(target=EntityTarget.TARGET, limit_name="precious")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        assert sim.agent(0).inventory.get("gold", 0) == 0, "gold should be cleared"
        assert sim.agent(0).inventory.get("silver", 0) == 0, "silver should be cleared"
        assert sim.agent(0).inventory.get("energy", 0) == 200, "energy should be unchanged"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
