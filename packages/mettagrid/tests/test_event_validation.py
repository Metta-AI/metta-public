"""Tests for event validation."""

import pytest
from pydantic import ValidationError

from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter_config import ObjectTypeFilter, hasTag, typeTag
from mettagrid.config.mutation_config import LogStat


class TestEventValidation:
    def test_event_requires_target_tag(self):
        """Event requires target_tag field for TagIndex lookup."""
        with pytest.raises(ValidationError):
            EventConfig(
                name="invalid_event",
                # Missing target_tag - required field
                timesteps=periodic(start=1, period=10, end=100),
                filters=[hasTag("type:target")],
                mutations=[LogStat(stat="test")],
            )

    def test_event_with_target_tag_and_filters_passes(self):
        """Event with target_tag and filters should pass validation."""
        event = EventConfig(
            name="valid_event",
            target_tag=typeTag("target"),
            timesteps=periodic(start=1, period=10, end=100),
            filters=[ObjectTypeFilter(tag="type:target")],
            mutations=[LogStat(stat="test")],
        )
        assert event.name == "valid_event"
        assert event.target_tag == "type:target"
        assert len(event.filters) == 1
