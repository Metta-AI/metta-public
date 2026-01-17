#!/usr/bin/env python3

"""Test AlignToCollectiveMutation configuration."""

from mettagrid.config.mutation_config import (
    AlignToCollective,
    AlignToCollectiveMutation,
)


class TestAlignToCollectiveMutation:
    """Tests for AlignToCollectiveMutation configuration."""

    def test_align_to_collective_mutation_creation(self):
        """Test creating AlignToCollectiveMutation directly."""
        m = AlignToCollectiveMutation(collective="cogs")
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "cogs"

    def test_align_to_collective_helper(self):
        """Test AlignToCollective helper function."""
        m = AlignToCollective("sprockets")
        assert isinstance(m, AlignToCollectiveMutation)
        assert m.mutation_type == "align_to_collective"
        assert m.collective == "sprockets"

    def test_align_to_collective_mutation_serialization(self):
        """Test AlignToCollectiveMutation serialization."""
        m = AlignToCollectiveMutation(collective="widgets")
        data = m.model_dump()
        assert data["mutation_type"] == "align_to_collective"
        assert data["collective"] == "widgets"

    def test_align_to_collective_mutation_deserialization(self):
        """Test AlignToCollectiveMutation deserialization."""
        m = AlignToCollectiveMutation(collective="test_collective")
        json_str = m.model_dump_json()
        restored = AlignToCollectiveMutation.model_validate_json(json_str)
        assert restored.mutation_type == "align_to_collective"
        assert restored.collective == "test_collective"


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v"])
