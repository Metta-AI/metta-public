"""Test AOE (Area of Effect) system integration in MettaGrid.

These tests verify that:
1. AOE sources are registered when objects are created
2. AOE effects are applied to agents within range each tick
3. AOE filters (alignment, vibe, etc.) work correctly
4. effect_self flag controls whether source is affected
5. Mobile AOEs on agents work correctly
"""

import pytest

from mettagrid.config.handler_config import (
    AlignmentCondition,
    AlignmentFilter,
    AOEConfig,
    actorHas,
    typeTag,
    updateTarget,
)
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    CollectiveConfig,
    GridObjectConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
)
from mettagrid.simulator import Action, Simulation


class TestAOEBasicFunctionality:
    """Test basic AOE effect application."""

    def test_aoe_effects_applied_to_agents_in_range(self):
        """Test that AOE effects are applied to agents within range.

        This test would have caught the bug where AOE system was implemented
        but not integrated into MettaGrid's step function.
        """
        # Create a simple environment with an AOE-emitting object and an agent nearby
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent at center
                ["#", ".", "S", ".", "#"],  # AOE source 1 cell away
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["energy", "influence"]
        cfg.game.agent.inventory.initial = {"energy": 0, "influence": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
            "influence": ResourceLimitsConfig(min=1000, resources=["influence"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}  # No passive regen
        cfg.game.inventory_regen_interval = 0  # Disable passive regen
        cfg.game.actions.noop.enabled = True

        # Create an AOE source that gives +10 energy and +5 influence per tick
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,  # Agent is 1 cell away, so within range
                    mutations=[
                        updateTarget(deltas={"energy": 10, "influence": 5}),
                    ],
                ),
            ],
        )

        sim = Simulation(cfg)

        # Verify initial state
        energy_before = sim.agent(0).inventory.get("energy", 0)
        influence_before = sim.agent(0).inventory.get("influence", 0)
        assert energy_before == 0, f"Initial energy should be 0, got {energy_before}"
        assert influence_before == 0, f"Initial influence should be 0, got {influence_before}"

        # Take one step with noop action
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Verify AOE effects were applied
        energy_after = sim.agent(0).inventory.get("energy", 0)
        influence_after = sim.agent(0).inventory.get("influence", 0)

        assert energy_after == 10, f"After 1 step, energy should be 10 (from AOE), got {energy_after}"
        assert influence_after == 5, f"After 1 step, influence should be 5 (from AOE), got {influence_after}"

        # Take another step to verify continuous application
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        energy_after_2 = sim.agent(0).inventory.get("energy", 0)
        influence_after_2 = sim.agent(0).inventory.get("influence", 0)

        assert energy_after_2 == 20, f"After 2 steps, energy should be 20, got {energy_after_2}"
        assert influence_after_2 == 10, f"After 2 steps, influence should be 10, got {influence_after_2}"

    def test_aoe_effects_not_applied_outside_range(self):
        """Test that AOE effects are NOT applied to agents outside range."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#", "#", "#"],
                ["#", "@", ".", ".", ".", ".", "#"],  # Agent at (1,1)
                ["#", ".", ".", ".", ".", ".", "#"],
                ["#", ".", ".", ".", ".", ".", "#"],
                ["#", ".", ".", ".", ".", "S", "#"],  # AOE source at (5,4) - far away
                ["#", "#", "#", "#", "#", "#", "#"],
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

        # AOE source with range 2 - agent is ~4 cells away (outside range)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    mutations=[
                        updateTarget(deltas={"energy": 10}),
                    ],
                ),
            ],
        )

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Verify NO AOE effects were applied (agent outside range)
        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 0, f"Agent outside AOE range should have 0 energy, got {energy}"


class TestAOEWithAlignmentFilters:
    """Test AOE effects with alignment-based filtering."""

    def test_aoe_same_collective_filter(self):
        """Test that AOE with same_collective filter only affects aligned agents."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent (cogs collective)
                ["#", ".", "S", ".", "#"],  # AOE source (cogs collective)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["energy"]
        cfg.game.agent.collective = "cogs"  # Agent belongs to cogs collective
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # AOE source that only affects same_collective agents
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="cogs",  # Same collective as agent
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.SAME_COLLECTIVE)],
                    mutations=[
                        updateTarget(deltas={"energy": 10}),
                    ],
                ),
            ],
        )

        # Add the collective config
        cfg.game.collectives = {
            "cogs": CollectiveConfig(
                inventory=InventoryConfig(limits={"energy": ResourceLimitsConfig(min=1000, resources=["energy"])})
            ),
        }

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent should receive AOE effect (same collective)
        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 10, f"Agent in same collective should receive AOE effect, got energy={energy}"

    def test_aoe_different_collective_filter(self):
        """Test that AOE with different_collective filter only affects enemy agents."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent (cogs collective)
                ["#", ".", "S", ".", "#"],  # AOE source (clips collective - enemy)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["hp"]
        cfg.game.agent.collective = "cogs"
        cfg.game.agent.inventory.initial = {"hp": 100}
        cfg.game.agent.inventory.limits = {
            "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Enemy AOE source that damages different_collective agents
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="clips",  # Different collective from agent
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.DIFFERENT_COLLECTIVE)],
                    mutations=[
                        updateTarget(deltas={"hp": -10}),  # Damage
                    ],
                ),
            ],
        )

        # Add collective configs
        cfg.game.collectives = {
            "cogs": CollectiveConfig(
                inventory=InventoryConfig(limits={"hp": ResourceLimitsConfig(min=1000, resources=["hp"])})
            ),
            "clips": CollectiveConfig(
                inventory=InventoryConfig(limits={"hp": ResourceLimitsConfig(min=1000, resources=["hp"])})
            ),
        }

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent should receive damage (different collective)
        hp = sim.agent(0).inventory.get("hp", 0)
        assert hp == 90, f"Agent in different collective should take damage, got hp={hp}"


class TestAOEMultipleSources:
    """Test AOE effects from multiple sources."""

    def test_multiple_aoe_sources_stack(self):
        """Test that effects from multiple AOE sources stack."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "S", ".", "S", "#"],  # Two AOE sources
                ["#", ".", "@", ".", "#"],  # Agent in range of both
                ["#", ".", ".", ".", "#"],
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

        # Each AOE source gives +5 energy
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    mutations=[
                        updateTarget(deltas={"energy": 5}),
                    ],
                ),
            ],
        )

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent should receive effects from both sources (+5 + +5 = +10)
        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 10, f"Agent in range of 2 AOE sources should get 10 energy, got {energy}"


class TestAOEEffectSelf:
    """Test effect_self flag behavior."""

    def test_effect_self_false_excludes_source(self):
        """Test that effect_self=False (default) excludes source from its own AOE."""
        # Create environment where an AOE object is alone - with effect_self=False it shouldn't affect itself
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent at center
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.resource_names = ["energy"]
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Give the agent a mobile AOE that gives +10 energy (effect_self=False by default)
        cfg.game.agent.aoes = [
            AOEConfig(
                target_tag=typeTag("agent"),
                range=2,
                mobile=True,
                effect_self=False,  # Explicit, but this is the default
                mutations=[
                    updateTarget(deltas={"energy": 10}),
                ],
            ),
        ]

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent should NOT receive its own AOE effect
        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 0, f"Agent with effect_self=False should NOT receive its own AOE, got energy={energy}"

    def test_effect_self_true_includes_source(self):
        """Test that effect_self=True allows source to be affected by its own AOE."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent at center
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty"},
        )

        cfg.game.resource_names = ["energy"]
        cfg.game.agent.inventory.initial = {"energy": 0}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Give the agent a mobile AOE that gives +10 energy WITH effect_self=True
        cfg.game.agent.aoes = [
            AOEConfig(
                target_tag=typeTag("agent"),
                range=2,
                mobile=True,
                effect_self=True,  # Agent CAN affect itself
                mutations=[
                    updateTarget(deltas={"energy": 10}),
                ],
            ),
        ]

        sim = Simulation(cfg)

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Agent SHOULD receive its own AOE effect
        energy = sim.agent(0).inventory.get("energy", 0)
        assert energy == 10, f"Agent with effect_self=True SHOULD receive its own AOE, got energy={energy}"


class TestMobileAgentAOE:
    """Test mobile AOE effects emitted by agents."""

    def test_agent_aoe_affects_nearby_agents(self):
        """Test that an agent's mobile AOE affects other nearby agents."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=2, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "0", ".", "#"],  # Agent 0 at center (has AOE)
                ["#", ".", "1", ".", "#"],  # Agent 1 nearby (should receive AOE)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "0": "agent.team_0", "1": "agent.team_1", ".": "empty"},
        )

        cfg.game.resource_names = ["hp"]
        cfg.game.agent.inventory.initial = {"hp": 0}
        cfg.game.agent.inventory.limits = {
            "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Configure agents list with different teams
        cfg.game.agents = [
            AgentConfig(
                team_id=0,
                inventory=InventoryConfig(
                    initial={"hp": 0},
                    limits={"hp": ResourceLimitsConfig(min=1000, resources=["hp"])},
                ),
                # Agent 0 has a mobile AOE that gives +10 hp
                aoes=[
                    AOEConfig(
                        target_tag=typeTag("agent"),
                        range=2,
                        mobile=True,
                        mutations=[
                            updateTarget(deltas={"hp": 10}),
                        ],
                    ),
                ],
            ),
            AgentConfig(
                team_id=1,
                inventory=InventoryConfig(
                    initial={"hp": 0},
                    limits={"hp": ResourceLimitsConfig(min=1000, resources=["hp"])},
                ),
                # Agent 1 has no AOE
            ),
        ]

        sim = Simulation(cfg)

        # Verify initial state
        hp_0_before = sim.agent(0).inventory.get("hp", 0)
        hp_1_before = sim.agent(1).inventory.get("hp", 0)
        assert hp_0_before == 0
        assert hp_1_before == 0

        # Take one step
        sim.agent(0).set_action(Action(name="noop"))
        sim.agent(1).set_action(Action(name="noop"))
        sim.step()

        # Agent 0 should NOT be affected by its own AOE (effect_self=False by default)
        hp_0_after = sim.agent(0).inventory.get("hp", 0)
        # Agent 1 SHOULD receive the AOE effect from agent 0
        hp_1_after = sim.agent(1).inventory.get("hp", 0)

        assert hp_0_after == 0, f"Agent 0 should NOT receive its own AOE (effect_self=False), got hp={hp_0_after}"
        assert hp_1_after == 10, f"Agent 1 should receive AOE from agent 0, got hp={hp_1_after}"

    def test_agent_aoe_with_resource_filter(self):
        """Test agent AOE with actorHas resource filter - only activates when agent has item."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=2, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "0", ".", "#"],  # Agent 0 at center
                ["#", ".", "1", ".", "#"],  # Agent 1 nearby
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "0": "agent.team_0", "1": "agent.team_1", ".": "empty"},
        )

        cfg.game.resource_names = ["hp", "scout"]
        cfg.game.agent.inventory.initial = {"hp": 0, "scout": 0}
        cfg.game.agent.inventory.limits = {
            "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
            "scout": ResourceLimitsConfig(min=10, resources=["scout"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # Configure agents list
        cfg.game.agents = [
            AgentConfig(
                team_id=0,
                inventory=InventoryConfig(
                    initial={"hp": 0, "scout": 0},  # NO scout initially
                    limits={
                        "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
                        "scout": ResourceLimitsConfig(min=10, resources=["scout"]),
                    },
                ),
                # Agent 0 has AOE that only works when holding scout gear
                aoes=[
                    AOEConfig(
                        target_tag=typeTag("agent"),
                        range=2,
                        mobile=True,
                        filters=[
                            actorHas({"scout": 1}),  # Actor must have scout
                        ],
                        mutations=[
                            updateTarget(deltas={"hp": 10}),
                        ],
                    ),
                ],
            ),
            AgentConfig(
                team_id=1,
                inventory=InventoryConfig(
                    initial={"hp": 0, "scout": 0},
                    limits={
                        "hp": ResourceLimitsConfig(min=1000, resources=["hp"]),
                        "scout": ResourceLimitsConfig(min=10, resources=["scout"]),
                    },
                ),
            ),
        ]

        sim = Simulation(cfg)

        # Step 1: Agent 0 has NO scout, so AOE should NOT activate
        sim.agent(0).set_action(Action(name="noop"))
        sim.agent(1).set_action(Action(name="noop"))
        sim.step()

        hp_1_step1 = sim.agent(1).inventory.get("hp", 0)
        assert hp_1_step1 == 0, f"Without scout, AOE should not activate. Agent 1 hp={hp_1_step1}"

        # Give agent 0 a scout item
        sim.agent(0).set_inventory({"scout": 1})

        # Step 2: Now agent 0 has scout, AOE should activate
        sim.agent(0).set_action(Action(name="noop"))
        sim.agent(1).set_action(Action(name="noop"))
        sim.step()

        hp_1_step2 = sim.agent(1).inventory.get("hp", 0)
        assert hp_1_step2 == 10, f"With scout, AOE should activate. Agent 1 hp={hp_1_step2}"


class TestAOEPresenceDeltas:
    """Test AOE presence delta behavior (enter/exit resource changes)."""

    def test_presence_delta_applied_on_enter(self):
        """Test that presence_deltas are applied when agent enters AOE range."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent inside AOE
                ["#", ".", "S", ".", "#"],  # AOE source
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # AOE with presence_deltas only (no tick mutations)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    presence_deltas={"max_cargo": 5},  # +5 on enter
                ),
            ],
        )

        sim = Simulation(cfg)

        # First tick: agent enters AOE, should get presence delta
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        max_cargo = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo == 15, f"After entering AOE, max_cargo should be 15, got {max_cargo}"

        # Second tick: agent still inside, should NOT get delta again
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        max_cargo_tick2 = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_tick2 == 15, f"On subsequent ticks, max_cargo should stay 15, got {max_cargo_tick2}"

    @pytest.mark.xfail(reason="Fixed AOE exit tracking not yet implemented")
    def test_presence_delta_removed_on_exit(self):
        """Test that presence_deltas are reversed when agent exits AOE."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent starts inside AOE
                ["#", ".", "S", ".", "#"],  # AOE source (range 1)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True
        cfg.game.actions.move.enabled = True

        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=1,  # Small range
                    presence_deltas={"max_cargo": 5},
                ),
            ],
        )

        sim = Simulation(cfg)

        # Enter AOE
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()
        assert sim.agent(0).inventory.get("max_cargo", 0) == 15

        # Move away from AOE source
        sim.agent(0).set_action(Action(name="move_north"))
        sim.step()

        # Agent exited, presence delta should be reversed
        max_cargo = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo == 10, f"After exiting AOE, max_cargo should be 10, got {max_cargo}"

    def test_presence_deltas_stack_from_multiple_sources(self):
        """Test that presence_deltas from multiple AOEs stack."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "S", ".", "S", "#"],  # Two AOE sources
                ["#", ".", "@", ".", "#"],  # Agent in range of both
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    presence_deltas={"max_cargo": 3},
                ),
            ],
        )

        sim = Simulation(cfg)

        # First tick: agent enters both AOEs
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        # Should get +3 from each source = +6 total
        max_cargo = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo == 16, f"In 2 overlapping AOEs, max_cargo should be 16 (10+3+3), got {max_cargo}"

    def test_presence_delta_with_tick_mutations(self):
        """Test that presence_deltas and tick mutations work together."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", "S", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo", "energy"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10, "energy": 0}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"]),
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    presence_deltas={"max_cargo": 5},  # +5 on enter
                    mutations=[updateTarget(deltas={"energy": 10})],  # +10 per tick
                ),
            ],
        )

        sim = Simulation(cfg)

        # First tick: enter + tick mutation
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("max_cargo", 0) == 15  # Presence: +5
        assert sim.agent(0).inventory.get("energy", 0) == 10  # Tick: +10

        # Second tick: no enter (already inside), but tick mutation
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        assert sim.agent(0).inventory.get("max_cargo", 0) == 15  # Presence: unchanged
        assert sim.agent(0).inventory.get("energy", 0) == 20  # Tick: +10 more
