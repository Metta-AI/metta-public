#include "handler/event.hpp"

#include "core/grid_object.hpp"

namespace mettagrid {

Event::Event(const EventConfig& config) : _name(config.name) {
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

  for (const auto& filter : _filters) {
    if (!filter->passes(ctx)) {
      return false;
    }
  }

  return true;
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
          return std::make_unique<ObjectTypeFilter>(cfg);
        } else if constexpr (std::is_same_v<T, CollectiveFilterConfig>) {
          return std::make_unique<CollectiveFilter>(cfg);
        } else if constexpr (std::is_same_v<T, NearCollectiveFilterConfig>) {
          return std::make_unique<NearCollectiveFilter>(cfg);
        } else {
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
        } else {
          return nullptr;
        }
      },
      config);
}

}  // namespace mettagrid
