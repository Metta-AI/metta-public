"""Tests for TagIndex class."""

from mettagrid.mettagrid_c import TagIndex


class TestTagIndex:
    def test_tag_index_exists(self):
        """TagIndex class should be importable."""
        index = TagIndex()
        assert index is not None
