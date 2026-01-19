"""Filter configuration classes and helper functions.

This module defines filter types used to determine when handlers should trigger.
Filters check conditions on actors, targets, or their collectives.
"""

from __future__ import annotations

from enum import StrEnum, auto
from typing import Annotated, Literal, Union

from pydantic import Discriminator, Field, Tag

from mettagrid.base_config import Config
from mettagrid.config.mutation_config import AlignmentEntityTarget, EntityTarget

# Alias for backwards compatibility - HandlerTarget is the same as EntityTarget
HandlerTarget = EntityTarget

# Alias for backwards compatibility - AlignmentTarget is the same as AlignmentEntityTarget
AlignmentTarget = AlignmentEntityTarget


class AlignmentCondition(StrEnum):
    """Conditions for alignment filter checks."""

    ALIGNED = auto()  # target has any collective
    UNALIGNED = auto()  # target has no collective
    SAME_COLLECTIVE = auto()  # target has same collective as actor
    DIFFERENT_COLLECTIVE = auto()  # target has different collective than actor (but is aligned)
    NOT_SAME_COLLECTIVE = auto()  # target is not aligned to actor (unaligned OR different_collective)


class Filter(Config):
    """Base class for handler filters. All filters in a handler must pass."""

    target: HandlerTarget = Field(
        default=HandlerTarget.ACTOR,
        description="Entity to check the filter against",
    )


class VibeFilter(Filter):
    """Filter that checks if the target entity has a specific vibe."""

    filter_type: Literal["vibe"] = "vibe"
    vibe: str = Field(description="Vibe name that must match")


class ResourceFilter(Filter):
    """Filter that checks if the target entity has required resources."""

    filter_type: Literal["resource"] = "resource"
    resources: dict[str, int] = Field(
        default_factory=dict,
        description="Minimum resource amounts required",
    )


class AlignmentFilter(Filter):
    """Filter that checks the alignment status of a target.

    Can check if target is aligned/unaligned, or if it's aligned to
    the same/different collective as the actor.
    """

    filter_type: Literal["alignment"] = "alignment"
    target: AlignmentTarget = Field(
        default=AlignmentTarget.TARGET,
        description="Entity to check the filter against (only actor/target for alignment)",
    )
    alignment: AlignmentCondition = Field(
        description=(
            "Alignment condition to check: "
            "'aligned' = target has any collective, "
            "'unaligned' = target has no collective, "
            "'same_collective' = target has same collective as actor, "
            "'different_collective' = target has different collective than actor (but is aligned), "
            "'not_same_collective' = target is not aligned to actor (unaligned OR different_collective)"
        ),
    )


class TagFilter(Filter):
    """Filter that checks if the target has a specific tag with name:value format.

    This is useful for events that should only affect certain object types.
    Objects are tagged via their `tags` field in GridObjectConfig.

    Example:
        TagFilter(name="type", value="assembler")  # only affects objects with "type:assembler" tag
        TagFilter(name="collective", value="cogs")  # only affects objects in cogs collective
    """

    filter_type: Literal["tag"] = "tag"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    name: str = Field(description="Tag name (first part before colon)")
    value: str = Field(description="Tag value (second part after colon)")


class ObjectTypeFilter(Filter):
    """Filter that checks if the target has a specific tag (for events).

    This is used by events to select objects by type tag. The tag field
    should be in "name:value" format matching the object's tags.

    Example:
        ObjectTypeFilter(tag="type:assembler")  # only affects assembler objects
        ObjectTypeFilter(tag="type:wall")  # only affects wall objects
    """

    filter_type: Literal["object_type"] = "object_type"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    tag: str = Field(description="Full tag in name:value format")


class CollectiveFilter(Filter):
    """Filter that checks if the target belongs to a specific collective.

    Example:
        CollectiveFilter(collective="cogs")  # only affects cogs-aligned objects
    """

    filter_type: Literal["collective"] = "collective"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    collective: str = Field(description="Collective name to check membership against")


class NearCollectiveFilter(Filter):
    """Filter that checks if the target is near a collective's objects.

    This is useful for events that should affect objects near a collective.

    Example:
        NearCollectiveFilter(collective="cogs", radius=2)  # near cogs objects
    """

    filter_type: Literal["near_collective"] = "near_collective"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    collective: str = Field(description="Collective name to check proximity to")
    radius: int = Field(default=1, description="Chebyshev distance (square radius) to check")


# Forward reference for recursive filter types - resolved after NearFilter is defined
InnerFilter = Annotated[
    Union[
        Annotated["VibeFilter", Tag("vibe")],
        Annotated["ResourceFilter", Tag("resource")],
        Annotated["AlignmentFilter", Tag("alignment")],
        Annotated["TagFilter", Tag("tag")],
    ],
    Discriminator("filter_type"),
]


class NearFilter(Filter):
    """Filter that checks if target is within radius of an object matching inner filters.

    This is useful for proximity-based mechanics. The filter passes if:
    - Target is within the specified radius of an object that passes ALL inner filters

    Examples:
        isNear(isAlignedTo("clips"), radius=2)  # Near objects aligned to clips
        isNear(isA("junction"), radius=3)  # Near junctions
    """

    filter_type: Literal["near"] = "near"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    inner_filters: list[InnerFilter] = Field(
        default_factory=list,
        description="Filters that nearby objects must pass (all must match)",
    )
    radius: int = Field(default=1, description="Chebyshev distance (square radius) to check")


AnyFilter = Annotated[
    Union[
        Annotated[VibeFilter, Tag("vibe")],
        Annotated[ResourceFilter, Tag("resource")],
        Annotated[AlignmentFilter, Tag("alignment")],
        Annotated[TagFilter, Tag("tag")],
        Annotated[ObjectTypeFilter, Tag("object_type")],
        Annotated[CollectiveFilter, Tag("collective")],
        Annotated[NearCollectiveFilter, Tag("near_collective")],
        Annotated[NearFilter, Tag("near")],
    ],
    Discriminator("filter_type"),
]


# ===== Helper Filter Functions =====
# Factory functions for creating common filter configurations


def isAligned() -> AlignmentFilter:
    """Filter: target is aligned to actor (same collective)."""
    return AlignmentFilter(target=AlignmentTarget.TARGET, alignment=AlignmentCondition.SAME_COLLECTIVE)


def hasCollective() -> AlignmentFilter:
    """Filter: target has any collective alignment."""
    return AlignmentFilter(target=AlignmentTarget.TARGET, alignment=AlignmentCondition.ALIGNED)


def isNeutral() -> AlignmentFilter:
    """Filter: target has no alignment (unaligned)."""
    return AlignmentFilter(target=AlignmentTarget.TARGET, alignment=AlignmentCondition.UNALIGNED)


def isNotAligned() -> AlignmentFilter:
    """Filter: target is NOT aligned to actor (unaligned OR different collective)."""
    return AlignmentFilter(target=AlignmentTarget.TARGET, alignment=AlignmentCondition.NOT_SAME_COLLECTIVE)


def isEnemy() -> AlignmentFilter:
    """Filter: target is aligned to a different collective than actor."""
    return AlignmentFilter(target=AlignmentTarget.TARGET, alignment=AlignmentCondition.DIFFERENT_COLLECTIVE)


def ActorHas(resources: dict[str, int]) -> ResourceFilter:
    """Filter: actor has at least the specified resources."""
    return ResourceFilter(target=HandlerTarget.ACTOR, resources=resources)


def TargetHas(resources: dict[str, int]) -> ResourceFilter:
    """Filter: target has at least the specified resources."""
    return ResourceFilter(target=HandlerTarget.TARGET, resources=resources)


def ActorCollectiveHas(resources: dict[str, int]) -> ResourceFilter:
    """Filter: actor's collective has at least the specified resources."""
    return ResourceFilter(target=HandlerTarget.ACTOR_COLLECTIVE, resources=resources)


def TargetCollectiveHas(resources: dict[str, int]) -> ResourceFilter:
    """Filter: target's collective has at least the specified resources."""
    return ResourceFilter(target=HandlerTarget.TARGET_COLLECTIVE, resources=resources)


# Helper for TagFilter
def hasTag(name: str, value: str) -> TagFilter:
    """Filter: target has a tag with the specified name:value pair."""
    return TagFilter(name=name, value=value)


# Helper for ObjectTypeFilter
def HasTag(tag: str) -> ObjectTypeFilter:
    """Filter: target has the specified tag (for events).

    Args:
        tag: Full tag in name:value format (e.g., "type:assembler")

    Example:
        HasTag("type:wall")  # only affects wall objects
        HasTag("target_wall")  # matches tag "target_wall"
    """
    return ObjectTypeFilter(tag=tag)


# Helper for CollectiveFilter
def BelongsToCollective(collective: str) -> CollectiveFilter:
    """Filter: target belongs to the specified collective.

    Args:
        collective: Name of the collective

    Example:
        BelongsToCollective("cogs")  # only affects cogs-aligned objects
    """
    return CollectiveFilter(collective=collective)


# Helper for NearCollectiveFilter
def NearCollective(collective: str, radius: int = 1) -> NearCollectiveFilter:
    """Filter: target is near objects of the specified collective.

    Args:
        collective: Name of the collective to check proximity to
        radius: Chebyshev distance (default 1)

    Example:
        NearCollective("cogs", radius=2)  # near cogs objects within 2 tiles
    """
    return NearCollectiveFilter(collective=collective, radius=radius)


def isA(type_value: str) -> TagFilter:
    """Filter: target has a type tag with the specified value."""
    return TagFilter(name="type", value=type_value)


def isAlignedTo(collective: str) -> TagFilter:
    """Filter: target is aligned to (belongs to) the specified collective."""
    return TagFilter(name="collective", value=collective)


# Helper for NearFilter
def isNear(inner_filter: InnerFilter, radius: int = 1) -> NearFilter:
    """Filter: target is within radius of an object matching the inner filter.

    This is useful for proximity-based mechanics. The filter passes if:
    - Target is within radius tiles of an object that passes the inner filter

    Examples:
        isNear(isAlignedTo("clips"), radius=2)  # Near clips-aligned objects
        isNear(isA("junction"), radius=3)  # Near junctions

    Args:
        inner_filter: Filter that nearby objects must pass
        radius: Chebyshev distance (square radius) to check
    """
    return NearFilter(inner_filters=[inner_filter], radius=radius)


# Re-export all filter-related types
__all__ = [
    # Enums
    "HandlerTarget",
    "AlignmentTarget",
    "AlignmentCondition",
    # Filter classes
    "Filter",
    "VibeFilter",
    "ResourceFilter",
    "AlignmentFilter",
    "TagFilter",
    "ObjectTypeFilter",
    "CollectiveFilter",
    "NearCollectiveFilter",
    "NearFilter",
    "InnerFilter",
    "AnyFilter",
    # Filter helpers
    "isAligned",
    "hasCollective",
    "isNeutral",
    "isNotAligned",
    "isEnemy",
    "ActorHas",
    "TargetHas",
    "ActorCollectiveHas",
    "TargetCollectiveHas",
    "hasTag",
    "HasTag",
    "BelongsToCollective",
    "NearCollective",
    "isA",
    "isAlignedTo",
    "isNear",
]
