"""Shared mutation conversion utilities for Python-to-C++ config conversion."""

from mettagrid.config.mutation_config import (
    AddTagMutation,
    AlignmentEntityTarget,
    AlignmentMutation,
    AlignTo,
    AlignToCollectiveMutation,
    ClearInventoryMutation,
    EntityTarget,
    FreezeMutation,
    RemoveTagMutation,
    ResourceDeltaMutation,
    ResourceTransferMutation,
    StatsMutation,
    StatsTarget,
)
from mettagrid.mettagrid_c import AddTagMutationConfig as CppAddTagMutationConfig
from mettagrid.mettagrid_c import AlignmentMutationConfig as CppAlignmentMutationConfig
from mettagrid.mettagrid_c import AlignTo as CppAlignTo
from mettagrid.mettagrid_c import AlignToCollectiveMutationConfig as CppAlignToCollectiveMutationConfig
from mettagrid.mettagrid_c import ClearInventoryMutationConfig as CppClearInventoryMutationConfig
from mettagrid.mettagrid_c import EntityRef as CppEntityRef
from mettagrid.mettagrid_c import FreezeMutationConfig as CppFreezeMutationConfig
from mettagrid.mettagrid_c import RemoveTagMutationConfig as CppRemoveTagMutationConfig
from mettagrid.mettagrid_c import ResourceDeltaMutationConfig as CppResourceDeltaMutationConfig
from mettagrid.mettagrid_c import ResourceTransferMutationConfig as CppResourceTransferMutationConfig
from mettagrid.mettagrid_c import StatsMutationConfig as CppStatsMutationConfig
from mettagrid.mettagrid_c import StatsTarget as CppStatsTarget

# Mapping from Python EntityTarget enum to C++ EntityRef enum
_ENTITY_TARGET_TO_CPP: dict[EntityTarget, CppEntityRef] = {
    EntityTarget.ACTOR: CppEntityRef.actor,
    EntityTarget.TARGET: CppEntityRef.target,
    EntityTarget.ACTOR_COLLECTIVE: CppEntityRef.actor_collective,
    EntityTarget.TARGET_COLLECTIVE: CppEntityRef.target_collective,
}

# Mapping from Python AlignTo enum to C++ AlignTo enum
_ALIGN_TO_CPP: dict[AlignTo, CppAlignTo] = {
    AlignTo.ACTOR_COLLECTIVE: CppAlignTo.actor_collective,
    AlignTo.NONE: CppAlignTo.none,
}

# Mapping from Python StatsTarget enum to C++ StatsTarget enum
_STATS_TARGET_TO_CPP: dict[StatsTarget, CppStatsTarget] = {
    StatsTarget.GAME: CppStatsTarget.game,
    StatsTarget.AGENT: CppStatsTarget.agent,
    StatsTarget.COLLECTIVE: CppStatsTarget.collective,
}

# Mapping from Python AlignmentEntityTarget enum to C++ EntityRef enum (actor/target only)
_ALIGNMENT_ENTITY_TARGET_TO_CPP: dict[AlignmentEntityTarget, CppEntityRef] = {
    AlignmentEntityTarget.ACTOR: CppEntityRef.actor,
    AlignmentEntityTarget.TARGET: CppEntityRef.target,
}


def convert_entity_ref(target: EntityTarget) -> CppEntityRef:
    """Convert Python EntityTarget enum to C++ EntityRef enum.

    Args:
        target: EntityTarget enum value

    Returns:
        Corresponding C++ EntityRef enum value
    """
    return _ENTITY_TARGET_TO_CPP.get(target, CppEntityRef.target)


def convert_align_to(align_to: AlignTo) -> CppAlignTo:
    """Convert Python AlignTo enum to C++ AlignTo enum.

    Args:
        align_to: AlignTo enum value

    Returns:
        Corresponding C++ AlignTo enum value
    """
    return _ALIGN_TO_CPP.get(align_to, CppAlignTo.none)


def convert_stats_target(target: StatsTarget) -> CppStatsTarget:
    """Convert Python StatsTarget enum to C++ StatsTarget enum.

    Args:
        target: StatsTarget enum value

    Returns:
        Corresponding C++ StatsTarget enum value
    """
    return _STATS_TARGET_TO_CPP.get(target, CppStatsTarget.collective)


def convert_mutations(
    mutations: list,
    target_obj,
    resource_name_to_id: dict[str, int],
    limit_name_to_resource_ids: dict[str, list[int]],
    context: str = "",
    tag_name_to_id: dict[str, int] | None = None,
) -> None:
    """Convert Python mutations and add them to a C++ config object.

    Args:
        mutations: List of Python mutation configs (AnyMutation)
        target_obj: C++ config object with add_*_mutation methods (e.g., CppHandlerConfig)
        resource_name_to_id: Dict mapping resource names to IDs
        limit_name_to_resource_ids: Dict mapping limit names to lists of resource IDs
        context: Description for error messages (e.g., "handler 'foo'")
        tag_name_to_id: Dict mapping tag names to IDs (optional, needed for tag mutations)
    """
    if tag_name_to_id is None:
        tag_name_to_id = {}
    for mutation in mutations:
        if isinstance(mutation, ResourceDeltaMutation):
            # Resource delta mutation can have multiple deltas - add one mutation per resource
            for resource_name, delta in mutation.deltas.items():
                if resource_name in resource_name_to_id:
                    cpp_mutation = CppResourceDeltaMutationConfig()
                    cpp_mutation.entity = convert_entity_ref(mutation.target)
                    cpp_mutation.resource_id = resource_name_to_id[resource_name]
                    cpp_mutation.delta = delta
                    target_obj.add_resource_delta_mutation(cpp_mutation)

        elif isinstance(mutation, ResourceTransferMutation):
            # Resource transfer mutation can have multiple resources - add one mutation per resource
            for resource_name, amount in mutation.resources.items():
                if resource_name in resource_name_to_id:
                    cpp_mutation = CppResourceTransferMutationConfig()
                    cpp_mutation.source = convert_entity_ref(mutation.from_target)
                    cpp_mutation.destination = convert_entity_ref(mutation.to_target)
                    cpp_mutation.resource_id = resource_name_to_id[resource_name]
                    cpp_mutation.amount = amount
                    target_obj.add_resource_transfer_mutation(cpp_mutation)

        elif isinstance(mutation, AlignmentMutation):
            cpp_mutation = CppAlignmentMutationConfig()
            cpp_mutation.align_to = convert_align_to(mutation.align_to)
            target_obj.add_alignment_mutation(cpp_mutation)

        elif isinstance(mutation, FreezeMutation):
            cpp_mutation = CppFreezeMutationConfig()
            cpp_mutation.duration = mutation.duration
            target_obj.add_freeze_mutation(cpp_mutation)

        elif isinstance(mutation, ClearInventoryMutation):
            cpp_mutation = CppClearInventoryMutationConfig()
            cpp_mutation.entity = convert_entity_ref(mutation.target)
            limit_name = mutation.limit_name
            if limit_name not in limit_name_to_resource_ids:
                ctx_msg = f" in {context}" if context else ""
                raise ValueError(
                    f"ClearInventoryMutation{ctx_msg} references unknown limit_name '{limit_name}'. "
                    f"Available limits: {list(limit_name_to_resource_ids.keys())}"
                )
            cpp_mutation.resource_ids = limit_name_to_resource_ids[limit_name]
            target_obj.add_clear_inventory_mutation(cpp_mutation)

        elif isinstance(mutation, AlignToCollectiveMutation):
            cpp_mutation = CppAlignToCollectiveMutationConfig()
            cpp_mutation.collective_name = mutation.collective
            # Set the tag ID so the mutation can add the collective tag to the object
            if tag_name_to_id is not None:
                collective_tag_name = f"collective:{mutation.collective}"
                if collective_tag_name in tag_name_to_id:
                    cpp_mutation.collective_tag_id = tag_name_to_id[collective_tag_name]
            target_obj.add_align_to_collective_mutation(cpp_mutation)

        elif isinstance(mutation, StatsMutation):
            cpp_mutation = CppStatsMutationConfig()
            cpp_mutation.stat_name = mutation.stat
            cpp_mutation.delta = float(mutation.delta)
            cpp_mutation.target = convert_stats_target(mutation.target)
            target_obj.add_stats_mutation(cpp_mutation)

        elif isinstance(mutation, AddTagMutation):
            cpp_mutation = CppAddTagMutationConfig()
            cpp_mutation.entity = _ALIGNMENT_ENTITY_TARGET_TO_CPP.get(mutation.target, CppEntityRef.target)
            tag_name = mutation.tag
            if tag_name not in tag_name_to_id:
                ctx_msg = f" in {context}" if context else ""
                raise ValueError(
                    f"AddTagMutation{ctx_msg} references unknown tag '{tag_name}'. "
                    f"Available tags: {list(tag_name_to_id.keys())}"
                )
            cpp_mutation.tag_id = tag_name_to_id[tag_name]
            target_obj.add_add_tag_mutation(cpp_mutation)

        elif isinstance(mutation, RemoveTagMutation):
            cpp_mutation = CppRemoveTagMutationConfig()
            cpp_mutation.entity = _ALIGNMENT_ENTITY_TARGET_TO_CPP.get(mutation.target, CppEntityRef.target)
            tag_name = mutation.tag
            if tag_name not in tag_name_to_id:
                ctx_msg = f" in {context}" if context else ""
                raise ValueError(
                    f"RemoveTagMutation{ctx_msg} references unknown tag '{tag_name}'. "
                    f"Available tags: {list(tag_name_to_id.keys())}"
                )
            cpp_mutation.tag_id = tag_name_to_id[tag_name]
            target_obj.add_remove_tag_mutation(cpp_mutation)
