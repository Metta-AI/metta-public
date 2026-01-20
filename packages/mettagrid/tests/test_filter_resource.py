#!/usr/bin/env python3
"""Integration tests for ResourceFilter in simulation.

Tests ResourceFilter variants:
- actorHas: actor has required resources
- targetHas: target has required resources
- ActorCollectiveHas: actor's collective has resources
- TargetCollectiveHas: target's collective has resources
"""

import pytest

from mettagrid.config.event_config import EventConfig
from mettagrid.config.filter_config import (
    ActorCollectiveHas,
    TargetCollectiveHas,
    actorHas,
    isA,
    targetHas,
    typeTag,
)
from mettagrid.config.handler_config import AOEConfig
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    AgentConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.mutation_config import updateTarget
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
        resource_names = ["energy", "gold", "power"]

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


def get_objects_by_type(sim: Simulation, type_name: str) -> list[dict]:
    """Get all grid objects of a specific type."""
    objects = sim.grid_objects()
    return [obj for obj in objects.values() if obj.get("type_name") == type_name]


class TestactorHasFilter:
    """Test actorHas filter - checks if actor has required resources."""

    def test_aoe_only_activates_when_actor_has_resources(self):
        """AOE with actorHas filter only activates when source has resources."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "0", ".", "#"],
                ["#", ".", "1", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "0": "agent.team_0", "1": "agent.team_1", ".": "empty"},
            num_agents=2,
        )

        # Agent 0 starts with no power, has AOE that requires power
        cfg.game.agents = [
            AgentConfig(
                team_id=0,
                inventory=InventoryConfig(
                    initial={"energy": 0, "power": 0},
                    limits={
                        "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
                        "power": ResourceLimitsConfig(min=10, resources=["power"]),
                    },
                ),
                aoes=[
                    AOEConfig(
                        target_tag=typeTag("agent"),
                        range=2,
                        mobile=True,
                        filters=[actorHas({"power": 1})],
                        mutations=[updateTarget(deltas={"energy": 10})],
                    ),
                ],
            ),
            AgentConfig(
                team_id=1,
                inventory=InventoryConfig(
                    initial={"energy": 0, "power": 0},
                    limits={
                        "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
                        "power": ResourceLimitsConfig(min=10, resources=["power"]),
                    },
                ),
            ),
        ]
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        sim = Simulation(cfg)

        # Step 1: Agent 0 has no power, AOE should not activate
        sim.agent(0).set_action(Action(name="noop"))
        sim.agent(1).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(1).inventory.get("energy", 0) == 0, "Without power, AOE should not activate"

        # Give agent 0 power
        sim.agent(0).set_inventory({"power": 1})

        # Step 2: Now AOE should activate
        sim.agent(0).set_action(Action(name="noop"))
        sim.agent(1).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(1).inventory.get("energy", 0) == 10, "With power, AOE should activate"


class TesttargetHasFilter:
    """Test targetHas filter - checks if target has required resources."""

    def test_target_has_filter_configuration(self):
        """Test targetHas filter can be configured correctly."""
        f = targetHas({"gold": 50})
        assert f.filter_type == "resource"
        assert f.resources == {"gold": 50}

    def test_event_with_target_has_filter_on_agents(self):
        """Event with targetHas filter works on agents with resources."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "0", ".", "#"],
                ["#", ".", "1", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "0": "agent.team_0", "1": "agent.team_1", ".": "empty"},
            num_agents=2,
        )

        # Agent 0 has lots of gold, Agent 1 has none
        cfg.game.agents = [
            AgentConfig(
                team_id=0,
                tags=["type:target_agent"],
                inventory=InventoryConfig(
                    initial={"gold": 100, "energy": 0},
                    limits={
                        "gold": ResourceLimitsConfig(min=1000, resources=["gold"]),
                        "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
                    },
                ),
            ),
            AgentConfig(
                team_id=1,
                tags=["type:target_agent"],
                inventory=InventoryConfig(
                    initial={"gold": 0, "energy": 0},
                    limits={
                        "gold": ResourceLimitsConfig(min=1000, resources=["gold"]),
                        "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
                    },
                ),
            ),
        ]
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0

        # Event that gives energy to agents with gold >= 50
        cfg.game.events = {
            "boost_rich_agents": EventConfig(
                name="boost_rich_agents",
                target_tag=typeTag("agent"),
                timesteps=[3],
                filters=[isA("agent"), targetHas({"gold": 50})],
                mutations=[updateTarget(deltas={"energy": 100})],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.agent(1).set_action(Action(name="noop"))
            sim.step()

        # Agent 0 (has gold) should have received energy
        assert sim.agent(0).inventory.get("energy", 0) == 100, "Agent with gold should get energy"
        # Agent 1 (no gold) should not have received energy
        assert sim.agent(1).inventory.get("energy", 0) == 0, "Agent without gold should not get energy"


class TestActorCollectiveHasFilter:
    """Test ActorCollectiveHas filter - checks if actor's collective has resources."""

    def test_actor_collective_has_filter_configuration(self):
        """Test ActorCollectiveHas filter can be configured correctly."""
        f = ActorCollectiveHas({"power": 10})
        assert f.filter_type == "resource"
        assert f.resources == {"power": 10}
        # Note: Full simulation test requires complex collective inventory setup


class TestTargetCollectiveHasFilter:
    """Test TargetCollectiveHas filter - checks if target's collective has resources."""

    def test_target_collective_has_filter_configuration(self):
        """Test TargetCollectiveHas filter can be configured correctly."""
        f = TargetCollectiveHas({"gold": 500})
        assert f.filter_type == "resource"
        assert f.resources == {"gold": 500}
        # Note: Full simulation test requires complex collective inventory setup


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
