#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_EVENT_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_EVENT_HPP_

#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "handler/filters/filter.hpp"
#include "handler/handler_config.hpp"
#include "handler/handler_context.hpp"
#include "handler/mutations/mutation.hpp"

namespace mettagrid {

/**
 * Event processes timestep-based effects through configurable filter and mutation chains.
 *
 * Events fire at specific timesteps and apply mutations to all objects that pass
 * the configured filters. Unlike handlers which are triggered by actions,
 * events are triggered by the game clock.
 *
 * Events are managed by EventScheduler which handles efficient timestep-based scheduling.
 * The Event class itself only handles filter evaluation and mutation application.
 *
 * Usage:
 *   1. Create EventScheduler with event configs
 *   2. Each timestep, call scheduler.process_timestep() with a target provider
 *   3. EventScheduler applies events directly to matching targets
 */
class Event {
public:
  explicit Event(const EventConfig& config);

  // Get event name
  const std::string& name() const {
    return _name;
  }

  // Get max targets (0 = unlimited)
  int max_targets() const {
    return _max_targets;
  }

  // Get target tag ID for initial candidate selection (-1 = not set)
  int target_tag() const {
    return _target_tag;
  }

  // Resolve collective references in mutations using the provided name->pointer mapping
  void resolve_collectives(const std::unordered_map<std::string, Collective*>& collectives_by_name);

  // Try to apply this event to the given target (no actor for events)
  // Returns true if all filters passed and mutations were applied
  // tag_index is optional but needed for NearFilter proximity checks
  bool try_apply(HasInventory* target, TagIndex* tag_index = nullptr);

  // Check if all filters pass without applying mutations
  // tag_index is optional but needed for NearFilter proximity checks
  bool check_filters(HasInventory* target, TagIndex* tag_index = nullptr) const;

  // Accessor for EventScheduler pre-filtering
  const std::vector<std::unique_ptr<Filter>>& get_filters() const {
    return _filters;
  }

  // Accessor for mutations (needed for resolving collective pointers)
  std::vector<std::unique_ptr<Mutation>>& get_mutations() {
    return _mutations;
  }

private:
  // Create a filter from its config
  static std::unique_ptr<Filter> create_filter(const FilterConfig& config);

  // Create a mutation from its config
  static std::unique_ptr<Mutation> create_mutation(const MutationConfig& config);

  std::string _name;
  int _target_tag = -1;  // Tag ID for initial candidate selection (-1 = not set)
  int _max_targets = 0;  // 0 = unlimited
  std::vector<std::unique_ptr<Filter>> _filters;
  std::vector<std::unique_ptr<Mutation>> _mutations;
  std::vector<MutationConfig> _mutation_configs;  // Store configs for collective resolution
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_HANDLER_EVENT_HPP_
