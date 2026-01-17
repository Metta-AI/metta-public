#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_

#include "core/grid_object.hpp"
#include "handler/handler_config.hpp"
#include "handler/handler_context.hpp"

namespace mettagrid {

/**
 * Base interface for handler filters.
 * Filters determine whether a handler should trigger.
 */
class Filter {
public:
  virtual ~Filter() = default;

  // Returns true if the handler passes this filter
  virtual bool passes(const HandlerContext& ctx) const = 0;
};

// ============================================================================
// Filter Implementations
// ============================================================================

/**
 * VibeFilter: Check if entity has a specific vibe
 */
class VibeFilter : public Filter {
public:
  explicit VibeFilter(const VibeFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    // Cast to GridObject to access vibe (GridObject inherits from HasVibe)
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    return grid_obj->vibe == _config.vibe_id;
  }

private:
  VibeFilterConfig _config;
};

/**
 * ResourceFilter: Check if entity has minimum resources
 */
class ResourceFilter : public Filter {
public:
  explicit ResourceFilter(const ResourceFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    HasInventory* entity = ctx.resolve(_config.entity);
    if (entity == nullptr) {
      return false;
    }

    return entity->inventory.amount(_config.resource_id) >= _config.min_amount;
  }

private:
  ResourceFilterConfig _config;
};

/**
 * AlignmentFilter: Check alignment relationships
 */
class AlignmentFilter : public Filter {
public:
  explicit AlignmentFilter(const AlignmentFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    Collective* actor_coll = ctx.actor_collective();
    Collective* target_coll = ctx.target_collective();

    switch (_config.condition) {
      case AlignmentCondition::aligned:
        return actor_coll != nullptr && target_coll != nullptr;

      case AlignmentCondition::unaligned:
        return actor_coll == nullptr || target_coll == nullptr;

      case AlignmentCondition::same_collective:
        return actor_coll != nullptr && actor_coll == target_coll;

      case AlignmentCondition::different_collective:
        return actor_coll != nullptr && target_coll != nullptr && actor_coll != target_coll;

      default:
        return false;
    }
  }

private:
  AlignmentFilterConfig _config;
};

/**
 * TagFilter: Check if entity has required tags
 */
class TagFilter : public Filter {
public:
  explicit TagFilter(const TagFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to access tag_ids
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    // Empty required tags means pass
    if (_config.required_tag_ids.empty()) {
      return true;
    }

    // Check if entity has any of the required tags
    for (int required_tag : _config.required_tag_ids) {
      for (int entity_tag : grid_obj->tag_ids) {
        if (required_tag == entity_tag) {
          return true;
        }
      }
    }

    return false;
  }

private:
  TagFilterConfig _config;
};

/**
 * ObjectTypeFilter: Check if entity has a specific tag
 * Used by events to select objects by their type (tag).
 */
class ObjectTypeFilter : public Filter {
public:
  explicit ObjectTypeFilter(const ObjectTypeFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to access tag_ids
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    // Check if entity has the required tag
    for (int entity_tag : grid_obj->tag_ids) {
      if (entity_tag == _config.tag_id) {
        return true;
      }
    }

    return false;
  }

private:
  ObjectTypeFilterConfig _config;
};

/**
 * CollectiveFilter: Check if entity belongs to a specific collective
 * Used by events to select objects by collective membership.
 */
class CollectiveFilter : public Filter {
public:
  explicit CollectiveFilter(const CollectiveFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to access collective
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    Collective* collective = grid_obj->getCollective();
    if (collective == nullptr) {
      return false;
    }

    return collective->name == _config.collective_name;
  }

private:
  CollectiveFilterConfig _config;
};

/**
 * BoundaryFilter: Check if entity is at boundary between two collectives
 * The filter passes if the target object:
 * - Belongs to collective_a, AND
 * - Is adjacent to an object belonging to collective_b
 *
 * Note: This requires adjacency information to be tracked by the grid system.
 * For now, this is a placeholder that checks collective membership only.
 */
class BoundaryFilter : public Filter {
public:
  explicit BoundaryFilter(const BoundaryFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to access collective
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    Collective* collective = grid_obj->getCollective();
    if (collective == nullptr) {
      return false;
    }

    // First check: target must belong to collective_a
    if (collective->name != _config.collective_a) {
      return false;
    }

    // TODO: Second check - target must be adjacent to collective_b
    // This requires the grid system to track adjacency information.
    // For now, we only check collective_a membership.
    // The adjacency check will be implemented when the grid provides neighbor iteration.

    return true;  // Partial implementation: passes if in collective_a
  }

private:
  BoundaryFilterConfig _config;
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_
