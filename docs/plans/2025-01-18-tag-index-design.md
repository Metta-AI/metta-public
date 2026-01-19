# Tag Index Design for Fast Event Filtering

**Date:** 2025-01-18
**Status:** Approved

## Overview

Optimize event filtering by maintaining a per-tag index of grid objects. When an event fires, query the index for candidate objects instead of iterating all objects.

## Key Decisions

1. **New `TagIndex` class** owned by `MettaGrid` - separates indexing concern
2. **Pre-filter at EventScheduler level** - scheduler queries index before calling `try_apply()`
3. **Events must have a TagFilter** - strict validation, fail fast at config time
4. **Multiple tag filters: use smallest set** - pick most selective tag, apply remaining filters normally
5. **Mutable tags** - `GridObject::add_tag()`/`remove_tag()` methods notify `TagIndex`
6. **TagMutation types** - `AddTagMutation`/`RemoveTagMutation` for handler-driven changes

## Design

### TagIndex Class

```cpp
// packages/mettagrid/cpp/include/mettagrid/core/tag_index.hpp

class TagIndex {
public:
    // Called by MettaGrid when objects are created/destroyed
    void register_object(GridObject* obj);
    void unregister_object(GridObject* obj);

    // Called by GridObject when tags change
    void on_tag_added(GridObject* obj, int tag_id);
    void on_tag_removed(GridObject* obj, int tag_id);

    // Query interface for EventScheduler
    const std::vector<GridObject*>& get_objects_with_tag(int tag_id) const;
    size_t count_objects_with_tag(int tag_id) const;

private:
    // tag_id -> list of objects with that tag
    std::unordered_map<int, std::vector<GridObject*>> _objects_by_tag;

    // Empty vector for tags with no objects
    static const std::vector<GridObject*> _empty;
};
```

### GridObject Tag Mutation Methods

```cpp
// In grid_object.hpp - add to GridObject class

class GridObject {
public:
    // Existing: std::vector<int> tag_ids;

    // New methods for mutable tags
    void add_tag(int tag_id);
    void remove_tag(int tag_id);
    bool has_tag(int tag_id) const;

    // Called during init to wire up the index
    void set_tag_index(TagIndex* index) { _tag_index = index; }

private:
    TagIndex* _tag_index = nullptr;  // Non-owning pointer
};
```

```cpp
// In grid_object.cpp

void GridObject::add_tag(int tag_id) {
    if (has_tag(tag_id)) return;  // Already has tag
    tag_ids.push_back(tag_id);
    if (_tag_index) {
        _tag_index->on_tag_added(this, tag_id);
    }
}

void GridObject::remove_tag(int tag_id) {
    auto it = std::find(tag_ids.begin(), tag_ids.end(), tag_id);
    if (it == tag_ids.end()) return;  // Doesn't have tag
    tag_ids.erase(it);
    if (_tag_index) {
        _tag_index->on_tag_removed(this, tag_id);
    }
}

bool GridObject::has_tag(int tag_id) const {
    return std::find(tag_ids.begin(), tag_ids.end(), tag_id) != tag_ids.end();
}
```

### TagMutation for Handler System

```cpp
// In mutation.hpp - add new mutation types

struct AddTagMutationConfig {
    std::string entity;  // "actor" or "target"
    int tag_id;
};

struct RemoveTagMutationConfig {
    std::string entity;  // "actor" or "target"
    int tag_id;
};

class AddTagMutation : public Mutation {
public:
    AddTagMutation(const AddTagMutationConfig& config) : _config(config) {}

    void apply(HandlerContext& ctx) override {
        GridObject* obj = (_config.entity == "actor")
            ? ctx.actor : ctx.target;
        if (obj) {
            obj->add_tag(_config.tag_id);
        }
    }
private:
    AddTagMutationConfig _config;
};

class RemoveTagMutation : public Mutation {
    // Same pattern as AddTagMutation
};
```

```python
# In mutation_config.py

@dataclass
class AddTagMutation(MutationConfig):
    entity: str = "target"  # "actor" or "target"
    tag: str = ""           # Tag name, resolved to ID during conversion

@dataclass
class RemoveTagMutation(MutationConfig):
    entity: str = "target"
    tag: str = ""
```

### EventScheduler Pre-filtering

```cpp
// In event_scheduler.cpp - modified process_timestep

void EventScheduler::process_timestep(
    unsigned int timestep,
    std::function<std::vector<HasInventory*>()> get_all_targets,
    TagIndex& tag_index
) {
    while (_current_idx < _schedule.size() &&
           _schedule[_current_idx].first == timestep) {

        Event* event = _schedule[_current_idx].second;

        // Find the most selective tag filter
        int best_tag_id = -1;
        size_t smallest_count = SIZE_MAX;

        for (const auto& filter : event->get_filters()) {
            if (auto* tag_filter = dynamic_cast<TagFilter*>(filter.get())) {
                size_t count = tag_index.count_objects_with_tag(tag_filter->tag_id());
                if (count < smallest_count) {
                    smallest_count = count;
                    best_tag_id = tag_filter->tag_id();
                }
            }
        }

        // Iterate only objects with the most selective tag
        const auto& candidates = tag_index.get_objects_with_tag(best_tag_id);

        int applied_count = 0;
        int max_targets = event->max_targets();

        for (GridObject* obj : candidates) {
            if (max_targets > 0 && applied_count >= max_targets) break;
            if (event->try_apply(obj)) {  // Applies remaining filters
                applied_count++;
            }
        }

        _current_idx++;
    }
}
```

### Event Validation - Require Tag Filter

```cpp
// In event.cpp - add validation during Event construction

Event::Event(const EventConfig& config, /* ... */) {
    // ... existing initialization ...

    // Validate that at least one TagFilter exists
    bool has_tag_filter = false;
    for (const auto& filter : _filters) {
        if (dynamic_cast<TagFilter*>(filter.get())) {
            has_tag_filter = true;
            break;
        }
    }

    if (!has_tag_filter) {
        throw std::invalid_argument(
            "Event '" + _name + "' must have at least one TagFilter. "
            "Events require tag filters for efficient object lookup."
        );
    }
}
```

```python
# In event_config.py - add Python-side validation too

@dataclass
class EventConfig:
    name: str = ""
    filters: list = field(default_factory=list)
    # ...

    def __post_init__(self):
        tag_filters = [f for f in self.filters if isinstance(f, TagFilter)]
        if not tag_filters:
            raise ValueError(
                f"Event '{self.name}' must have at least one TagFilter. "
                "Events require tag filters for efficient object lookup."
            )
```

## Files to Change

**Create:**
- `packages/mettagrid/cpp/include/mettagrid/core/tag_index.hpp`
- `packages/mettagrid/cpp/src/mettagrid/core/tag_index.cpp`

**Modify:**
- `grid_object.hpp/cpp` - add `add_tag()`, `remove_tag()`, `has_tag()`, `_tag_index` pointer
- `mettagrid.hpp/cpp` - own `TagIndex`, wire it to objects, pass to scheduler
- `event_scheduler.hpp/cpp` - accept `TagIndex&`, pre-filter by tag
- `event.cpp` - add tag filter validation
- `mutation.hpp/cpp` - add `AddTagMutation`, `RemoveTagMutation`
- `mutation_config.py` - add `AddTagMutation`, `RemoveTagMutation`
- `event_config.py` - add validation
- `mettagrid_c_config.py` - convert new mutations

## Data Flow

```
Object created → MettaGrid calls tag_index.register_object(obj)
                 → TagIndex adds obj to _objects_by_tag[tag_id] for each tag

Event fires    → EventScheduler finds smallest tag set from event's TagFilters
               → Iterates only those candidates
               → event->try_apply() checks remaining filters

Tag mutated    → obj->add_tag(id) / obj->remove_tag(id)
               → TagIndex updates _objects_by_tag
```

## Complexity Improvement

- **Before:** O(all_objects × filters) per event
- **After:** O(tagged_objects × non_tag_filters) per event
