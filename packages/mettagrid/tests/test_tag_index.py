"""Tests for TagIndex class."""

from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    AgentConfig,
    GameConfig,
    MettaGridConfig,
    NoopActionConfig,
    ObsConfig,
    WallConfig,
)
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.mapgen.utils.ascii_grid import DEFAULT_CHAR_TO_NAME
from mettagrid.mettagrid_c import TagIndex
from mettagrid.simulator import Simulation


class TestTagIndex:
    def test_tag_index_exists(self):
        """TagIndex class should be importable."""
        index = TagIndex()
        assert index is not None


class TestGridObjectTagMethods:
    """Tests for GridObject has_tag, add_tag, remove_tag methods."""

    def test_grid_object_has_tag(self):
        """GridObject should have has_tag method that returns correct values."""
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=5, height=5, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                objects={"wall": WallConfig(tags=["solid", "blocking"])},
                agents=[AgentConfig(tags=["mobile", "player"])],
                resource_names=[],
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        ["#", "#", "#", "#", "#"],
                        ["#", "@", ".", ".", "#"],
                        ["#", ".", ".", ".", "#"],
                        ["#", ".", ".", ".", "#"],
                        ["#", "#", "#", "#", "#"],
                    ],
                    char_to_map_name=DEFAULT_CHAR_TO_NAME,
                ),
            )
        )
        sim = Simulation(cfg)

        # Get the agent (first object after walls typically)
        objects = sim._c_sim.grid_objects()

        # Find an agent object
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None, "Should find an agent object"

        # Agent should have "mobile" and "player" tags
        # Tag IDs are sorted alphabetically: blocking=0, mobile=1, player=2, solid=3
        # So agent should have tag IDs 1 and 2
        assert agent_obj["has_tag"](1) is True, "Agent should have 'mobile' tag (id=1)"
        assert agent_obj["has_tag"](2) is True, "Agent should have 'player' tag (id=2)"
        assert agent_obj["has_tag"](0) is False, "Agent should not have 'blocking' tag (id=0)"
        assert agent_obj["has_tag"](3) is False, "Agent should not have 'solid' tag (id=3)"

    def test_grid_object_add_tag(self):
        """GridObject add_tag should add a tag."""
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=3, height=3, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                objects={"wall": WallConfig(tags=["solid"])},
                agents=[AgentConfig(tags=["mobile"])],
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
        objects = sim._c_sim.grid_objects()

        # Find the agent
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None

        # Tag IDs: mobile=0, solid=1
        # Agent has mobile (0), not solid (1)
        assert agent_obj["has_tag"](0) is True, "Agent should have 'mobile' tag"
        assert agent_obj["has_tag"](1) is False, "Agent should not have 'solid' tag yet"

        # Add 'solid' tag
        agent_obj["add_tag"](1)

        # Now agent should have both tags
        assert agent_obj["has_tag"](1) is True, "Agent should now have 'solid' tag"

    def test_grid_object_remove_tag(self):
        """GridObject remove_tag should remove a tag."""
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=3, height=3, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                objects={"wall": WallConfig(tags=["solid"])},
                agents=[AgentConfig(tags=["mobile", "player"])],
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
        objects = sim._c_sim.grid_objects()

        # Find the agent
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None

        # Tag IDs: mobile=0, player=1, solid=2
        assert agent_obj["has_tag"](0) is True, "Agent should have 'mobile' tag"
        assert agent_obj["has_tag"](1) is True, "Agent should have 'player' tag"

        # Remove 'mobile' tag
        agent_obj["remove_tag"](0)

        # Now agent should only have 'player' tag
        assert agent_obj["has_tag"](0) is False, "Agent should no longer have 'mobile' tag"
        assert agent_obj["has_tag"](1) is True, "Agent should still have 'player' tag"

    def test_add_tag_idempotent(self):
        """Adding a tag that already exists should be a no-op."""
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=3, height=3, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                agents=[AgentConfig(tags=["mobile"])],
                resource_names=[],
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        [".", ".", "."],
                        [".", "@", "."],
                        [".", ".", "."],
                    ],
                    char_to_map_name=DEFAULT_CHAR_TO_NAME,
                ),
            )
        )
        sim = Simulation(cfg)
        objects = sim._c_sim.grid_objects()

        # Find the agent
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None

        # Tag ID: mobile=0
        assert agent_obj["has_tag"](0) is True

        # Add 'mobile' again - should not cause errors or duplicate
        agent_obj["add_tag"](0)
        assert agent_obj["has_tag"](0) is True

    def test_remove_nonexistent_tag(self):
        """Removing a tag that doesn't exist should be a no-op."""
        cfg = MettaGridConfig(
            game=GameConfig(
                num_agents=1,
                obs=ObsConfig(width=3, height=3, num_tokens=100),
                max_steps=100,
                actions=ActionsConfig(noop=NoopActionConfig()),
                agents=[AgentConfig(tags=["mobile"])],
                resource_names=[],
                map_builder=AsciiMapBuilder.Config(
                    map_data=[
                        [".", ".", "."],
                        [".", "@", "."],
                        [".", ".", "."],
                    ],
                    char_to_map_name=DEFAULT_CHAR_TO_NAME,
                ),
            )
        )
        sim = Simulation(cfg)
        objects = sim._c_sim.grid_objects()

        # Find the agent
        agent_obj = None
        for _obj_id, obj_data in objects.items():
            if obj_data["type_name"] == "agent":
                agent_obj = obj_data
                break

        assert agent_obj is not None

        # Try to remove a tag that doesn't exist (tag ID 999)
        agent_obj["remove_tag"](999)

        # Should not cause errors, original tag still there
        assert agent_obj["has_tag"](0) is True
