#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_CONFIG_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_CONFIG_HPP_

#include <string>
#include <variant>
#include <vector>

#include "core/types.hpp"

namespace mettagrid {

// Entity reference for resolving actor/target in filters and mutations
enum class EntityRef {
  actor,             // The object performing the action (or source for AOE)
  target,            // The object being affected
  actor_collective,  // The collective of the actor
  target_collective  // The collective of the target
};

// Alignment conditions for AlignmentFilter
enum class AlignmentCondition {
  aligned,              // Actor and target are both aligned (have collectives)
  unaligned,            // Either actor or target has no collective
  same_collective,      // Actor and target belong to same collective
  different_collective  // Actor and target belong to different collectives
};

// Align-to options for AlignmentMutation
enum class AlignTo {
  actor_collective,  // Align target to actor's collective
  none               // Remove target's collective alignment
};

// Handler types
enum class HandlerType {
  on_use,     // Triggered when agent uses/activates the object
  on_update,  // Triggered after mutations are applied to this object
  aoe         // Triggered per-tick for objects within radius
};

// ============================================================================
// Filter Configs
// ============================================================================

struct VibeFilterConfig {
  EntityRef entity = EntityRef::target;
  ObservationType vibe_id = 0;  // The vibe ID to match (index into vibe_names)
};

struct ResourceFilterConfig {
  EntityRef entity = EntityRef::target;
  InventoryItem resource_id = 0;
  InventoryQuantity min_amount = 1;
};

struct AlignmentFilterConfig {
  EntityRef entity = EntityRef::target;  // Which entity to check (actor or target)
  AlignmentCondition condition = AlignmentCondition::same_collective;
};

struct TagFilterConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = 0;  // Single tag ID that must be present on the object (from name:value format)
};

struct ObjectTypeFilterConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = 0;  // Single tag ID that must be present on the object
};

struct CollectiveFilterConfig {
  EntityRef entity = EntityRef::target;
  int collective_id = -1;  // ID (index) of the collective the object must belong to (-1 = unset)
};

struct NearCollectiveFilterConfig {
  EntityRef entity = EntityRef::target;
  std::string collective;  // Collective to check proximity to
  int range = 1;           // Range (chebyshev distance) to check
};

// Forward declaration for recursive filter config
struct NearFilterConfig;

// Inner filter config - non-recursive filters that can be used inside NearFilter
using InnerFilterConfig = std::
    variant<VibeFilterConfig, ResourceFilterConfig, AlignmentFilterConfig, TagFilterConfig, CollectiveFilterConfig>;

struct NearFilterConfig {
  EntityRef entity = EntityRef::target;
  int target_tag = 0;                            // Tag ID to select nearby candidates from TagIndex
  std::vector<InnerFilterConfig> inner_filters;  // Filters that nearby objects must pass
  int range = 1;                                 // Range (chebyshev distance) to check
};

// Variant type for all filter configs
using FilterConfig = std::variant<VibeFilterConfig,
                                  ResourceFilterConfig,
                                  AlignmentFilterConfig,
                                  TagFilterConfig,
                                  ObjectTypeFilterConfig,
                                  CollectiveFilterConfig,
                                  NearCollectiveFilterConfig,
                                  NearFilterConfig>;

// ============================================================================
// Mutation Configs
// ============================================================================

struct ResourceDeltaMutationConfig {
  EntityRef entity = EntityRef::target;
  InventoryItem resource_id = 0;
  InventoryDelta delta = 0;
};

struct ResourceTransferMutationConfig {
  EntityRef source = EntityRef::actor;
  EntityRef destination = EntityRef::target;
  InventoryItem resource_id = 0;
  InventoryDelta amount = -1;  // -1 means transfer all available
};

struct AlignmentMutationConfig {
  AlignTo align_to = AlignTo::actor_collective;
};

struct FreezeMutationConfig {
  int duration = 1;  // Ticks to freeze
};

struct ClearInventoryMutationConfig {
  EntityRef entity = EntityRef::target;
  // List of resource IDs to clear. If empty, clears all resources.
  std::vector<InventoryItem> resource_ids;
};

struct AttackMutationConfig {
  InventoryItem weapon_resource = 0;
  InventoryItem armor_resource = 0;
  InventoryItem health_resource = 0;
  float damage_multiplier = 1.0f;
};

struct AlignToCollectiveMutationConfig {
  std::string collective_name;  // Name of collective to align to (resolved during config setup)
  int collective_tag_id = -1;   // Tag ID for "collective:X" tag (set during Python config conversion)
};

// Target for stats logging - which stats tracker to log to
enum class StatsTarget {
  game,       // Log to game-level stats tracker
  agent,      // Log to target agent's stats tracker
  collective  // Log to target's collective's stats tracker
};

struct StatsMutationConfig {
  std::string stat_name;                         // Name of the stat to log
  float delta = 1.0f;                            // Delta to add to the stat
  StatsTarget target = StatsTarget::collective;  // Which stats tracker to log to
};

struct AddTagMutationConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = -1;
};

struct RemoveTagMutationConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = -1;
};

// Variant type for all mutation configs
using MutationConfig = std::variant<ResourceDeltaMutationConfig,
                                    ResourceTransferMutationConfig,
                                    AlignmentMutationConfig,
                                    AlignToCollectiveMutationConfig,
                                    StatsMutationConfig,
                                    FreezeMutationConfig,
                                    ClearInventoryMutationConfig,
                                    AttackMutationConfig,
                                    AddTagMutationConfig,
                                    RemoveTagMutationConfig>;

// ============================================================================
// Handler Config
// ============================================================================

struct HandlerConfig {
  std::string name;
  std::vector<FilterConfig> filters;      // All must pass for handler to trigger
  std::vector<MutationConfig> mutations;  // Applied sequentially if filters pass

  // AOE-specific fields (only used for aoe handlers)
  int range = 0;  // L-infinity (Chebyshev) distance for AOE

  HandlerConfig() = default;
  explicit HandlerConfig(const std::string& handler_name) : name(handler_name) {}
};

// ============================================================================
// AOE Config - Area of Effect handlers
// ============================================================================

struct AOEConfig {
  int target_tag = 0;                     // Tag ID to select targets from TagIndex
  int range = 1;                          // L-infinity (Chebyshev) distance
  bool mobile = false;                    // If true, re-evaluate position each tick
  bool effect_self = false;               // If false, source is excluded from its own effect
  std::vector<FilterConfig> filters;      // All must pass for AOE to affect target
  std::vector<MutationConfig> mutations;  // Applied to targets within range

  AOEConfig() = default;
};

// ============================================================================
// Event Config - Timestep-based events
// ============================================================================

struct EventConfig {
  std::string name;                       // Unique name for this event
  int target_tag = 0;                     // Tag ID to select targets from TagIndex
  std::vector<int> timesteps;             // Timesteps when this event fires
  std::vector<FilterConfig> filters;      // All must pass for event to affect object
  std::vector<MutationConfig> mutations;  // Applied to matching objects
  int max_targets = 0;                    // Maximum targets to apply to (0 = unlimited)

  EventConfig() = default;
  explicit EventConfig(const std::string& event_name) : name(event_name) {}
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_HANDLER_CONFIG_HPP_
