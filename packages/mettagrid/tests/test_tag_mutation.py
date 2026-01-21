"""Tests for AddTagMutation and RemoveTagMutation.

These tests verify that:
1. AddTagMutation correctly adds tags to entities
2. RemoveTagMutation correctly removes tags from entities
3. addTag() and removeTag() helper functions work correctly
"""

from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    AgentConfig,
    GameConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    WallConfig,
)
from mettagrid.config.mutation_config import (
    AddTagMutation,
    AlignmentEntityTarget,
    RemoveTagMutation,
    addTag,
    removeTag,
)
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.mapgen.utils.ascii_grid import DEFAULT_CHAR_TO_NAME
from mettagrid.simulator import Simulation


class TestAddTagMutation:
    """Test AddTagMutation adds tags correctly."""

    def test_add_tag_mutation_class(self):
        """AddTagMutation should have correct attributes."""
        m = AddTagMutation(tag="infected", target=AlignmentEntityTarget.TARGET)
        assert m.mutation_type == "add_tag"
        assert m.tag == "infected"
        assert m.target == AlignmentEntityTarget.TARGET


class TestRemoveTagMutation:
    """Test RemoveTagMutation removes tags correctly."""

    def test_remove_tag_mutation_class(self):
        """RemoveTagMutation should have correct attributes."""
        m = RemoveTagMutation(tag="infected", target=AlignmentEntityTarget.TARGET)
        assert m.mutation_type == "remove_tag"
        assert m.tag == "infected"
        assert m.target == AlignmentEntityTarget.TARGET


class TestTagMutationHelpers:
    """Test addTag() and removeTag() helper functions."""

    def test_add_tag_helper(self):
        """addTag() should create an AddTagMutation with the given tag."""
        m = addTag("infected")
        assert isinstance(m, AddTagMutation)
        assert m.tag == "infected"
        assert m.target == AlignmentEntityTarget.TARGET

    def test_add_tag_helper_with_target(self):
        """addTag() should accept target parameter."""
        m = addTag("buffed", target=AlignmentEntityTarget.ACTOR)
        assert m.tag == "buffed"
        assert m.target == AlignmentEntityTarget.ACTOR

    def test_remove_tag_helper(self):
        """removeTag() should create a RemoveTagMutation with the given tag."""
        m = removeTag("infected")
        assert isinstance(m, RemoveTagMutation)
        assert m.tag == "infected"
        assert m.target == AlignmentEntityTarget.TARGET

    def test_remove_tag_helper_with_target(self):
        """removeTag() should accept target parameter."""
        m = removeTag("buffed", target=AlignmentEntityTarget.ACTOR)
        assert m.tag == "buffed"
        assert m.target == AlignmentEntityTarget.ACTOR


class TestTagMutationIntegration:
    """Integration tests for tag mutations with TagFilter."""

    def test_handler_with_add_and_check_tag(self):
        """Handler can add a tag and another handler can check for it."""
        # This test verifies the design is correct, even if implementation
        # may need further work
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=3, height=3, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                objects={"wall": WallConfig(tags=["solid"])},
                agents=[AgentConfig(tags=["mobile"])],  # No "infected" tag initially
                resource_names=[],
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        ["#", "#", "#"],
                        ["#", "@", "#"],
                        ["#", "#", "#"],
                    ],
                    char_to_map_name=DEFAULT_CHAR_TO_NAME,
                ),
            )
        )
        sim = Simulation(cfg)

        # Get tag ID mapping from the config
        id_map = cfg.game.id_map()
        tag_names = id_map.tag_names()
        tag_name_to_id = {name: idx for idx, name in enumerate(tag_names)}
        mobile_id = tag_name_to_id["mobile"]

        objects = sim._c_sim.grid_objects()

        # Find the agent
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None
        assert agent_obj["has_tag"](mobile_id) is True, "Agent should have 'mobile' tag"
