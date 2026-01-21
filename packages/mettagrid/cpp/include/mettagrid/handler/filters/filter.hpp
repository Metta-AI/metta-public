#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_

#include "core/grid_object.hpp"
#include "handler/handler_config.hpp"
#include "handler/handler_context.hpp"
#include "objects/collective.hpp"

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
 *
 * For `aligned` and `unaligned` conditions, checks the entity specified in config.entity.
 * For `same_collective` and `different_collective`, compares actor and target collectives.
 */
class AlignmentFilter : public Filter {
public:
  explicit AlignmentFilter(const AlignmentFilterConfig& config) : _config(config) {}

  bool passes(const HandlerContext& ctx) const override {
    Collective* actor_coll = ctx.actor_collective();
    Collective* target_coll = ctx.target_collective();

    // Get the collective to check based on entity reference
    Collective* entity_coll = (_config.entity == EntityRef::actor) ? actor_coll : target_coll;

    switch (_config.condition) {
      case AlignmentCondition::aligned:
        // Check if the specified entity has a collective
        return entity_coll != nullptr;

      case AlignmentCondition::unaligned:
        // Check if the specified entity has no collective
        return entity_coll == nullptr;

      case AlignmentCondition::same_collective:
        // Both must have collectives and they must be the same
        return actor_coll != nullptr && actor_coll == target_coll;

      case AlignmentCondition::different_collective:
        // Both must have collectives and they must be different
        return actor_coll != nullptr && target_coll != nullptr && actor_coll != target_coll;

      case AlignmentCondition::not_same_collective:
        // Target is not in same collective as actor (unaligned OR different collective)
        // True if: target has no collective, OR target has different collective than actor
        return target_coll == nullptr || (actor_coll != nullptr && actor_coll != target_coll);

      default:
        return false;
    }
  }

private:
  AlignmentFilterConfig _config;
};

/**
 * TagFilter: Check if entity has a specific tag (from name:value format)
 * Used by handlers to filter by tag.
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

    // Check if entity has the required tag
    for (int entity_tag : grid_obj->tag_ids) {
      if (entity_tag == _config.tag_id) {
        return true;
      }
    }

    return false;
  }

  // Accessor for EventScheduler pre-filtering
  int tag_id() const {
    return _config.tag_id;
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

  // Accessor for EventScheduler pre-filtering
  int tag_id() const {
    return _config.tag_id;
  }

private:
  ObjectTypeFilterConfig _config;
};

/**
 * CollectiveFilter: Check if entity belongs to a specific collective
 * Checks the entity's collective ID against the config's collective_id.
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

    // Get the object's collective
    Collective* obj_collective = grid_obj->getCollective();
    if (obj_collective == nullptr) {
      // Object has no collective - doesn't match any specific collective
      return false;
    }

    // Check if collective ID matches
    return obj_collective->id == _config.collective_id;
  }

private:
  CollectiveFilterConfig _config;
};

/**
 * NearFilter: Check if entity is near an object matching inner filters.
 * Passes if target is within radius of an object that passes ALL inner filters.
 * Uses TagIndex to find candidate objects by target_tag, then checks distance and filters.
 */
class NearFilter : public Filter {
public:
  explicit NearFilter(const NearFilterConfig& config) : _config(config) {}

  // Set the inner filters (converted from config during setup)
  void set_inner_filters(std::vector<std::unique_ptr<Filter>> filters) {
    _inner_filters = std::move(filters);
  }

  bool passes(const HandlerContext& ctx) const override {
    // Get GridObject to check proximity
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    // Need TagIndex to find nearby objects
    if (ctx.tag_index == nullptr) {
      return false;
    }

    // Get all objects with the target tag
    const auto& candidates = ctx.tag_index->get_objects_with_tag(_config.target_tag);

    // Check if any candidate is within range and passes all inner filters
    for (const auto* candidate : candidates) {
      if (candidate == nullptr || candidate == grid_obj) {
        continue;  // Skip null and self
      }

      // Calculate Chebyshev distance (L-infinity norm)
      // Note: GridCoord is unsigned, handle subtraction carefully
      int dr = (grid_obj->location.r > candidate->location.r)
                   ? static_cast<int>(grid_obj->location.r - candidate->location.r)
                   : static_cast<int>(candidate->location.r - grid_obj->location.r);
      int dc = (grid_obj->location.c > candidate->location.c)
                   ? static_cast<int>(grid_obj->location.c - candidate->location.c)
                   : static_cast<int>(candidate->location.c - grid_obj->location.c);
      int distance = (dr > dc) ? dr : dc;

      if (distance > _config.range) {
        continue;  // Not within range
      }

      // Check if candidate passes all inner filters
      // Create a temporary context with candidate as target for inner filter checks
      HandlerContext inner_ctx(
          ctx.actor, const_cast<GridObject*>(candidate), ctx.skip_on_update_trigger, ctx.game_stats, ctx.tag_index);

      bool passes_all = true;
      for (const auto& inner_filter : _inner_filters) {
        if (!inner_filter->passes(inner_ctx)) {
          passes_all = false;
          break;
        }
      }

      if (passes_all) {
        return true;  // Found a nearby object that passes all filters
      }
    }

    return false;
  }

private:
  NearFilterConfig _config;
  std::vector<std::unique_ptr<Filter>> _inner_filters;
};
}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_FILTER_HPP_
