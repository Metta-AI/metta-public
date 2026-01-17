#!/usr/bin/env python3

"""Test CollectiveFilter configuration."""

import pytest
from pydantic import TypeAdapter

from mettagrid.config.filter_config import (
    AnyFilter,
    BelongsToCollective,
    CollectiveFilter,
    Filter,
    HandlerTarget,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mutation_config import EntityTarget, ResourceDeltaMutation


class TestCollectiveFilter:
    """Tests for CollectiveFilter configuration."""

    def test_collective_filter_creation(self):
        """Test creating CollectiveFilter directly."""
        f = CollectiveFilter(collective="cogs")
        assert f.filter_type == "collective"
        assert f.collective == "cogs"

    def test_belongs_to_collective_helper(self):
        """Test BelongsToCollective helper function."""
        f = BelongsToCollective("sprockets")
        assert isinstance(f, CollectiveFilter)
        assert f.filter_type == "collective"
        assert f.collective == "sprockets"

    def test_collective_filter_serialization(self):
        """Test CollectiveFilter serialization."""
        f = CollectiveFilter(collective="widgets")
        data = f.model_dump()
        assert data["filter_type"] == "collective"
        assert data["collective"] == "widgets"

    def test_collective_filter_deserialization(self):
        """Test CollectiveFilter deserialization."""
        f = CollectiveFilter(collective="test_collective")
        json_str = f.model_dump_json()
        restored = CollectiveFilter.model_validate_json(json_str)
        assert restored.filter_type == "collective"
        assert restored.collective == "test_collective"


class TestCollectiveFilterTarget:
    """Tests for CollectiveFilter target configuration."""

    def test_default_target_is_target(self):
        """Default target should be TARGET (not ACTOR)."""
        f = CollectiveFilter(collective="cogs")
        assert f.target == HandlerTarget.TARGET

    def test_explicit_target_actor(self):
        """Can explicitly set target to ACTOR."""
        f = CollectiveFilter(collective="cogs", target=HandlerTarget.ACTOR)
        assert f.target == HandlerTarget.ACTOR

    def test_target_persists_through_serialization(self):
        """Target should persist through serialization/deserialization."""
        f = CollectiveFilter(collective="cogs", target=HandlerTarget.ACTOR)
        data = f.model_dump()
        restored = CollectiveFilter.model_validate(data)
        assert restored.target == HandlerTarget.ACTOR


class TestCollectiveFilterInUnion:
    """Tests for CollectiveFilter in the AnyFilter union type."""

    def test_collective_filter_in_any_filter_union(self):
        """CollectiveFilter should be recognized in AnyFilter union."""
        adapter = TypeAdapter(AnyFilter)
        data = {"filter_type": "collective", "collective": "cogs"}
        f = adapter.validate_python(data)
        assert isinstance(f, CollectiveFilter)
        assert f.collective == "cogs"

    def test_collective_filter_discriminator(self):
        """CollectiveFilter should be selected via filter_type discriminator."""
        adapter = TypeAdapter(AnyFilter)
        json_str = '{"filter_type": "collective", "collective": "sprockets", "target": "target"}'
        f = adapter.validate_json(json_str)
        assert isinstance(f, CollectiveFilter)
        assert f.collective == "sprockets"

    def test_collective_filter_round_trip_through_any_filter(self):
        """CollectiveFilter should survive round-trip through AnyFilter."""
        adapter = TypeAdapter(AnyFilter)
        original = CollectiveFilter(collective="widgets", target=HandlerTarget.TARGET)
        json_str = original.model_dump_json()
        restored = adapter.validate_json(json_str)
        assert isinstance(restored, CollectiveFilter)
        assert restored.collective == original.collective
        assert restored.target == original.target


class TestCollectiveFilterInHandler:
    """Tests for CollectiveFilter when used in Handler configuration."""

    def test_handler_with_collective_filter(self):
        """Handler can include CollectiveFilter."""
        handler = Handler(
            radius=3,
            filters=[CollectiveFilter(collective="cogs")],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 10})],
        )
        assert len(handler.filters) == 1
        assert isinstance(handler.filters[0], CollectiveFilter)
        assert handler.filters[0].collective == "cogs"

    def test_handler_with_multiple_filters_including_collective(self):
        """Handler can mix CollectiveFilter with other filter types."""
        from mettagrid.config.filter_config import ObjectTypeFilter

        handler = Handler(
            radius=2,
            filters=[
                CollectiveFilter(collective="cogs"),
                ObjectTypeFilter(tag="charger"),
            ],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"energy": 5})],
        )
        assert len(handler.filters) == 2
        assert isinstance(handler.filters[0], CollectiveFilter)
        assert isinstance(handler.filters[1], ObjectTypeFilter)

    def test_handler_with_collective_filter_serialization(self):
        """Handler with CollectiveFilter should serialize correctly."""
        handler = Handler(
            radius=1,
            filters=[BelongsToCollective("widgets")],
            mutations=[],
        )
        data = handler.model_dump()
        assert len(data["filters"]) == 1
        assert data["filters"][0]["filter_type"] == "collective"
        assert data["filters"][0]["collective"] == "widgets"


class TestCollectiveFilterEdgeCases:
    """Edge case tests for CollectiveFilter."""

    def test_empty_collective_allowed(self):
        """Empty collective string should be allowed (even if not useful)."""
        f = CollectiveFilter(collective="")
        assert f.collective == ""

    def test_collective_with_special_characters(self):
        """Collective names with special characters should work."""
        f = CollectiveFilter(collective="team-alpha_1")
        assert f.collective == "team-alpha_1"

    def test_filter_inherits_from_base(self):
        """CollectiveFilter should inherit from Filter base class."""
        f = CollectiveFilter(collective="test")
        assert isinstance(f, Filter)

    @pytest.mark.parametrize(
        "collective",
        [
            "cogs",
            "clips",
            "sprockets",
            "widgets",
            "team_alpha",
            "team_beta",
            "faction1",
            "faction2",
        ],
    )
    def test_common_collective_names(self, collective):
        """Test common collective names used in the game."""
        f = CollectiveFilter(collective=collective)
        assert f.collective == collective
        # Verify serialization round-trip
        restored = CollectiveFilter.model_validate_json(f.model_dump_json())
        assert restored.collective == collective


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
