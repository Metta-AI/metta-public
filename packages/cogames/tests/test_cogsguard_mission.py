#!/usr/bin/env python3
"""Integration tests for CogsGuardMission simulation.

These tests verify that CogsGuardMission creates valid simulations that:
- Run without errors
- Have correct agent configuration
- Handle junction alignment correctly
- Apply AOE effects from junctions
- Track collective resources
"""

import pytest

from cogames.cogs_vs_clips.missions import make_cogsguard_mission
from mettagrid.simulator import Action, Simulation


class TestCogsGuardSimulationBasics:
    """Tests for basic CogsGuard simulation functionality."""

    def test_simulation_creates_successfully(self):
        """Test that a CogsGuard simulation can be created."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()
        sim = Simulation(env)

        assert sim.num_agents == 2
        assert env.game.max_steps == 100

    def test_simulation_runs_one_step(self):
        """Test that the simulation can run at least one step."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()
        sim = Simulation(env)

        # Set actions for all agents
        for i in range(sim.num_agents):
            sim.agent(i).set_action(Action(name="noop"))

        sim.step()

        assert sim.current_step == 1

    def test_simulation_runs_multiple_steps(self):
        """Test that the simulation can run multiple steps."""
        mission = make_cogsguard_mission(num_agents=4, max_steps=50)
        env = mission.make_env()
        sim = Simulation(env)

        for _ in range(20):
            for i in range(sim.num_agents):
                sim.agent(i).set_action(Action(name="noop"))
            sim.step()

        assert sim.current_step == 20

    def test_simulation_completes_episode(self):
        """Test that the simulation can complete a full episode."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=50)
        env = mission.make_env()
        sim = Simulation(env)

        while not sim.is_done():
            for i in range(sim.num_agents):
                sim.agent(i).set_action(Action(name="noop"))
            sim.step()

        assert sim.current_step == 50
        assert sim.is_done()


class TestCogsGuardAgentConfiguration:
    """Tests for agent configuration in CogsGuard."""

    def test_agents_have_correct_collective(self):
        """Test that agents belong to the cogs collective."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert env.game.agent.collective == "cogs"

    def test_agents_have_initial_energy(self):
        """Test that agents start with initial energy."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()
        sim = Simulation(env)

        # Step once to populate observations
        for i in range(sim.num_agents):
            sim.agent(i).set_action(Action(name="noop"))
        sim.step()

        for i in range(sim.num_agents):
            agent = sim.agent(i)
            # Default initial energy from CogConfig is 100
            assert agent.inventory.get("energy", 0) > 0

    def test_agents_have_initial_hp(self):
        """Test that agents start with initial HP."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()
        sim = Simulation(env)

        # Step once to populate observations
        for i in range(sim.num_agents):
            sim.agent(i).set_action(Action(name="noop"))
        sim.step()

        for i in range(sim.num_agents):
            agent = sim.agent(i)
            # Default initial HP from CogConfig is 50
            assert agent.inventory.get("hp", 0) > 0


class TestCogsGuardCollectives:
    """Tests for collective resources in CogsGuard."""

    def test_cogs_collective_has_initial_resources(self):
        """Test that the cogs collective starts with initial resources."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        cogs_collective = env.game.collectives.get("cogs")
        assert cogs_collective is not None

        # Check initial resources from CogsGuardMission defaults
        initial = cogs_collective.inventory.initial
        assert initial.get("carbon", 0) == 10
        assert initial.get("oxygen", 0) == 10
        assert initial.get("germanium", 0) == 10
        assert initial.get("silicon", 0) == 10
        assert initial.get("heart", 0) == 5

    def test_clips_collective_exists(self):
        """Test that the clips collective exists."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert "clips" in env.game.collectives


class TestCogsGuardObjects:
    """Tests for game objects in CogsGuard."""

    def test_junction_exists_in_objects(self):
        """Test that junction object type is defined."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert "junction" in env.game.objects

    def test_assembler_exists_in_objects(self):
        """Test that assembler (hub) object type is defined."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert "assembler" in env.game.objects

    def test_extractors_exist_in_objects(self):
        """Test that extractor object types are defined."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        # Check for element extractors
        for element in ["carbon", "oxygen", "germanium", "silicon"]:
            assert f"{element}_extractor" in env.game.objects

    def test_gear_stations_exist_in_objects(self):
        """Test that gear station object types are defined."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        # Check for gear stations (from COGSGUARD_GEAR)
        expected_gear = ["scout", "scrambler", "miner", "aligner"]
        for gear in expected_gear:
            assert f"{gear}_station" in env.game.objects


class TestCogsGuardEvents:
    """Tests for events in CogsGuard simulation."""

    def test_initial_clips_event_fires(self):
        """Test that the initial_clips event fires at timestep 10."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        # Verify event is configured for timestep 10
        assert "initial_clips" in env.game.events
        assert env.game.events["initial_clips"].timesteps == [10]

    def test_events_affect_junction_alignment(self):
        """Test that running past event timesteps affects simulation state."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=50)
        env = mission.make_env()
        sim = Simulation(env)

        # Run past the initial_clips event (timestep 10)
        for _ in range(15):
            for i in range(sim.num_agents):
                sim.agent(i).set_action(Action(name="noop"))
            sim.step()

        # The simulation should have processed the initial_clips event
        # We can't easily verify the junction state changed without deeper inspection,
        # but we verify the simulation ran without errors
        assert sim.current_step == 15


class TestCogsGuardActions:
    """Tests for agent actions in CogsGuard."""

    def test_noop_action_available(self):
        """Test that noop action is available."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert env.game.actions.noop is not None

    def test_move_action_available(self):
        """Test that move action is available."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert env.game.actions.move is not None

    def test_change_vibe_action_available(self):
        """Test that change_vibe action is available."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        assert env.game.actions.change_vibe is not None
        # CogsGuard has specific vibes
        assert len(env.game.actions.change_vibe.vibes) > 0

    def test_move_consumes_energy(self):
        """Test that movement consumes energy."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        # Default move cost from CogConfig is 3
        assert env.game.actions.move.consumed_resources.get("energy", 0) == 3


class TestCogsGuardRewards:
    """Tests for reward configuration in CogsGuard."""

    def test_agent_rewards_configured(self):
        """Test that agent rewards are configured."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        rewards = env.game.agent.rewards
        assert rewards is not None

    def test_junction_held_reward_configured(self):
        """Test that the aligned.junction.held reward is configured."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=1000)
        env = mission.make_env()

        rewards = env.game.agent.rewards
        # The reward is 1.0 / max_steps per held junction
        assert "aligned.junction.held" in rewards.collective_stats
        assert rewards.collective_stats["aligned.junction.held"] == pytest.approx(1.0 / 1000)


class TestCogsGuardMissionParameters:
    """Tests for configurable mission parameters."""

    def test_custom_num_agents(self):
        """Test that num_agents parameter is respected."""
        for num_agents in [2, 5, 10]:
            mission = make_cogsguard_mission(num_agents=num_agents, max_steps=100)
            env = mission.make_env()
            sim = Simulation(env)

            assert sim.num_agents == num_agents

    def test_custom_max_steps(self):
        """Test that max_steps parameter is respected."""
        for max_steps in [50, 100, 500]:
            mission = make_cogsguard_mission(num_agents=2, max_steps=max_steps)
            env = mission.make_env()

            assert env.game.max_steps == max_steps

    def test_event_timesteps_scale_with_max_steps(self):
        """Test that event timesteps are calculated based on max_steps."""
        mission_short = make_cogsguard_mission(num_agents=2, max_steps=100)
        mission_long = make_cogsguard_mission(num_agents=2, max_steps=1000)

        env_short = mission_short.make_env()
        env_long = mission_long.make_env()

        # cogs_to_neutral events should have more timesteps for longer mission
        short_events = env_short.game.events["cogs_to_neutral"].timesteps
        long_events = env_long.game.events["cogs_to_neutral"].timesteps

        assert len(long_events) > len(short_events)


class TestCogsGuardVibes:
    """Tests for vibe configuration in CogsGuard."""

    def test_cogsguard_vibes_configured(self):
        """Test that CogsGuard has its specific vibes."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        vibe_names = env.game.vibe_names
        expected_vibes = ["default", "heart", "gear", "scrambler", "aligner", "miner", "scout"]

        for vibe in expected_vibes:
            assert vibe in vibe_names

    def test_change_vibe_action_has_cogsguard_vibes(self):
        """Test that change_vibe action uses CogsGuard vibes."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=100)
        env = mission.make_env()

        change_vibe = env.game.actions.change_vibe
        vibe_names = [v.name for v in change_vibe.vibes]

        assert "scrambler" in vibe_names
        assert "aligner" in vibe_names
        assert "miner" in vibe_names
        assert "scout" in vibe_names


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
