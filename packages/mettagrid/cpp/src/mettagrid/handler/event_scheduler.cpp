#include "handler/event_scheduler.hpp"

#include <algorithm>
#include <functional>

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
      for (HasInventory* target : targets) {
        event->try_apply(target);
      }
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

}  // namespace mettagrid
