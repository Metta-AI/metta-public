"""Mutation configuration classes and helper functions.

Mutations are the effects that handlers apply when triggered.
"""

from __future__ import annotations

from enum import StrEnum, auto
from typing import Annotated, Literal, Union

from pydantic import Discriminator, Field, Tag

from mettagrid.base_config import Config


class EntityTarget(StrEnum):
    """Target entity for mutation operations."""

    ACTOR = auto()
    TARGET = auto()
    ACTOR_COLLECTIVE = auto()
    TARGET_COLLECTIVE = auto()


class AlignmentEntityTarget(StrEnum):
    """Target entity for alignment/freeze operations (subset of EntityTarget)."""

    ACTOR = auto()
    TARGET = auto()


class AlignTo(StrEnum):
    """Alignment target options for AlignmentMutation."""

    ACTOR_COLLECTIVE = auto()  # align to actor's collective
    NONE = auto()  # remove alignment


class StatsTarget(StrEnum):
    """Target for stats logging - which stats tracker to log to."""

    GAME = auto()  # log to game-level stats tracker
    AGENT = auto()  # log to target agent's stats tracker
    COLLECTIVE = auto()  # log to target's collective's stats tracker


class Mutation(Config):
    """Base class for handler mutations."""

    pass


class ResourceDeltaMutation(Mutation):
    """Apply resource deltas to a target entity."""

    mutation_type: Literal["resource_delta"] = "resource_delta"
    target: EntityTarget = Field(description="Entity to apply deltas to")
    deltas: dict[str, int] = Field(
        default_factory=dict,
        description="Resource changes (positive = gain, negative = lose)",
    )


class ResourceTransferMutation(Mutation):
    """Transfer resources from one entity to another."""

    mutation_type: Literal["resource_transfer"] = "resource_transfer"
    from_target: EntityTarget = Field(description="Entity to take resources from")
    to_target: EntityTarget = Field(description="Entity to give resources to")
    resources: dict[str, int] = Field(
        default_factory=dict,
        description="Resources to transfer (amount, -1 = all available)",
    )


class AlignmentMutation(Mutation):
    """Update the collective alignment of a target."""

    mutation_type: Literal["alignment"] = "alignment"
    target: Literal["target"] = Field(
        default="target",
        description="Entity to align (only 'target' supported)",
    )
    align_to: AlignTo = Field(
        description="What to align the target to",
    )


class FreezeMutation(Mutation):
    """Freeze an entity for a duration."""

    mutation_type: Literal["freeze"] = "freeze"
    target: AlignmentEntityTarget = Field(description="Entity to freeze (actor or target)")
    duration: int = Field(description="Freeze duration in ticks")


class ClearInventoryMutation(Mutation):
    """Clear all resources in a limit group from inventory (set to 0)."""

    mutation_type: Literal["clear_inventory"] = "clear_inventory"
    target: EntityTarget = Field(description="Entity to clear inventory from")
    limit_name: str = Field(description="Name of the resource limit group to clear (e.g., 'gear')")


class AlignToCollectiveMutation(Mutation):
    """Align target to a specific collective by name.

    Unlike AlignmentMutation (which aligns to actor's collective), this allows
    direct alignment to any named collective. This is useful for events that
    don't have an actor context.

    Example:
        AlignToCollectiveMutation(collective="cogs")  # align target to "cogs" collective
    """

    mutation_type: Literal["align_to_collective"] = "align_to_collective"
    target: Literal["target"] = Field(
        default="target",
        description="Entity to align (only 'target' supported)",
    )
    collective: str = Field(description="Name of collective to align target to")


class StatsMutation(Mutation):
    """Log a stat with a specified delta.

    This mutation records a stat value that can be tracked in metrics.
    Useful for events to track when they fire or record custom metrics.

    The target field specifies which stats tracker to log to:
    - GAME: global game-level stats (accessible via game stats API)
    - AGENT: the target agent's individual stats tracker
    - COLLECTIVE: the target's collective's stats tracker

    Example:
        StatsMutation(stat="event.boundary_crossed", delta=1, target=StatsTarget.COLLECTIVE)
    """

    mutation_type: Literal["stats"] = "stats"
    stat: str = Field(description="Name of the stat to log")
    delta: int = Field(default=1, description="Delta to add to the stat")
    target: StatsTarget = Field(
        default=StatsTarget.COLLECTIVE,
        description="Which stats tracker to log to (game, agent, or collective)",
    )


class AddTagMutation(Mutation):
    """Add a tag to an entity.

    This mutation adds a tag to the target entity and automatically updates
    the TagIndex for efficient tag-based queries.

    Example:
        AddTagMutation(tag="converted", target=AlignmentEntityTarget.TARGET)
    """

    mutation_type: Literal["add_tag"] = "add_tag"
    target: AlignmentEntityTarget = Field(
        default=AlignmentEntityTarget.TARGET,
        description="Entity to add tag to (actor or target)",
    )
    tag: str = Field(description="Tag name to add")


class RemoveTagMutation(Mutation):
    """Remove a tag from an entity.

    This mutation removes a tag from the target entity and automatically updates
    the TagIndex for efficient tag-based queries.

    Example:
        RemoveTagMutation(tag="infected", target=AlignmentEntityTarget.TARGET)
    """

    mutation_type: Literal["remove_tag"] = "remove_tag"
    target: AlignmentEntityTarget = Field(
        default=AlignmentEntityTarget.TARGET,
        description="Entity to remove tag from (actor or target)",
    )
    tag: str = Field(description="Tag name to remove")


class AttackMutation(Mutation):
    """Combat mutation with weapon/armor/defense mechanics.

    Defense calculation:
    - weapon_power = sum(attacker_inventory[item] * weapon_weight)
    - armor_power = sum(target_inventory[item] * armor_weight) + vibe_bonus if vibing
    - damage_bonus = max(weapon_power - armor_power, 0)
    - cost_to_defend = defense_resources + damage_bonus

    If target can defend, defense resources are consumed and attack is blocked.
    Otherwise, on_success mutations are applied.
    """

    mutation_type: Literal["attack"] = "attack"
    defense_resources: dict[str, int] = Field(
        default_factory=dict,
        description="Resources target needs to block the attack",
    )
    armor_resources: dict[str, int] = Field(
        default_factory=dict,
        description="Target resources that reduce damage (resource -> weight)",
    )
    weapon_resources: dict[str, int] = Field(
        default_factory=dict,
        description="Attacker resources that increase damage (resource -> weight)",
    )
    vibe_bonus: dict[str, int] = Field(
        default_factory=dict,
        description="Per-vibe armor bonus when vibing a matching resource",
    )
    on_success: list["AnyMutation"] = Field(
        default_factory=list,
        description="Mutations to apply when attack succeeds",
    )


AnyMutation = Annotated[
    Union[
        Annotated[ResourceDeltaMutation, Tag("resource_delta")],
        Annotated[ResourceTransferMutation, Tag("resource_transfer")],
        Annotated[AlignmentMutation, Tag("alignment")],
        Annotated[AlignToCollectiveMutation, Tag("align_to_collective")],
        Annotated[StatsMutation, Tag("stats")],
        Annotated[FreezeMutation, Tag("freeze")],
        Annotated[ClearInventoryMutation, Tag("clear_inventory")],
        Annotated[AddTagMutation, Tag("add_tag")],
        Annotated[RemoveTagMutation, Tag("remove_tag")],
        Annotated[AttackMutation, Tag("attack")],
    ],
    Discriminator("mutation_type"),
]

# Update forward references
AttackMutation.model_rebuild()


# ===== Helper Mutation Functions =====
# Factory functions for creating common mutation configurations


def Align() -> AlignmentMutation:
    """Mutation: align target to actor's collective."""
    return AlignmentMutation(target="target", align_to=AlignTo.ACTOR_COLLECTIVE)


def RemoveAlignment() -> AlignmentMutation:
    """Mutation: remove target's alignment (set collective to none)."""
    return AlignmentMutation(target="target", align_to=AlignTo.NONE)


def Withdraw(resources: dict[str, int]) -> ResourceTransferMutation:
    """Mutation: transfer resources from target to actor.

    Args:
        resources: Map of resource name to amount. Use -1 for "all available".
    """
    return ResourceTransferMutation(from_target=EntityTarget.TARGET, to_target=EntityTarget.ACTOR, resources=resources)


def Deposit(resources: dict[str, int]) -> ResourceTransferMutation:
    """Mutation: transfer resources from actor to target.

    Args:
        resources: Map of resource name to amount. Use -1 for "all available".
    """
    return ResourceTransferMutation(from_target=EntityTarget.ACTOR, to_target=EntityTarget.TARGET, resources=resources)


def CollectiveDeposit(resources: dict[str, int]) -> ResourceTransferMutation:
    """Mutation: transfer resources from actor to actor's collective.

    Args:
        resources: Map of resource name to amount. Use -1 for "all available".
    """
    return ResourceTransferMutation(
        from_target=EntityTarget.ACTOR, to_target=EntityTarget.ACTOR_COLLECTIVE, resources=resources
    )


def CollectiveWithdraw(resources: dict[str, int]) -> ResourceTransferMutation:
    """Mutation: transfer resources from actor's collective to actor.

    Args:
        resources: Map of resource name to amount. Use -1 for "all available".
    """
    return ResourceTransferMutation(
        from_target=EntityTarget.ACTOR_COLLECTIVE, to_target=EntityTarget.ACTOR, resources=resources
    )


def UpdateTarget(deltas: dict[str, int]) -> ResourceDeltaMutation:
    """Mutation: apply resource deltas to target.

    Args:
        deltas: Map of resource name to delta (positive = gain, negative = lose).
    """
    return ResourceDeltaMutation(target=EntityTarget.TARGET, deltas=deltas)


def UpdateActor(deltas: dict[str, int]) -> ResourceDeltaMutation:
    """Mutation: apply resource deltas to actor.

    Args:
        deltas: Map of resource name to delta (positive = gain, negative = lose).
    """
    return ResourceDeltaMutation(target=EntityTarget.ACTOR, deltas=deltas)


def TargetCollectiveUpdate(deltas: dict[str, int]) -> ResourceDeltaMutation:
    """Mutation: apply resource deltas to target's collective.

    Args:
        deltas: Map of resource name to delta (positive = gain, negative = lose).
    """
    return ResourceDeltaMutation(target=EntityTarget.TARGET_COLLECTIVE, deltas=deltas)


def ActorCollectiveUpdate(deltas: dict[str, int]) -> ResourceDeltaMutation:
    """Mutation: apply resource deltas to actor's collective.

    Args:
        deltas: Map of resource name to delta (positive = gain, negative = lose).
    """
    return ResourceDeltaMutation(target=EntityTarget.ACTOR_COLLECTIVE, deltas=deltas)


def alignTo(collective: str) -> AlignToCollectiveMutation:
    """Mutation: align target to a specific collective by name.

    Args:
        collective: Name of the collective to align target to.
    """
    return AlignToCollectiveMutation(collective=collective)


# Alias for alignTo with capitalized name
def AlignToCollective(collective: str) -> AlignToCollectiveMutation:
    """Mutation: align target to a specific collective by name.

    Args:
        collective: Name of the collective to align target to.
    """
    return AlignToCollectiveMutation(collective=collective)


def LogStat(stat: str, delta: int = 1, target: StatsTarget = StatsTarget.COLLECTIVE) -> StatsMutation:
    """Mutation: log a stat with a specified delta.

    Args:
        stat: Name of the stat to log.
        delta: Delta to add to the stat (default 1).
        target: Which stats tracker to log to (game, agent, or collective). Defaults to COLLECTIVE.
    """
    return StatsMutation(stat=stat, delta=delta, target=target)


def AddTag(tag: str, target: AlignmentEntityTarget = AlignmentEntityTarget.TARGET) -> AddTagMutation:
    """Mutation: add a tag to an entity.

    This mutation adds a tag to the entity and updates the TagIndex for efficient
    tag-based queries.

    Args:
        tag: Tag name to add.
        target: Entity to add tag to (actor or target). Defaults to TARGET.
    """
    return AddTagMutation(tag=tag, target=target)


def RemoveTag(tag: str, target: AlignmentEntityTarget = AlignmentEntityTarget.TARGET) -> RemoveTagMutation:
    """Mutation: remove a tag from an entity.

    This mutation removes a tag from the entity and updates the TagIndex for efficient
    tag-based queries.

    Args:
        tag: Tag name to remove.
        target: Entity to remove tag from (actor or target). Defaults to TARGET.
    """
    return RemoveTagMutation(tag=tag, target=target)
