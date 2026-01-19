#include "handler/event.hpp"

#include <cassert>
#include <iostream>

#include "core/grid_object.hpp"

namespace mettagrid {

Event::Event(const EventConfig& config)
    : _name(config.name), _max_targets(config.max_targets), _mutation_configs(config.mutations) {
  // Create filters from config
  for (const auto& filter_config : config.filters) {
    auto filter = create_filter(filter_config);
    if (filter) {
      _filters.push_back(std::move(filter));
    }
  }

  // Create mutations from config
  for (const auto& mutation_config : config.mutations) {
    auto mutation = create_mutation(mutation_config);
    if (mutation) {
      _mutations.push_back(std::move(mutation));
    }
  }
}

void Event::resolve_collectives(const std::unordered_map<std::string, Collective*>& collectives_by_name) {
  // Resolve collective references in AlignToCollectiveMutation instances
  for (size_t i = 0; i < _mutations.size(); i++) {
    // Check if this mutation is an AlignToCollectiveMutation by checking the config type
    if (i < _mutation_configs.size()) {
      if (auto* cfg = std::get_if<AlignToCollectiveMutationConfig>(&_mutation_configs[i])) {
        auto it = collectives_by_name.find(cfg->collective_name);
        if (it != collectives_by_name.end()) {
          // Cast mutation to AlignToCollectiveMutation and set the collective pointer
          if (auto* align_mut = dynamic_cast<AlignToCollectiveMutation*>(_mutations[i].get())) {
            align_mut->set_collective(it->second);
          }
        }
      }
    }
  }
}

bool Event::try_apply(HasInventory* target) {
  // For events, there's no actor - the target is the only entity
  HandlerContext ctx(nullptr, target);

  if (!check_filters(target)) {
    return false;
  }

  for (auto& mutation : _mutations) {
    mutation->apply(ctx);
  }

  // Fire on_update handlers on target after mutations
  if (target != nullptr) {
    GridObject* target_obj = dynamic_cast<GridObject*>(target);
    if (target_obj != nullptr && target_obj->has_on_update_handlers()) {
      target_obj->fire_on_update_handlers();
    }
  }

  return true;
}

bool Event::check_filters(HasInventory* target) const {
  // For events, there's no actor - the target is the only entity
  HandlerContext ctx(nullptr, target);

  int filters_checked = 0;
  for (const auto& filter : _filters) {
    // Skip ObjectTypeFilter - it's used for TagIndex pre-selection, not runtime filtering
    if (dynamic_cast<ObjectTypeFilter*>(filter.get()) != nullptr) {
      continue;
    }
    if (!filter->passes(ctx)) {
      return false;
    }
    filters_checked++;
  }

  return true;
}

// Helper to create a filter from InnerFilterConfig
std::unique_ptr<Filter> create_inner_filter(const InnerFilterConfig& config) {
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
        } else if constexpr (std::is_same_v<T, CollectiveFilterConfig>) {
          return std::make_unique<CollectiveFilter>(cfg);
        } else {
          return nullptr;
        }
      },
      config);
}

// By using a visitor pattern here, we can keep the configs and the creation of the filters/mutations separate.
std::unique_ptr<Filter> Event::create_filter(const FilterConfig& config) {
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
        } else if constexpr (std::is_same_v<T, ObjectTypeFilterConfig>) {
          // ObjectTypeFilter is used for TagIndex pre-selection in EventScheduler,
          // not for runtime filtering. Return the filter for TagIndex lookup but
          // it won't be applied during check_filters().
          return std::make_unique<ObjectTypeFilter>(cfg);
        } else if constexpr (std::is_same_v<T, CollectiveFilterConfig>) {
          return std::make_unique<CollectiveFilter>(cfg);
        } else if constexpr (std::is_same_v<T, NearCollectiveFilterConfig>) {
          // TODO: Implement NearCollectiveFilter in C++
          // For now, skip this filter (return nullptr) - it won't be added to the filter list
          std::cerr << "WARNING: NearCollectiveFilter not yet implemented, skipping filter" << std::endl;
          return nullptr;
        } else if constexpr (std::is_same_v<T, NearFilterConfig>) {
          auto filter = std::make_unique<NearFilter>(cfg);
          // Create inner filters from config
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
          // All filter types should be handled - fail loudly if we hit this
          static_assert(sizeof(T) == 0, "Unhandled filter type in Event::create_filter");
          return nullptr;
        }
      },
      config);
}

std::unique_ptr<Mutation> Event::create_mutation(const MutationConfig& config) {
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
        } else if constexpr (std::is_same_v<T, AddTagMutationConfig>) {
          return std::make_unique<AddTagMutation>(cfg);
        } else if constexpr (std::is_same_v<T, RemoveTagMutationConfig>) {
          return std::make_unique<RemoveTagMutation>(cfg);
        } else {
          return nullptr;
        }
      },
      config);
}

}  // namespace mettagrid
