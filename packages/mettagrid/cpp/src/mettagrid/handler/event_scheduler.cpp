#include "handler/event_scheduler.hpp"

#include <algorithm>
#include <cassert>
#include <iostream>
#include <random>

#include "core/grid_object.hpp"
#include "handler/mutations/mutation.hpp"

namespace mettagrid {

EventScheduler::EventScheduler(const std::map<std::string, EventConfig>& event_configs,
                               const std::unordered_map<std::string, Collective*>& collectives_by_name,
                               std::mt19937* rng)
    : _rng(rng) {
  // Create events and build the schedule
  for (const auto& [name, config] : event_configs) {
    auto event = std::make_unique<Event>(config);
    Event* event_ptr = event.get();

    // Resolve collective pointers in mutations
    for (auto& mutation : event->get_mutations()) {
      // Check if this is an AlignToCollectiveMutation
      if (auto* align_mut = dynamic_cast<AlignToCollectiveMutation*>(mutation.get())) {
        // Get the collective name from the config
        // Find the matching AlignToCollectiveMutationConfig in the event config
        for (const auto& mut_config : config.mutations) {
          if (auto* align_config = std::get_if<AlignToCollectiveMutationConfig>(&mut_config)) {
            auto it = collectives_by_name.find(align_config->collective_name);
            if (it != collectives_by_name.end()) {
              align_mut->set_collective(it->second);
            }
            break;  // Found the config, no need to continue
          }
        }
      }
    }

    _events[name] = std::move(event);

    // Add all timesteps for this event to the schedule
    for (int timestep : config.timesteps) {
      _schedule.emplace_back(timestep, event_ptr);
    }
  }

  // Sort schedule by timestep
  std::sort(_schedule.begin(), _schedule.end(), [](const auto& a, const auto& b) { return a.first < b.first; });
}

int EventScheduler::process_timestep(int timestep, TagIndex& tag_index) {
  int events_fired = 0;

  // Process all events scheduled at or before this timestep
  while (_next_idx < _schedule.size() && _schedule[_next_idx].first <= timestep) {
    if (_schedule[_next_idx].first == timestep) {
      Event* event = _schedule[_next_idx].second;

      // target_tag must always be set - events require explicit targeting
      int tag_id = event->target_tag();
      assert(tag_id >= 0 && "Event must have target_tag set");

      // Get targets from tag index
      std::vector<HasInventory*> targets;
      const auto& objects = tag_index.get_objects_with_tag(tag_id);
      for (auto* obj : objects) {
        targets.push_back(obj);
      }

      // Apply event to each target, respecting max_targets limit
      int max_targets = event->max_targets();
      int targets_applied = 0;

      // If max_targets is limited and we have more candidates than needed,
      // shuffle to select targets randomly
      if (max_targets > 0 && targets.size() > static_cast<size_t>(max_targets) && _rng != nullptr) {
        std::shuffle(targets.begin(), targets.end(), *_rng);
      }

      for (auto* target : targets) {
        if (max_targets > 0 && targets_applied >= max_targets) {
          break;  // Reached the limit
        }
        if (event->try_apply(target, &tag_index)) {
          ++events_fired;
          ++targets_applied;
        }
      }
    }
    _next_idx++;
  }

  return events_fired;
}

Event* EventScheduler::get_event(const std::string& name) {
  auto it = _events.find(name);
  if (it != _events.end()) {
    return it->second.get();
  }
  return nullptr;
}

void EventScheduler::resolve_collectives(const std::unordered_map<std::string, Collective*>& collectives_by_name) {
  for (auto& [name, event] : _events) {
    event->resolve_collectives(collectives_by_name);
  }
}

}  // namespace mettagrid
