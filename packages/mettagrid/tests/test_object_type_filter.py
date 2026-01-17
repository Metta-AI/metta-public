#!/usr/bin/env python3

"""Test ObjectTypeFilter configuration."""

import pytest
from pydantic import TypeAdapter

from mettagrid.config.filter_config import (
    AnyFilter,
    Filter,
    HandlerTarget,
    HasTag,
    ObjectTypeFilter,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mutation_config import EntityTarget, ResourceDeltaMutation


class TestObjectTypeFilter:
    """Tests for ObjectTypeFilter configuration."""

    def test_object_type_filter_creation(self):
        """Test creating ObjectTypeFilter directly."""
        f = ObjectTypeFilter(tag="assembler")
        assert f.filter_type == "object_type"
        assert f.tag == "assembler"

    def test_has_tag_helper(self):
        """Test HasTag helper function."""
        f = HasTag("charger")
        assert isinstance(f, ObjectTypeFilter)
        assert f.filter_type == "object_type"
        assert f.tag == "charger"

    def test_object_type_filter_serialization(self):
        """Test ObjectTypeFilter serialization."""
        f = ObjectTypeFilter(tag="battery_station")
        data = f.model_dump()
        assert data["filter_type"] == "object_type"
        assert data["tag"] == "battery_station"

    def test_object_type_filter_deserialization(self):
        """Test ObjectTypeFilter deserialization."""
        f = ObjectTypeFilter(tag="test_tag")
        json_str = f.model_dump_json()
        restored = ObjectTypeFilter.model_validate_json(json_str)
        assert restored.filter_type == "object_type"
        assert restored.tag == "test_tag"


class TestObjectTypeFilterTarget:
    """Tests for ObjectTypeFilter target configuration."""

    def test_default_target_is_target(self):
        """Default target should be TARGET (not ACTOR)."""
        f = ObjectTypeFilter(tag="test")
        assert f.target == HandlerTarget.TARGET

    def test_explicit_target_actor(self):
        """Can explicitly set target to ACTOR."""
        f = ObjectTypeFilter(tag="test", target=HandlerTarget.ACTOR)
        assert f.target == HandlerTarget.ACTOR

    def test_explicit_target_actor_collective(self):
        """Can explicitly set target to ACTOR_COLLECTIVE."""
        f = ObjectTypeFilter(tag="collective:cogs", target=HandlerTarget.ACTOR_COLLECTIVE)
        assert f.target == HandlerTarget.ACTOR_COLLECTIVE

    def test_target_persists_through_serialization(self):
        """Target should persist through serialization/deserialization."""
        f = ObjectTypeFilter(tag="test", target=HandlerTarget.ACTOR)
        data = f.model_dump()
        restored = ObjectTypeFilter.model_validate(data)
        assert restored.target == HandlerTarget.ACTOR


class TestObjectTypeFilterInUnion:
    """Tests for ObjectTypeFilter in the AnyFilter union type."""

    def test_object_type_filter_in_any_filter_union(self):
        """ObjectTypeFilter should be recognized in AnyFilter union."""
        adapter = TypeAdapter(AnyFilter)
        data = {"filter_type": "object_type", "tag": "assembler"}
        f = adapter.validate_python(data)
        assert isinstance(f, ObjectTypeFilter)
        assert f.tag == "assembler"

    def test_object_type_filter_discriminator(self):
        """ObjectTypeFilter should be selected via filter_type discriminator."""
        adapter = TypeAdapter(AnyFilter)
        # Test that the discriminator correctly selects ObjectTypeFilter
        json_str = '{"filter_type": "object_type", "tag": "charger", "target": "target"}'
        f = adapter.validate_json(json_str)
        assert isinstance(f, ObjectTypeFilter)
        assert f.tag == "charger"

    def test_object_type_filter_round_trip_through_any_filter(self):
        """ObjectTypeFilter should survive round-trip through AnyFilter."""
        adapter = TypeAdapter(AnyFilter)
        original = ObjectTypeFilter(tag="battery_station", target=HandlerTarget.TARGET)
        json_str = original.model_dump_json()
        restored = adapter.validate_json(json_str)
        assert isinstance(restored, ObjectTypeFilter)
        assert restored.tag == original.tag
        assert restored.target == original.target


class TestObjectTypeFilterInHandler:
    """Tests for ObjectTypeFilter when used in Handler configuration."""

    def test_handler_with_object_type_filter(self):
        """Handler can include ObjectTypeFilter."""
        handler = Handler(
            radius=3,
            filters=[ObjectTypeFilter(tag="assembler")],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
        )
        assert len(handler.filters) == 1
        assert isinstance(handler.filters[0], ObjectTypeFilter)
        assert handler.filters[0].tag == "assembler"

    def test_handler_with_multiple_filters_including_object_type(self):
        """Handler can mix ObjectTypeFilter with other filter types."""
        from mettagrid.config.filter_config import VibeFilter

        handler = Handler(
            radius=2,
            filters=[
                ObjectTypeFilter(tag="charger"),
                VibeFilter(vibe="charging"),
            ],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 5})],
        )
        assert len(handler.filters) == 2
        assert isinstance(handler.filters[0], ObjectTypeFilter)
        assert isinstance(handler.filters[1], VibeFilter)

    def test_handler_with_object_type_filter_serialization(self):
        """Handler with ObjectTypeFilter should serialize correctly."""
        handler = Handler(
            radius=1,
            filters=[HasTag("miner")],
            mutations=[],
        )
        data = handler.model_dump()
        assert len(data["filters"]) == 1
        assert data["filters"][0]["filter_type"] == "object_type"
        assert data["filters"][0]["tag"] == "miner"


class TestObjectTypeFilterEdgeCases:
    """Edge case tests for ObjectTypeFilter."""

    def test_empty_tag_allowed(self):
        """Empty tag string should be allowed (even if not useful)."""
        f = ObjectTypeFilter(tag="")
        assert f.tag == ""

    def test_tag_with_special_characters(self):
        """Tags with special characters like colon should work."""
        f = ObjectTypeFilter(tag="collective:cogs")
        assert f.tag == "collective:cogs"

    def test_tag_with_unicode(self):
        """Tags with unicode characters should work."""
        f = ObjectTypeFilter(tag="测试tag")
        assert f.tag == "测试tag"

    def test_filter_inherits_from_base(self):
        """ObjectTypeFilter should inherit from Filter base class."""
        f = ObjectTypeFilter(tag="test")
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
        f = ObjectTypeFilter(tag=tag)
        assert f.tag == tag
        # Verify serialization round-trip
        restored = ObjectTypeFilter.model_validate_json(f.model_dump_json())
        assert restored.tag == tag


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
