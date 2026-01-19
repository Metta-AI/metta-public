#include "handler/event_scheduler.hpp"

#include <algorithm>
#include <climits>
#include <functional>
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

int EventScheduler::process_timestep(int timestep,
                                     const std::function<std::vector<HasInventory*>()>& get_targets,
                                     TagIndex& tag_index) {
  int events_fired = 0;

  // Process all events scheduled at or before this timestep
  while (_next_idx < _schedule.size() && _schedule[_next_idx].first <= timestep) {
    if (_schedule[_next_idx].first == timestep) {
      Event* event = _schedule[_next_idx].second;

      // Find the most selective tag filter by looking for the smallest tag set
      int best_tag_id = -1;
      size_t smallest_count = SIZE_MAX;

      for (const auto& filter : event->get_filters()) {
        // Check for ObjectTypeFilter (single tag, used by events)
        if (auto* otf = dynamic_cast<ObjectTypeFilter*>(filter.get())) {
          int tag_id = otf->tag_id();
          size_t count = tag_index.count_objects_with_tag(tag_id);
          if (count < smallest_count) {
            smallest_count = count;
            best_tag_id = tag_id;
          }
        }
        // Check for TagFilter (single tag, used by handlers)
        else if (auto* tf = dynamic_cast<TagFilter*>(filter.get())) {
          int tag_id = tf->tag_id();
          size_t count = tag_index.count_objects_with_tag(tag_id);
          if (count < smallest_count) {
            smallest_count = count;
            best_tag_id = tag_id;
          }
        }
      }

      // Get targets from tag index if we found a tag, otherwise fall back to get_targets
      std::vector<HasInventory*> targets;
      if (best_tag_id >= 0) {
        const auto& objects = tag_index.get_objects_with_tag(best_tag_id);
        for (auto* obj : objects) {
          targets.push_back(obj);
        }
      } else {
        targets = get_targets();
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
        if (event->try_apply(target)) {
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
