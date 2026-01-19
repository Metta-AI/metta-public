#include "handler/event_scheduler.hpp"

#include <algorithm>
#include <functional>
#include <iostream>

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

int EventScheduler::process_timestep(int timestep, const std::function<std::vector<HasInventory*>()>& get_targets) {
  int events_fired = 0;

  // Process all events scheduled at or before this timestep
  while (_next_idx < _schedule.size() && _schedule[_next_idx].first <= timestep) {
    if (_schedule[_next_idx].first == timestep) {
      Event* event = _schedule[_next_idx].second;
      // Get targets and apply event to each
      auto targets = get_targets();
      int max_targets = event->max_targets();
      std::cout << "[Event] timestep=" << timestep << " event='" << event->name() << "' considering " << targets.size()
                << " objects (max_targets=" << max_targets << ")" << std::endl;

      int applied_count = 0;
      for (HasInventory* target : targets) {
        // Check if we've reached the max_targets limit
        if (max_targets > 0 && applied_count >= max_targets) {
          std::cout << "[Event] timestep=" << timestep << " event='" << event->name()
                    << "' reached max_targets limit of " << max_targets << std::endl;
          break;
        }
        if (event->try_apply(target)) {
          applied_count++;
        }
      }
      std::cout << "[Event] timestep=" << timestep << " event='" << event->name() << "' applied to " << applied_count
                << " objects" << std::endl;
      events_fired++;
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
