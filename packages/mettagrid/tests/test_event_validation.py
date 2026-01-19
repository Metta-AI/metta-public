"""Tests for event validation."""

import pytest

from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter_config import ObjectTypeFilter
from mettagrid.config.mutation_config import LogStat


class TestEventValidation:
    def test_event_without_tag_filter_raises(self):
        """Event without ObjectTypeFilter should raise validation error."""
        with pytest.raises(ValueError, match="must have at least one ObjectTypeFilter"):
            EventConfig(
                name="invalid_event",
                timesteps=periodic(start=1, period=10, end=100),
                filters=[],  # No ObjectTypeFilter!
                mutations=[LogStat(stat="test")],
            )

    def test_event_with_tag_filter_passes(self):
        """Event with ObjectTypeFilter should pass validation."""
        event = EventConfig(
            name="valid_event",
            timesteps=periodic(start=1, period=10, end=100),
            filters=[ObjectTypeFilter(tag="target_tag")],
            mutations=[LogStat(stat="test")],
        )
        assert event.name == "valid_event"
        assert len(event.filters) == 1
