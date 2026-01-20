"""Handler configuration classes and helper functions.

This module provides a data-driven system for configuring handlers on GridObjects.
There are three types of handlers:
  - on_use: Triggered when agent uses/activates an object (context: actor=agent, target=object)
  - on_update: Triggered after mutations are applied (context: actor=null, target=object)
  - aoe: Triggered per-tick for objects within radius (context: actor=source, target=affected)

Handlers consist of filters (conditions that must be met) and mutations (effects that are applied).
"""

from __future__ import annotations

from pydantic import Field

from mettagrid.base_config import Config

# Import filters from filter_config
from mettagrid.config.filter_config import (
    ActorCollectiveHas,
    AlignmentCondition,
    AlignmentFilter,
    AlignmentTarget,
    AnyFilter,
    Filter,
    HandlerTarget,
    ResourceFilter,
    TargetCollectiveHas,
    VibeFilter,
    actorHas,
    isAlignedTo,
    isAlignedToActor,
    isNotAlignedToActor,
    targetHas,
    typeTag,
)

# Import mutations from mutation_config
from mettagrid.config.mutation_config import (
    AlignmentEntityTarget,
    AlignmentMutation,
    AlignTo,
    AnyMutation,
    AttackMutation,
    ClearInventoryMutation,
    EntityTarget,
    FreezeMutation,
    Mutation,
    ResourceDeltaMutation,
    ResourceTransferMutation,
    actorCollectiveUpdate,
    align,
    alignTo,
    collectiveDeposit,
    collectiveWithdraw,
    deposit,
    targetCollectiveUpdate,
    updateActor,
    updateTarget,
    withdraw,
)


class HandlerConfig(Config):
    """Base configuration for handlers with filters and mutations.

    This is the base class for AOEConfig and EventConfig, containing
    the common fields shared by all handler types.
    """

    filters: list[AnyFilter] = Field(
        default_factory=list,
        description="All filters must pass for handler to trigger",
    )
    mutations: list[AnyMutation] = Field(
        default_factory=list,
        description="Mutations applied when handler triggers",
    )


class AOEConfig(HandlerConfig):
    """Configuration for Area of Effect (AOE) handlers.

    AOE handlers apply mutations to targets within range each tick.
    - Fixed AOE (mobile=False): Pre-computed cell registration for static sources.
    - Mobile AOE (mobile=True): Re-evaluated each tick for moving sources.

    In AOE context, "actor" refers to the AOE source object and "target" refers to the affected object.

    Example:
        AOEConfig(
            target_tag=typeTag("agent"),  # Select all agents from TagIndex
            range=3,
            filters=[isNotAlignedToActor()],
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"hp": -10})]
        )
    """

    target_tag: str = Field(
        description="Tag to select targets from TagIndex (use typeTag() helper)",
    )
    range: int = Field(default=1, ge=0, description="Range of effect (L-infinity/Chebyshev distance)")
    mobile: bool = Field(
        default=False,
        description="If True, re-evaluate position each tick (for moving sources). "
        "If False, pre-compute affected cells at registration (for static sources).",
    )
    effect_self: bool = Field(
        default=False,
        description="If False, the AOE source is excluded from its own effect. "
        "If True, the AOE can affect the source object itself.",
    )
    presence_deltas: dict[str, int] = Field(
        default_factory=dict,
        description="Resource deltas applied on enter (+) and exit (-). "
        "Example: {'max_cargo': 2} adds 2 on enter, subtracts 2 on exit.",
    )


# Backwards compatibility alias
class Handler(Config):
    """Configuration for a handler on GridObject.

    Used for all three handler types:
      - on_use: Triggered when agent uses/activates this object
      - on_update: Triggered after mutations are applied to this object
      - aoe: Triggered per-tick for objects within radius

    For on_use handlers, the first handler where all filters pass has its mutations applied.
    For on_update and aoe handlers, all handlers where filters pass have their mutations applied.

    The handler name is provided as the dict key when defining handlers on a GridObject.
    """

    filters: list[AnyFilter] = Field(
        default_factory=list,
        description="All filters must pass for handler to trigger",
    )
    mutations: list[AnyMutation] = Field(
        default_factory=list,
        description="Mutations applied when handler triggers",
    )
    radius: int = Field(
        default=0,
        ge=0,
        description="AOE radius (L-infinity/Chebyshev distance). Only used for aoe handlers.",
    )


# Re-export all handler-related types
__all__ = [
    # Enums
    "HandlerTarget",
    "AlignmentTarget",
    "AlignmentCondition",
    "AlignTo",
    "EntityTarget",
    "AlignmentEntityTarget",
    # Filter classes
    "Filter",
    "VibeFilter",
    "ResourceFilter",
    "AlignmentFilter",
    "AnyFilter",
    # Mutation classes
    "Mutation",
    "ResourceDeltaMutation",
    "ResourceTransferMutation",
    "AlignmentMutation",
    "FreezeMutation",
    "ClearInventoryMutation",
    "AttackMutation",
    "AnyMutation",
    # Config classes
    "HandlerConfig",
    "AOEConfig",
    "Handler",
    # Filter helpers
    "isAlignedToActor",
    "isAlignedTo",
    "isNotAlignedToActor",
    "actorHas",
    "targetHas",
    "ActorCollectiveHas",
    "TargetCollectiveHas",
    "typeTag",
    # Mutation helpers
    "align",
    "alignTo",
    "withdraw",
    "deposit",
    "collectiveDeposit",
    "collectiveWithdraw",
    "updateTarget",
    "updateActor",
    "targetCollectiveUpdate",
    "actorCollectiveUpdate",
]
