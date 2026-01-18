#!/usr/bin/env python3

"""Test TagFilter configuration."""

import pytest
from pydantic import TypeAdapter

from mettagrid.config.filter_config import (
    AnyFilter,
    Filter,
    HandlerTarget,
    HasTags,
    TagFilter,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mutation_config import EntityTarget, ResourceDeltaMutation


class TestTagFilter:
    """Tests for TagFilter configuration."""

    def test_tag_filter_creation(self):
        """Test creating TagFilter directly."""
        f = TagFilter(tags=["assembler"])
        assert f.filter_type == "tag"
        assert f.tags == ["assembler"]

    def test_tag_filter_multiple_tags(self):
        """Test creating TagFilter with multiple tags."""
        f = TagFilter(tags=["assembler", "charger", "miner"])
        assert f.filter_type == "tag"
        assert f.tags == ["assembler", "charger", "miner"]

    def test_has_tags_helper(self):
        """Test HasTags helper function."""
        f = HasTags(["charger"])
        assert isinstance(f, TagFilter)
        assert f.filter_type == "tag"
        assert f.tags == ["charger"]

    def test_tag_filter_serialization(self):
        """Test TagFilter serialization."""
        f = TagFilter(tags=["battery_station"])
        data = f.model_dump()
        assert data["filter_type"] == "tag"
        assert data["tags"] == ["battery_station"]

    def test_tag_filter_deserialization(self):
        """Test TagFilter deserialization."""
        f = TagFilter(tags=["test_tag"])
        json_str = f.model_dump_json()
        restored = TagFilter.model_validate_json(json_str)
        assert restored.filter_type == "tag"
        assert restored.tags == ["test_tag"]


class TestTagFilterTarget:
    """Tests for TagFilter target configuration."""

    def test_default_target_is_target(self):
        """Default target should be TARGET (not ACTOR)."""
        f = TagFilter(tags=["test"])
        assert f.target == HandlerTarget.TARGET

    def test_explicit_target_actor(self):
        """Can explicitly set target to ACTOR."""
        f = TagFilter(tags=["test"], target=HandlerTarget.ACTOR)
        assert f.target == HandlerTarget.ACTOR

    def test_explicit_target_actor_collective(self):
        """Can explicitly set target to ACTOR_COLLECTIVE."""
        f = TagFilter(tags=["collective:cogs"], target=HandlerTarget.ACTOR_COLLECTIVE)
        assert f.target == HandlerTarget.ACTOR_COLLECTIVE

    def test_target_persists_through_serialization(self):
        """Target should persist through serialization/deserialization."""
        f = TagFilter(tags=["test"], target=HandlerTarget.ACTOR)
        data = f.model_dump()
        restored = TagFilter.model_validate(data)
        assert restored.target == HandlerTarget.ACTOR


class TestTagFilterInUnion:
    """Tests for TagFilter in the AnyFilter union type."""

    def test_tag_filter_in_any_filter_union(self):
        """TagFilter should be recognized in AnyFilter union."""
        adapter = TypeAdapter(AnyFilter)
        data = {"filter_type": "tag", "tags": ["assembler"]}
        f = adapter.validate_python(data)
        assert isinstance(f, TagFilter)
        assert f.tags == ["assembler"]

    def test_tag_filter_discriminator(self):
        """TagFilter should be selected via filter_type discriminator."""
        adapter = TypeAdapter(AnyFilter)
        # Test that the discriminator correctly selects TagFilter
        json_str = '{"filter_type": "tag", "tags": ["charger"], "target": "target"}'
        f = adapter.validate_json(json_str)
        assert isinstance(f, TagFilter)
        assert f.tags == ["charger"]

    def test_tag_filter_round_trip_through_any_filter(self):
        """TagFilter should survive round-trip through AnyFilter."""
        adapter = TypeAdapter(AnyFilter)
        original = TagFilter(tags=["battery_station"], target=HandlerTarget.TARGET)
        json_str = original.model_dump_json()
        restored = adapter.validate_json(json_str)
        assert isinstance(restored, TagFilter)
        assert restored.tags == original.tags
        assert restored.target == original.target


class TestTagFilterInHandler:
    """Tests for TagFilter when used in Handler configuration."""

    def test_handler_with_tag_filter(self):
        """Handler can include TagFilter."""
        handler = Handler(
            radius=3,
            filters=[TagFilter(tags=["assembler"])],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
        )
        assert len(handler.filters) == 1
        assert isinstance(handler.filters[0], TagFilter)
        assert handler.filters[0].tags == ["assembler"]

    def test_handler_with_multiple_filters_including_tag(self):
        """Handler can mix TagFilter with other filter types."""
        from mettagrid.config.filter_config import VibeFilter

        handler = Handler(
            radius=2,
            filters=[
                TagFilter(tags=["charger"]),
                VibeFilter(vibe="charging"),
            ],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 5})],
        )
        assert len(handler.filters) == 2
        assert isinstance(handler.filters[0], TagFilter)
        assert isinstance(handler.filters[1], VibeFilter)

    def test_handler_with_tag_filter_serialization(self):
        """Handler with TagFilter should serialize correctly."""
        handler = Handler(
            radius=1,
            filters=[HasTags(["miner"])],
            mutations=[],
        )
        data = handler.model_dump()
        assert len(data["filters"]) == 1
        assert data["filters"][0]["filter_type"] == "tag"
        assert data["filters"][0]["tags"] == ["miner"]


class TestTagFilterEdgeCases:
    """Edge case tests for TagFilter."""

    def test_empty_tags_list(self):
        """Empty tags list should be allowed."""
        f = TagFilter(tags=[])
        assert f.tags == []

    def test_tag_with_special_characters(self):
        """Tags with special characters like colon should work."""
        f = TagFilter(tags=["collective:cogs"])
        assert f.tags == ["collective:cogs"]

    def test_tag_with_unicode(self):
        """Tags with unicode characters should work."""
        f = TagFilter(tags=["测试tag"])
        assert f.tags == ["测试tag"]

    def test_filter_inherits_from_base(self):
        """TagFilter should inherit from Filter base class."""
        f = TagFilter(tags=["test"])
        assert isinstance(f, Filter)

    @pytest.mark.parametrize(
        "tag",
        [
            "agent",
            "wall",
            "assembler",
            "chest",
            "collective:alpha",
            "collective:beta",
            "miner",
            "charger",
        ],
    )
    def test_common_tag_names(self, tag):
        """Test common tag names used in the game."""
        f = TagFilter(tags=[tag])
        assert f.tags == [tag]
        # Verify serialization round-trip
        restored = TagFilter.model_validate_json(f.model_dump_json())
        assert restored.tags == [tag]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
