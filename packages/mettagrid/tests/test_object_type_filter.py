#!/usr/bin/env python3

"""Test TagFilter configuration."""

import pytest
from pydantic import TypeAdapter

from mettagrid.config.filter_config import (
    AnyFilter,
    Filter,
    HandlerTarget,
    TagFilter,
    hasTag,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mutation_config import EntityTarget, ResourceDeltaMutation


class TestTagFilter:
    """Tests for TagFilter configuration."""

    def test_tag_filter_creation(self):
        """Test creating TagFilter directly."""
        f = TagFilter(name="type", value="assembler")
        assert f.filter_type == "tag"
        assert f.name == "type"
        assert f.value == "assembler"

    def test_has_tag_helper(self):
        """Test hasTag helper function."""
        f = hasTag("type", "charger")
        assert isinstance(f, TagFilter)
        assert f.filter_type == "tag"
        assert f.name == "type"
        assert f.value == "charger"

    def test_tag_filter_serialization(self):
        """Test TagFilter serialization."""
        f = TagFilter(name="type", value="battery_station")
        data = f.model_dump()
        assert data["filter_type"] == "tag"
        assert data["name"] == "type"
        assert data["value"] == "battery_station"

    def test_tag_filter_deserialization(self):
        """Test TagFilter deserialization."""
        f = TagFilter(name="type", value="test_tag")
        json_str = f.model_dump_json()
        restored = TagFilter.model_validate_json(json_str)
        assert restored.filter_type == "tag"
        assert restored.name == "type"
        assert restored.value == "test_tag"


class TestTagFilterTarget:
    """Tests for TagFilter target configuration."""

    def test_default_target_is_target(self):
        """Default target should be TARGET (not ACTOR)."""
        f = TagFilter(name="type", value="test")
        assert f.target == HandlerTarget.TARGET

    def test_explicit_target_actor(self):
        """Can explicitly set target to ACTOR."""
        f = TagFilter(name="type", value="test", target=HandlerTarget.ACTOR)
        assert f.target == HandlerTarget.ACTOR

    def test_explicit_target_actor_collective(self):
        """Can explicitly set target to ACTOR_COLLECTIVE."""
        f = TagFilter(name="collective", value="cogs", target=HandlerTarget.ACTOR_COLLECTIVE)
        assert f.target == HandlerTarget.ACTOR_COLLECTIVE

    def test_target_persists_through_serialization(self):
        """Target should persist through serialization/deserialization."""
        f = TagFilter(name="type", value="test", target=HandlerTarget.ACTOR)
        data = f.model_dump()
        restored = TagFilter.model_validate(data)
        assert restored.target == HandlerTarget.ACTOR


class TestTagFilterInUnion:
    """Tests for TagFilter in the AnyFilter union type."""

    def test_tag_filter_in_any_filter_union(self):
        """TagFilter should be recognized in AnyFilter union."""
        adapter = TypeAdapter(AnyFilter)
        data = {"filter_type": "tag", "name": "type", "value": "assembler"}
        f = adapter.validate_python(data)
        assert isinstance(f, TagFilter)
        assert f.name == "type"
        assert f.value == "assembler"

    def test_tag_filter_discriminator(self):
        """TagFilter should be selected via filter_type discriminator."""
        adapter = TypeAdapter(AnyFilter)
        # Test that the discriminator correctly selects TagFilter
        json_str = '{"filter_type": "tag", "name": "type", "value": "charger", "target": "target"}'
        f = adapter.validate_json(json_str)
        assert isinstance(f, TagFilter)
        assert f.name == "type"
        assert f.value == "charger"

    def test_tag_filter_round_trip_through_any_filter(self):
        """TagFilter should survive round-trip through AnyFilter."""
        adapter = TypeAdapter(AnyFilter)
        original = TagFilter(name="type", value="battery_station", target=HandlerTarget.TARGET)
        json_str = original.model_dump_json()
        restored = adapter.validate_json(json_str)
        assert isinstance(restored, TagFilter)
        assert restored.name == original.name
        assert restored.value == original.value
        assert restored.target == original.target


class TestTagFilterInHandler:
    """Tests for TagFilter when used in Handler configuration."""

    def test_handler_with_tag_filter(self):
        """Handler can include TagFilter."""
        handler = Handler(
            radius=3,
            filters=[TagFilter(name="type", value="assembler")],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
        )
        assert len(handler.filters) == 1
        assert isinstance(handler.filters[0], TagFilter)
        assert handler.filters[0].name == "type"
        assert handler.filters[0].value == "assembler"

    def test_handler_with_multiple_filters_including_tag(self):
        """Handler can mix TagFilter with other filter types."""
        from mettagrid.config.filter_config import VibeFilter

        handler = Handler(
            radius=2,
            filters=[
                TagFilter(name="type", value="charger"),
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
            filters=[hasTag("type", "miner")],
            mutations=[],
        )
        data = handler.model_dump()
        assert len(data["filters"]) == 1
        assert data["filters"][0]["filter_type"] == "tag"
        assert data["filters"][0]["name"] == "type"
        assert data["filters"][0]["value"] == "miner"


class TestTagFilterEdgeCases:
    """Edge case tests for TagFilter."""

    def test_empty_value_allowed(self):
        """Empty value string should be allowed (even if not useful)."""
        f = TagFilter(name="type", value="")
        assert f.value == ""

    def test_tag_with_special_characters(self):
        """Tag values with special characters should work."""
        f = TagFilter(name="collective", value="cogs")
        assert f.name == "collective"
        assert f.value == "cogs"

    def test_tag_with_unicode(self):
        """Tag values with unicode characters should work."""
        f = TagFilter(name="type", value="测试tag")
        assert f.value == "测试tag"

    def test_filter_inherits_from_base(self):
        """TagFilter should inherit from Filter base class."""
        f = TagFilter(name="type", value="test")
        assert isinstance(f, Filter)

    @pytest.mark.parametrize(
        "name,value",
        [
            ("type", "agent"),
            ("type", "wall"),
            ("type", "assembler"),
            ("type", "chest"),
            ("collective", "alpha"),
            ("collective", "beta"),
            ("type", "miner"),
            ("type", "charger"),
        ],
    )
    def test_common_tag_names(self, name, value):
        """Test common tag name:value pairs used in the game."""
        f = TagFilter(name=name, value=value)
        assert f.name == name
        assert f.value == value
        # Verify serialization round-trip
        restored = TagFilter.model_validate_json(f.model_dump_json())
        assert restored.name == name
        assert restored.value == value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
