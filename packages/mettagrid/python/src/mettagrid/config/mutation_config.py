"""Mutation configuration classes and helper functions.

This module re-exports from mettagrid.config.mutation for backwards compatibility.
"""

# Re-export everything from the mutation subpackage
from mettagrid.config.mutation import (
    AddTagMutation,
    AlignmentEntityTarget,
    AlignmentMutation,
    AlignTo,
    AnyMutation,
    AttackMutation,
    ClearInventoryMutation,
    EntityTarget,
    FreezeMutation,
    Mutation,
    RemoveTagMutation,
    ResourceDeltaMutation,
    ResourceTransferMutation,
    StatsMutation,
    StatsTarget,
    addTag,
    alignTo,
    alignToActor,
    collectiveDeposit,
    collectiveWithdraw,
    deposit,
    logStat,
    removeAlignment,
    removeTag,
    updateActor,
    updateActorCollective,
    updateTarget,
    updateTargetCollective,
    withdraw,
)

__all__ = [
    # Enums
    "EntityTarget",
    "AlignmentEntityTarget",
    "AlignTo",
    "StatsTarget",
    # Mutation classes
    "Mutation",
    "ResourceDeltaMutation",
    "ResourceTransferMutation",
    "AlignmentMutation",
    "FreezeMutation",
    "ClearInventoryMutation",
    "AttackMutation",
    "StatsMutation",
    "AddTagMutation",
    "RemoveTagMutation",
    "AnyMutation",
    # Mutation helpers
    "alignToActor",
    "alignTo",
    "removeAlignment",
    "logStat",
    "addTag",
    "removeTag",
    "withdraw",
    "deposit",
    "collectiveDeposit",
    "collectiveWithdraw",
    "updateTarget",
    "updateActor",
    "updateTargetCollective",
    "updateActorCollective",
]
