#!/usr/bin/env python3

"""Tests for CogsGuardMission clip takeover events.

These tests verify that CogsGuardMission correctly configures the events
for territorial expansion using isNear and alignment mutations.
"""

import pytest

from cogames.cogs_vs_clips.missions import make_cogsguard_mission


class TestCogsGuardMissionEvents:
    """Tests for CogsGuardMission with clip takeover events."""

    def test_cogsguard_mission_has_events(self):
        """Test that CogsGuardMission creates events correctly."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=500)
        env = mission.make_env()

        # Verify events are configured
        assert len(env.game.events) == 3
        assert "initial_clips" in env.game.events
        assert "cogs_to_neutral" in env.game.events
        assert "neutral_to_clips" in env.game.events

        # Verify cogs_to_neutral event uses isA, NearCollective and isAlignedTo
        e1 = env.game.events["cogs_to_neutral"]
        assert len(e1.filters) == 3
        assert e1.filters[0].filter_type == "object_type"
        assert e1.filters[0].tag == "type:junction"
        assert e1.filters[1].filter_type == "near_collective"
        assert e1.filters[1].collective == "clips"
        assert e1.filters[2].filter_type == "collective"
        assert e1.filters[2].collective == "cogs"
        assert e1.mutations[0].mutation_type == "alignment"

        # Verify neutral_to_clips event
        e2 = env.game.events["neutral_to_clips"]
        assert e2.filters[0].filter_type == "object_type"
        assert e2.filters[0].tag == "type:junction"
        assert e2.filters[1].filter_type == "near_collective"
        assert e2.filters[1].collective == "clips"
        assert e2.mutations[0].mutation_type == "align_to_collective"
        assert e2.mutations[0].collective == "clips"

    def test_cogsguard_mission_event_timesteps(self):
        """Test that event timesteps are calculated correctly based on max_steps."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=300)
        env = mission.make_env()

        # cogs_to_neutral: clips_scramble_start=10, clips_scramble_interval=100
        # periodic(10, 100, 300) = [10, 110, 210]
        expected_cogs_to_neutral = [10, 110, 210]
        # neutral_to_clips: clips_align_start=2000, clips_align_interval=100
        # periodic(2000, 100, 300) = [] (start > end, empty list)
        expected_neutral_to_clips = []
        assert env.game.events["cogs_to_neutral"].timesteps == expected_cogs_to_neutral
        assert env.game.events["neutral_to_clips"].timesteps == expected_neutral_to_clips

    def test_cogsguard_mission_collectives(self):
        """Test that CogsGuardMission has cogs and clips collectives (no neutral)."""
        mission = make_cogsguard_mission(num_agents=2, max_steps=500)
        env = mission.make_env()

        # Should have cogs and clips collectives, but NOT neutral
        assert "cogs" in env.game.collectives
        assert "clips" in env.game.collectives
        assert "neutral" not in env.game.collectives

    def test_cogsguard_event_serialization_roundtrip(self):
        """Test that mission events survive serialization/deserialization."""
        from mettagrid.config.mettagrid_config import MettaGridConfig

        mission = make_cogsguard_mission(num_agents=2, max_steps=200)
        env = mission.make_env()

        # Serialize and deserialize
        json_str = env.model_dump_json()
        restored = MettaGridConfig.model_validate_json(json_str)

        # Verify events are preserved
        assert len(restored.game.events) == 3

        # Verify cogs_to_neutral event (scramble_start=10, scramble_interval=100)
        # periodic(10, 100, 200) = [10, 110]
        e1 = restored.game.events["cogs_to_neutral"]
        assert e1.timesteps == [10, 110]
        assert len(e1.filters) == 3
        assert e1.filters[0].filter_type == "object_type"
        assert e1.filters[0].tag == "type:junction"
        assert e1.filters[1].filter_type == "near_collective"
        assert e1.filters[1].collective == "clips"
        assert e1.filters[2].filter_type == "collective"
        assert e1.filters[2].collective == "cogs"

        # Verify neutral_to_clips event (align_start=2000, align_interval=100)
        # With max_steps=200, start > end, so empty list
        e2 = restored.game.events["neutral_to_clips"]
        assert e2.timesteps == []
        assert e2.filters[0].filter_type == "object_type"
        assert e2.filters[0].tag == "type:junction"
        assert e2.filters[1].filter_type == "near_collective"
        assert e2.filters[1].collective == "clips"
        assert e2.filters[1].radius == 10  # default clips_align_radius


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
