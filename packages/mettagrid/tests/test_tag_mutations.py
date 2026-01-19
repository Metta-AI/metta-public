"""Tests for AddTagMutation and RemoveTagMutation."""

from mettagrid.config.mutation_config import (
    AddTag,
    AddTagMutation,
    AlignmentEntityTarget,
    RemoveTag,
    RemoveTagMutation,
)


class TestTagMutationConfig:
    def test_add_tag_mutation_creation(self):
        mutation = AddTagMutation(tag="foo", target=AlignmentEntityTarget.TARGET)
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_add_tag_mutation_default_target(self):
        mutation = AddTagMutation(tag="bar")
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "bar"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_add_tag_mutation_actor_target(self):
        mutation = AddTagMutation(tag="baz", target=AlignmentEntityTarget.ACTOR)
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "baz"
        assert mutation.target == AlignmentEntityTarget.ACTOR

    def test_remove_tag_mutation_creation(self):
        mutation = RemoveTagMutation(tag="foo", target=AlignmentEntityTarget.TARGET)
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_remove_tag_mutation_default_target(self):
        mutation = RemoveTagMutation(tag="bar")
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "bar"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_remove_tag_mutation_actor_target(self):
        mutation = RemoveTagMutation(tag="baz", target=AlignmentEntityTarget.ACTOR)
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "baz"
        assert mutation.target == AlignmentEntityTarget.ACTOR


class TestTagMutationHelpers:
    def test_add_tag_helper(self):
        mutation = AddTag("foo")
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_add_tag_helper_with_actor(self):
        mutation = AddTag("bar", target=AlignmentEntityTarget.ACTOR)
        assert mutation.target == AlignmentEntityTarget.ACTOR

    def test_remove_tag_helper(self):
        mutation = RemoveTag("foo")
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_remove_tag_helper_with_actor(self):
        mutation = RemoveTag("bar", target=AlignmentEntityTarget.ACTOR)
        assert mutation.target == AlignmentEntityTarget.ACTOR
