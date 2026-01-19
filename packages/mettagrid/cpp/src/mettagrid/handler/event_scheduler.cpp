#include "handler/event_scheduler.hpp"

#include <algorithm>
#include <climits>
#include <functional>
#include <iostream>

#include "core/grid_object.hpp"

namespace mettagrid {

EventScheduler::EventScheduler(const std::map<std::string, EventConfig>& event_configs) {
  // Create events and build the schedule
  for (const auto& [name, config] : event_configs) {
    auto event = std::make_unique<Event>(config);
    Event* event_ptr = event.get();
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
        // Check for ObjectTypeFilter first (single tag)
        if (auto* otf = dynamic_cast<ObjectTypeFilter*>(filter.get())) {
          int tag_id = otf->tag_id();
          size_t count = tag_index.count_objects_with_tag(tag_id);
          if (count < smallest_count) {
            smallest_count = count;
            best_tag_id = tag_id;
          }
        }
        // Check for TagFilter (multiple tags)
        else if (auto* tf = dynamic_cast<TagFilter*>(filter.get())) {
          for (int tag_id : tf->required_tag_ids()) {
            size_t count = tag_index.count_objects_with_tag(tag_id);
            if (count < smallest_count) {
              smallest_count = count;
              best_tag_id = tag_id;
            }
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

      // Apply event to each target
      for (auto* target : targets) {
        if (event->try_apply(target)) {
          ++events_fired;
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
