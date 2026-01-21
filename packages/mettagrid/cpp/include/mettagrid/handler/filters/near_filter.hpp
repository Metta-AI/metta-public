#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_NEAR_FILTER_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_NEAR_FILTER_HPP_

#include <cstdlib>
#include <memory>
#include <vector>

#include "core/grid_object.hpp"
#include "core/tag_index.hpp"
#include "handler/filters/filter.hpp"
#include "handler/handler_config.hpp"

namespace mettagrid {

/**
 * NearFilter: Check if entity is near an object matching inner filters.
 *
 * Passes if target is within radius of an object that passes ALL inner filters.
 * This is useful for proximity-based mechanics.
 *
 * Example usage:
 *   isNear(isAlignedTo("clips"), radius=2)  # Near objects aligned to clips
 *   isNear(hasTag("type:junction"), radius=3)  # Near junctions
 */
class NearFilter : public Filter {
public:
  explicit NearFilter(const NearFilterConfig& config) : _config(config) {}

  // Set tag index for looking up objects by tag
  void set_tag_index(TagIndex* tag_index) {
    _tag_index = tag_index;
  }

  // Set the inner filters (converted from config during setup)
  void set_inner_filters(std::vector<std::unique_ptr<Filter>> filters) {
    _inner_filters = std::move(filters);
  }

  bool passes(const HandlerContext& ctx) const override {
    // NearFilter requires a tag index and inner_tag_id to function
    if (_tag_index == nullptr || _config.inner_tag_id < 0) {
      return false;
    }

    // Get GridObject to check proximity
    GridObject* grid_obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (grid_obj == nullptr) {
      return false;
    }

    // Find objects with the tag and check if any are within radius AND pass inner filters
    const auto& candidates = _tag_index->get_objects_with_tag(_config.inner_tag_id);
    for (GridObject* candidate : candidates) {
      if (is_within_radius(grid_obj, candidate)) {
        // If no inner filters, proximity alone is sufficient
        if (_inner_filters.empty()) {
          return true;
        }

        // Create context with candidate as target and check all inner filters
        HandlerContext inner_ctx(ctx.actor, candidate, ctx.game_stats, ctx.skip_on_update_trigger);
        bool passes_all_filters = true;
        for (const auto& filter : _inner_filters) {
          if (!filter->passes(inner_ctx)) {
            passes_all_filters = false;
            break;
          }
        }
        if (passes_all_filters) {
          return true;
        }
      }
    }
    return false;
  }

  // Get the radius for this filter
  int radius() const {
    return _config.radius;
  }

private:
  // Check if obj2 is within radius of obj1 (Chebyshev distance)
  bool is_within_radius(GridObject* obj1, GridObject* obj2) const {
    int dr = std::abs(obj1->location.r - obj2->location.r);
    int dc = std::abs(obj1->location.c - obj2->location.c);
    return std::max(dr, dc) <= _config.radius;
  }

  NearFilterConfig _config;
  std::vector<std::unique_ptr<Filter>> _inner_filters;
  TagIndex* _tag_index = nullptr;
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_FILTERS_NEAR_FILTER_HPP_
