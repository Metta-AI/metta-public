#include "core/aoe_tracker.hpp"

#include <algorithm>
#include <cmath>
#include <type_traits>

#include "handler/filters/filter.hpp"
#include "handler/handler_context.hpp"
#include "handler/mutations/mutation.hpp"
#include "objects/has_inventory.hpp"

namespace mettagrid {

// Helper to create a filter from InnerFilterConfig
static std::unique_ptr<Filter> create_inner_filter(const InnerFilterConfig& config) {
  return std::visit(
      [](auto&& cfg) -> std::unique_ptr<Filter> {
        using T = std::decay_t<decltype(cfg)>;
        if constexpr (std::is_same_v<T, VibeFilterConfig>) {
          return std::make_unique<VibeFilter>(cfg);
        } else if constexpr (std::is_same_v<T, ResourceFilterConfig>) {
          return std::make_unique<ResourceFilter>(cfg);
        } else if constexpr (std::is_same_v<T, AlignmentFilterConfig>) {
          return std::make_unique<AlignmentFilter>(cfg);
        } else if constexpr (std::is_same_v<T, TagFilterConfig>) {
          return std::make_unique<TagFilter>(cfg);
        } else {
          return nullptr;
        }
      },
      config);
}

static std::unique_ptr<Filter> create_filter(const FilterConfig& config) {
  return std::visit(
      [](auto&& cfg) -> std::unique_ptr<Filter> {
        using T = std::decay_t<decltype(cfg)>;
        if constexpr (std::is_same_v<T, VibeFilterConfig>) {
          return std::make_unique<VibeFilter>(cfg);
        } else if constexpr (std::is_same_v<T, ResourceFilterConfig>) {
          return std::make_unique<ResourceFilter>(cfg);
        } else if constexpr (std::is_same_v<T, AlignmentFilterConfig>) {
          return std::make_unique<AlignmentFilter>(cfg);
        } else if constexpr (std::is_same_v<T, TagFilterConfig>) {
          return std::make_unique<TagFilter>(cfg);
        } else if constexpr (std::is_same_v<T, NearFilterConfig>) {
          auto filter = std::make_unique<NearFilter>(cfg);
          std::vector<std::unique_ptr<Filter>> inner_filters;
          for (const auto& inner_cfg : cfg.inner_filters) {
            auto inner_filter = create_inner_filter(inner_cfg);
            if (inner_filter) {
              inner_filters.push_back(std::move(inner_filter));
            }
          }
          filter->set_inner_filters(std::move(inner_filters));
          return filter;
        } else {
          return nullptr;
        }
      },
      config);
}

static std::unique_ptr<Mutation> create_mutation(const MutationConfig& config) {
  return std::visit(
      [](auto&& cfg) -> std::unique_ptr<Mutation> {
        using T = std::decay_t<decltype(cfg)>;
        if constexpr (std::is_same_v<T, ResourceDeltaMutationConfig>) {
          return std::make_unique<ResourceDeltaMutation>(cfg);
        } else if constexpr (std::is_same_v<T, ResourceTransferMutationConfig>) {
          return std::make_unique<ResourceTransferMutation>(cfg);
        } else if constexpr (std::is_same_v<T, AlignmentMutationConfig>) {
          return std::make_unique<AlignmentMutation>(cfg);
        } else if constexpr (std::is_same_v<T, FreezeMutationConfig>) {
          return std::make_unique<FreezeMutation>(cfg);
        } else if constexpr (std::is_same_v<T, ClearInventoryMutationConfig>) {
          return std::make_unique<ClearInventoryMutation>(cfg);
        } else if constexpr (std::is_same_v<T, AttackMutationConfig>) {
          return std::make_unique<AttackMutation>(cfg);
        } else if constexpr (std::is_same_v<T, AlignToCollectiveMutationConfig>) {
          return std::make_unique<AlignToCollectiveMutation>(cfg);
        } else if constexpr (std::is_same_v<T, StatsMutationConfig>) {
          return std::make_unique<StatsMutation>(cfg);
        } else {
          return nullptr;
        }
      },
      config);
}

// AOESource implementation

AOESource::AOESource(GridObject* src, const AOEConfig& cfg) : source(src), config(cfg) {
  // Instantiate filters
  for (const auto& filter_cfg : config.filters) {
    filters.push_back(create_filter(filter_cfg));
  }
  // Instantiate mutations
  for (const auto& mutation_cfg : config.mutations) {
    mutations.push_back(create_mutation(mutation_cfg));
  }
}

AOESource::~AOESource() = default;

AOESource::AOESource(AOESource&& other) noexcept
    : source(other.source),
      config(std::move(other.config)),
      filters(std::move(other.filters)),
      mutations(std::move(other.mutations)) {
  other.source = nullptr;
}

AOESource& AOESource::operator=(AOESource&& other) noexcept {
  if (this != &other) {
    source = other.source;
    config = std::move(other.config);
    filters = std::move(other.filters);
    mutations = std::move(other.mutations);
    other.source = nullptr;
  }
  return *this;
}

bool AOESource::try_apply(GridObject* target) {
  // Create context: actor=source, target=affected object
  HandlerContext ctx(source, target);

  // Check all filters
  for (const auto& filter : filters) {
    if (!filter->passes(ctx)) {
      return false;
    }
  }

  // Apply all mutations
  for (const auto& mutation : mutations) {
    mutation->apply(ctx);
  }

  return true;
}

bool AOESource::passes_filters(GridObject* target) const {
  HandlerContext ctx(source, target);
  for (const auto& filter : filters) {
    if (!filter->passes(ctx)) {
      return false;
    }
  }
  return true;
}

void AOESource::apply_presence_deltas(GridObject* target, int multiplier) {
  auto* has_inv = dynamic_cast<HasInventory*>(target);
  if (!has_inv) {
    return;
  }

  for (const auto& [resource_id, delta] : config.presence_deltas) {
    has_inv->inventory.update(resource_id, delta * multiplier);
  }
}

// AOETracker implementation

AOETracker::AOETracker(GridCoord height, GridCoord width) : _height(height), _width(width) {}

void AOETracker::register_source(GridObject& source, const AOEConfig& config) {
  if (config.mobile) {
    register_mobile(source, config);
  } else {
    register_fixed(source, config);
  }
}

void AOETracker::unregister_source(GridObject& source) {
  unregister_fixed(source);
  unregister_mobile(source);
}

void AOETracker::register_fixed(GridObject& source, const AOEConfig& config) {
  auto aoe_source = std::make_shared<AOESource>(&source, config);
  _fixed_sources[&source].push_back(aoe_source);

  const GridLocation& source_loc = source.location;
  int range = config.range;

  // Register at all cells within L-infinity (Chebyshev) distance
  for (int dr = -range; dr <= range; ++dr) {
    int cell_r = static_cast<int>(source_loc.r) + dr;
    if (cell_r < 0 || cell_r >= static_cast<int>(_height)) {
      continue;
    }
    for (int dc = -range; dc <= range; ++dc) {
      int cell_c = static_cast<int>(source_loc.c) + dc;
      if (cell_c < 0 || cell_c >= static_cast<int>(_width)) {
        continue;
      }
      GridLocation cell_loc(static_cast<GridCoord>(cell_r), static_cast<GridCoord>(cell_c));
      _cell_effects[cell_loc].push_back(aoe_source);
    }
  }
}

void AOETracker::register_mobile(GridObject& source, const AOEConfig& config) {
  auto aoe_source = std::make_shared<AOESource>(&source, config);
  _mobile_sources.push_back(aoe_source);
}

void AOETracker::unregister_fixed(GridObject& source) {
  auto sources_it = _fixed_sources.find(&source);
  if (sources_it == _fixed_sources.end()) {
    return;
  }

  // Get the maximum range from all configs for this source
  int max_range = 0;
  for (const auto& aoe_source : sources_it->second) {
    max_range = std::max(max_range, aoe_source->config.range);
  }

  const GridLocation& source_loc = source.location;

  // Remove all AOE sources from this object from all cells within max range
  for (int dr = -max_range; dr <= max_range; ++dr) {
    int cell_r = static_cast<int>(source_loc.r) + dr;
    if (cell_r < 0 || cell_r >= static_cast<int>(_height)) {
      continue;
    }
    for (int dc = -max_range; dc <= max_range; ++dc) {
      int cell_c = static_cast<int>(source_loc.c) + dc;
      if (cell_c < 0 || cell_c >= static_cast<int>(_width)) {
        continue;
      }
      GridLocation cell_loc(static_cast<GridCoord>(cell_r), static_cast<GridCoord>(cell_c));
      auto cell_it = _cell_effects.find(cell_loc);
      if (cell_it != _cell_effects.end()) {
        auto& effects = cell_it->second;
        effects.erase(std::remove_if(effects.begin(),
                                     effects.end(),
                                     [&source](const std::shared_ptr<AOESource>& e) { return e->source == &source; }),
                      effects.end());
        if (effects.empty()) {
          _cell_effects.erase(cell_it);
        }
      }
    }
  }

  // Apply exit deltas to all targets currently inside this source's AOEs
  for (const auto& aoe_source : sources_it->second) {
    auto inside_it = _inside.find(aoe_source.get());
    if (inside_it != _inside.end()) {
      for (auto* target : inside_it->second) {
        aoe_source->apply_presence_deltas(target, -1);
        // Also clean up the reverse lookup
        auto target_it = _target_fixed_inside.find(target);
        if (target_it != _target_fixed_inside.end()) {
          target_it->second.erase(aoe_source.get());
        }
      }
      _inside.erase(inside_it);
    }
  }

  _fixed_sources.erase(sources_it);
}

void AOETracker::unregister_mobile(GridObject& source) {
  auto it = _mobile_sources.begin();
  while (it != _mobile_sources.end()) {
    if ((*it)->source == &source) {
      // Apply exit deltas to all targets currently inside
      auto inside_it = _inside.find(it->get());
      if (inside_it != _inside.end()) {
        for (auto* target : inside_it->second) {
          (*it)->apply_presence_deltas(target, -1);
        }
        _inside.erase(inside_it);
      }
      it = _mobile_sources.erase(it);
    } else {
      ++it;
    }
  }
}

void AOETracker::apply_fixed(GridObject& target) {
  // Get the set of fixed AOEs the target was previously inside
  auto& prev_inside = _target_fixed_inside[&target];

  // Build set of AOEs at current cell for O(1) lookup
  std::unordered_set<AOESource*> current_cell_set;
  auto cell_it = _cell_effects.find(target.location);
  if (cell_it != _cell_effects.end()) {
    for (const auto& aoe : cell_it->second) {
      current_cell_set.insert(aoe.get());
    }
  }

  // Process exits for AOEs that were inside but are not at current cell
  // (target moved out of range)
  for (auto it = prev_inside.begin(); it != prev_inside.end();) {
    AOESource* aoe_source = *it;
    if (current_cell_set.find(aoe_source) == current_cell_set.end()) {
      // AOE was inside but is not at current cell - target moved out of range
      _inside[aoe_source].erase(&target);
      aoe_source->apply_presence_deltas(&target, -1);
      it = prev_inside.erase(it);
    } else {
      ++it;
    }
  }

  // Process AOEs at current cell
  if (cell_it != _cell_effects.end()) {
    for (const auto& aoe_source : cell_it->second) {
      // Skip if target is the source and effect_self is false
      if (!aoe_source->config.effect_self && aoe_source->source == &target) {
        continue;
      }

      bool now_passes = aoe_source->passes_filters(&target);
      bool was_in = prev_inside.contains(aoe_source.get());

      if (now_passes && !was_in) {
        // Enter event
        _inside[aoe_source.get()].insert(&target);
        aoe_source->apply_presence_deltas(&target, +1);
        prev_inside.insert(aoe_source.get());
      } else if (!now_passes && was_in) {
        // Exit event (filter no longer passes)
        _inside[aoe_source.get()].erase(&target);
        aoe_source->apply_presence_deltas(&target, -1);
        prev_inside.erase(aoe_source.get());
      }

      // Apply tick mutations if inside and has mutations
      if (now_passes && aoe_source->has_mutations()) {
        aoe_source->try_apply(&target);
      }
    }
  }
}

bool AOETracker::in_range(const GridLocation& source_loc, const GridLocation& target_loc, int range) {
  int dr = std::abs(static_cast<int>(source_loc.r) - static_cast<int>(target_loc.r));
  int dc = std::abs(static_cast<int>(source_loc.c) - static_cast<int>(target_loc.c));
  return std::max(dr, dc) <= range;
}

void AOETracker::process_fixed_exits() {
  // No-op: exits are now handled efficiently in apply_fixed() using the
  // _target_fixed_inside reverse lookup to detect when targets move out of range
}

void AOETracker::apply_mobile(const std::vector<Agent*>& agents) {
  for (const auto& aoe_source : _mobile_sources) {
    auto& inside_set = _inside[aoe_source.get()];
    std::unordered_set<GridObject*> now_inside_set;

    for (Agent* agent : agents) {
      // Skip if agent is the source and effect_self is false
      if (!aoe_source->config.effect_self && aoe_source->source == agent) {
        continue;
      }

      // Check if agent is within range
      if (!in_range(aoe_source->source->location, agent->location, aoe_source->config.range)) {
        continue;
      }

      // Check filters
      if (aoe_source->passes_filters(agent)) {
        now_inside_set.insert(agent);
      }
    }

    // Process enter events
    for (auto* target : now_inside_set) {
      if (!inside_set.contains(target)) {
        aoe_source->apply_presence_deltas(target, +1);
      }
      // Apply tick mutations if has mutations
      if (aoe_source->has_mutations()) {
        aoe_source->try_apply(target);
      }
    }

    // Process exit events
    for (auto* target : inside_set) {
      if (!now_inside_set.contains(target)) {
        aoe_source->apply_presence_deltas(target, -1);
      }
    }

    inside_set = std::move(now_inside_set);
  }
}

size_t AOETracker::fixed_effect_count_at(const GridLocation& loc) const {
  auto cell_it = _cell_effects.find(loc);
  if (cell_it == _cell_effects.end()) {
    return 0;
  }
  return cell_it->second.size();
}

}  // namespace mettagrid
