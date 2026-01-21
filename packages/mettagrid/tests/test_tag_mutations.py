"""Tests for AddTagMutation and RemoveTagMutation."""

from mettagrid.config.mutation_config import (
    AddTagMutation,
    AlignmentEntityTarget,
    RemoveTagMutation,
    addTag,
    removeTag,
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
        mutation = addTag("foo")
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_add_tag_helper_with_actor(self):
        mutation = addTag("bar", target=AlignmentEntityTarget.ACTOR)
        assert mutation.target == AlignmentEntityTarget.ACTOR

    def test_remove_tag_helper(self):
        mutation = removeTag("foo")
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "foo"
        assert mutation.target == AlignmentEntityTarget.TARGET

    def test_remove_tag_helper_with_actor(self):
        mutation = removeTag("bar", target=AlignmentEntityTarget.ACTOR)
        assert mutation.target == AlignmentEntityTarget.ACTOR
