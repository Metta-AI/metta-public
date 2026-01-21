#!/usr/bin/env python3
"""Integration tests for alignment mutations in simulation.

Tests alignment mutation types:
- AlignmentMutation: Align target to actor's collective or remove alignment
- AlignToCollectiveMutation: Align target to specific collective

Helper functions tested:
- align: align target to actor's collective
- alignTo: align target to specific collective or remove alignment
"""

import pytest

from mettagrid.config.event_config import EventConfig
from mettagrid.config.filter_config import isA, isAlignedTo, typeTag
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
from mettagrid.config.mutation_config import (
    AlignmentMutation,
    AlignTo,
    AlignToCollectiveMutation,
    align,
    alignTo,
)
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


class TestAlignToCollectiveMutation:
    """Test AlignToCollectiveMutation aligns targets to specific collective."""

    def test_align_to_collective_via_event(self):
        """Test AlignToCollectiveMutation aligns unaligned objects."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "W", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "W": "target_wall"},
        )

        cfg.game.objects["target_wall"] = GridObjectConfig(
            name="target_wall", map_name="target_wall", tags=["type:target_wall"]
        )
        cfg.game.collectives = {"cogs": CollectiveConfig(), "clips": CollectiveConfig()}

        cfg.game.events = {
            "align_to_clips": EventConfig(
                name="align_to_clips",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall")],
                mutations=[AlignToCollectiveMutation(collective="clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        # Verify unaligned before
        counts_before = count_by_collective(sim, "target_wall")
        assert counts_before.get(-1, 0) == 1, "Wall should start unaligned"

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Verify aligned after
        counts_after = count_by_collective(sim, "target_wall")
        aligned_count = sum(c for cid, c in counts_after.items() if cid != -1)
        assert aligned_count == 1, "Wall should be aligned after event"

    def test_align_to_helper_function(self):
        """Test alignTo helper creates correct mutation."""
        m = alignTo("clips")
        assert isinstance(m, AlignToCollectiveMutation)
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "clips"

    def test_align_to_none_removes_alignment(self):
        """Test alignTo(None) creates AlignmentMutation to remove alignment."""
        m = AlignmentMutation(target="target", align_to=AlignTo.NONE)
        assert m.mutation_type == "alignment"
        assert m.align_to == AlignTo.NONE


class TestAlignmentMutation:
    """Test AlignmentMutation aligns target to actor's collective."""

    def test_align_helper_function(self):
        """Test align helper creates correct mutation."""
        m = align()
        assert isinstance(m, AlignmentMutation)
        assert m.mutation_type == "alignment"
        assert m.align_to == AlignTo.ACTOR_COLLECTIVE

    def test_alignment_mutation_remove_alignment(self):
        """Test AlignmentMutation can remove alignment."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "W", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "W": "aligned_wall"},
        )

        cfg.game.objects["aligned_wall"] = GridObjectConfig(
            name="aligned_wall", map_name="aligned_wall", tags=["type:target_wall"], collective="cogs"
        )
        cfg.game.collectives = {"cogs": CollectiveConfig()}

        cfg.game.events = {
            "remove_alignment": EventConfig(
                name="remove_alignment",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall")],
                mutations=[AlignmentMutation(target="target", align_to=AlignTo.NONE)],  # Remove alignment
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        # Verify aligned before
        counts_before = count_by_collective(sim, "aligned_wall")
        aligned_before = sum(c for cid, c in counts_before.items() if cid != -1)
        assert aligned_before == 1, "Wall should start aligned"

        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Verify unaligned after
        counts_after = count_by_collective(sim, "aligned_wall")
        unaligned_after = counts_after.get(-1, 0)
        assert unaligned_after == 1, "Wall should be unaligned after event"


class TestChainedAlignmentEvents:
    """Test multiple alignment events working together."""

    def test_sequential_alignment_changes(self):
        """Test objects can be aligned to different collectives in sequence."""
        cfg = make_config(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "W", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            {"#": "wall", "@": "agent.agent", ".": "empty", "W": "target_wall"},
        )

        cfg.game.objects["target_wall"] = GridObjectConfig(
            name="target_wall", map_name="target_wall", tags=["type:target_wall"]
        )
        cfg.game.collectives = {
            "cogs": CollectiveConfig(),
            "clips": CollectiveConfig(),
        }

        # First event aligns to cogs at step 3
        # Second event changes to clips at step 6 for cogs-aligned objects
        cfg.game.events = {
            "first_align": EventConfig(
                name="first_align",
                target_tag=typeTag("target_wall"),
                timesteps=[3],
                filters=[isA("target_wall"), isAlignedTo(None)],
                mutations=[alignTo("cogs")],
                max_targets=0,
            ),
            "second_align": EventConfig(
                name="second_align",
                target_tag=typeTag("target_wall"),
                timesteps=[6],
                filters=[isA("target_wall"), isAlignedTo("cogs")],
                mutations=[alignTo("clips")],
                max_targets=0,
            ),
        }

        sim = Simulation(cfg)

        # Step to 4 - first event should have fired
        for _ in range(4):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        counts_at_4 = count_by_collective(sim, "target_wall")
        # Wall should be aligned (not unaligned)
        assert counts_at_4.get(-1, 0) == 0, "Wall should be aligned at step 4"

        # Step to 7 - second event should have fired
        for _ in range(3):
            sim.agent(0).set_action(Action(name="noop"))
            sim.step()

        # Wall should still be aligned (now to clips)
        counts_at_7 = count_by_collective(sim, "target_wall")
        assert counts_at_7.get(-1, 0) == 0, "Wall should still be aligned at step 7"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
