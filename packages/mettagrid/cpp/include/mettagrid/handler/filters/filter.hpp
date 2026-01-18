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
 * Used by events to select objects by their collective membership.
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

    // Get the entity's collective
    Collective* coll = grid_obj->getCollective();
    if (coll == nullptr) {
      return false;
    }

    // Check if the collective ID matches
    return coll->id == _config.collective_id;
  }

private:
  CollectiveFilterConfig _config;
};

/**
 * NearCollectiveFilter: Check if entity is NOT aligned to a collective but near it
 * Passes if target is NOT aligned to the specified collective AND is within radius
 * of an object that IS aligned to that collective.
 * This is useful for "expansion" mechanics where a collective absorbs nearby neutral/enemy objects.
 */
class NearCollectiveFilter : public Filter {
public:
  // Callback type for checking if within radius of a collective
  // Takes: GridObject* target, collective name, radius
  // Returns: true if target is within radius of any object aligned to that collective
  using NearCallback = std::function<bool(GridObject*, const std::string&, int)>;

  explicit NearCollectiveFilter(const NearCollectiveFilterConfig& config) : _config(config) {}

  // Set the callback for checking proximity (called during filter setup)
  void set_near_callback(NearCallback callback) { _is_near_collective = std::move(callback); }

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to access collective
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    // Check if target is NOT aligned to the specified collective
    Collective* coll = grid_obj->getCollective();
    if (coll != nullptr && coll->name == _config.collective) {
      // Target is aligned to this collective, so filter fails
      return false;
    }

    // Check if target is within radius of the collective
    if (_is_near_collective) {
      return _is_near_collective(grid_obj, _config.collective, _config.radius);
    }

    // If no near callback is set, filter fails
    return false;
  }

private:
  NearCollectiveFilterConfig _config;
  NearCallback _is_near_collective = nullptr;
};
}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_
