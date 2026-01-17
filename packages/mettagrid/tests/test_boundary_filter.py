#!/usr/bin/env python3

"""Test BoundaryFilter configuration."""

from mettagrid.config.filter_config import AtBoundary, BoundaryFilter


class TestBoundaryFilter:
    """Tests for BoundaryFilter configuration."""

    def test_boundary_filter_creation(self):
        """Test creating BoundaryFilter directly."""
        f = BoundaryFilter(collective_a="cogs", collective_b="clips")
        assert f.filter_type == "boundary"
        assert f.collective_a == "cogs"
        assert f.collective_b == "clips"

    def test_at_boundary_helper(self):
        """Test AtBoundary helper function."""
        f = AtBoundary("sprockets", "widgets")
        assert isinstance(f, BoundaryFilter)
        assert f.filter_type == "boundary"
        assert f.collective_a == "sprockets"
        assert f.collective_b == "widgets"

    def test_boundary_filter_serialization(self):
        """Test BoundaryFilter serialization."""
        f = BoundaryFilter(collective_a="team_a", collective_b="team_b")
        data = f.model_dump()
        assert data["filter_type"] == "boundary"
        assert data["collective_a"] == "team_a"
        assert data["collective_b"] == "team_b"

    def test_boundary_filter_deserialization(self):
        """Test BoundaryFilter deserialization."""
        f = BoundaryFilter(collective_a="red", collective_b="blue")
        json_str = f.model_dump_json()
        restored = BoundaryFilter.model_validate_json(json_str)
        assert restored.filter_type == "boundary"
        assert restored.collective_a == "red"
        assert restored.collective_b == "blue"


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
