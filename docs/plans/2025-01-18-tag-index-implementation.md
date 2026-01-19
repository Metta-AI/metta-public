# Tag Index Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Optimize event filtering by maintaining a per-tag index of grid objects for O(1) candidate lookup.

**Architecture:** New `TagIndex` class owned by `MettaGrid` maintains `tag_id -> [objects]` mappings. `EventScheduler` queries this index using the most selective tag filter, then applies remaining filters. Tags become mutable via `add_tag()`/`remove_tag()` methods that keep the index synchronized.

**Tech Stack:** C++ (mettagrid core), Python (configs), pybind11 (bindings)

---

## Task 1: TagIndex Class - Basic Structure

**Files:**
- Create: `packages/mettagrid/cpp/include/mettagrid/core/tag_index.hpp`
- Create: `packages/mettagrid/cpp/src/mettagrid/core/tag_index.cpp`
- Test: `packages/mettagrid/tests/test_tag_index.py`

**Step 1: Write the failing test**

```python
# packages/mettagrid/tests/test_tag_index.py
"""Tests for TagIndex class."""

import pytest
from mettagrid.mettagrid_c import TagIndex


class TestTagIndex:
    def test_tag_index_exists(self):
        """TagIndex class should be importable."""
        index = TagIndex()
        assert index is not None
```

**Step 2: Run test to verify it fails**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_index.py -v`
Expected: FAIL with "cannot import name 'TagIndex'"

**Step 3: Write minimal implementation**

```cpp
// packages/mettagrid/cpp/include/mettagrid/core/tag_index.hpp
#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_CORE_TAG_INDEX_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_CORE_TAG_INDEX_HPP_

#include <algorithm>
#include <unordered_map>
#include <vector>

class GridObject;

namespace mettagrid {

class TagIndex {
public:
  TagIndex() = default;

  // Register object and index all its tags
  void register_object(GridObject* obj);

  // Unregister object and remove from all tag indices
  void unregister_object(GridObject* obj);

  // Called when a tag is added to an object
  void on_tag_added(GridObject* obj, int tag_id);

  // Called when a tag is removed from an object
  void on_tag_removed(GridObject* obj, int tag_id);

  // Get all objects with a specific tag
  const std::vector<GridObject*>& get_objects_with_tag(int tag_id) const;

  // Count objects with a specific tag
  size_t count_objects_with_tag(int tag_id) const;

private:
  std::unordered_map<int, std::vector<GridObject*>> _objects_by_tag;
  static const std::vector<GridObject*> _empty;
};

}  // namespace mettagrid

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_CORE_TAG_INDEX_HPP_
```

```cpp
// packages/mettagrid/cpp/src/mettagrid/core/tag_index.cpp
#include "core/tag_index.hpp"
#include "core/grid_object.hpp"

namespace mettagrid {

const std::vector<GridObject*> TagIndex::_empty{};

void TagIndex::register_object(GridObject* obj) {
  if (obj == nullptr) return;
  for (int tag_id : obj->tag_ids) {
    _objects_by_tag[tag_id].push_back(obj);
  }
}

void TagIndex::unregister_object(GridObject* obj) {
  if (obj == nullptr) return;
  for (int tag_id : obj->tag_ids) {
    auto& vec = _objects_by_tag[tag_id];
    vec.erase(std::remove(vec.begin(), vec.end(), obj), vec.end());
  }
}

void TagIndex::on_tag_added(GridObject* obj, int tag_id) {
  if (obj == nullptr) return;
  _objects_by_tag[tag_id].push_back(obj);
}

void TagIndex::on_tag_removed(GridObject* obj, int tag_id) {
  if (obj == nullptr) return;
  auto& vec = _objects_by_tag[tag_id];
  vec.erase(std::remove(vec.begin(), vec.end(), obj), vec.end());
}

const std::vector<GridObject*>& TagIndex::get_objects_with_tag(int tag_id) const {
  auto it = _objects_by_tag.find(tag_id);
  if (it != _objects_by_tag.end()) {
    return it->second;
  }
  return _empty;
}

size_t TagIndex::count_objects_with_tag(int tag_id) const {
  auto it = _objects_by_tag.find(tag_id);
  if (it != _objects_by_tag.end()) {
    return it->second.size();
  }
  return 0;
}

}  // namespace mettagrid
```

**Step 4: Add to CMakeLists and bindings**

Add `src/mettagrid/core/tag_index.cpp` to sources in `packages/mettagrid/cpp/CMakeLists.txt`.

Add pybind11 binding in `packages/mettagrid/cpp/bindings/mettagrid_c.cpp`:
```cpp
#include "core/tag_index.hpp"

// In PYBIND11_MODULE:
py::class_<mettagrid::TagIndex>(m, "TagIndex")
    .def(py::init<>());
```

**Step 5: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_index.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/core/tag_index.hpp \
        packages/mettagrid/cpp/src/mettagrid/core/tag_index.cpp \
        packages/mettagrid/cpp/CMakeLists.txt \
        packages/mettagrid/cpp/bindings/mettagrid_c.cpp \
        packages/mettagrid/tests/test_tag_index.py
git commit -m "feat(mettagrid): add TagIndex class for tag-based object indexing"
```

---

## Task 2: GridObject Mutable Tags

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/core/grid_object.hpp`
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/grid_object.cpp`
- Test: `packages/mettagrid/tests/test_tag_index.py`

**Step 1: Write the failing test**

```python
# Add to packages/mettagrid/tests/test_tag_index.py
def test_grid_object_has_tag(self):
    """GridObject should have has_tag method."""
    # This will test via a full env setup
    from mettagrid.config import MettaGridConfig, GridObjectTypeConfig
    from mettagrid import MettaGrid

    config = MettaGridConfig(
        width=5,
        height=5,
        objects=[
            GridObjectTypeConfig(type_name="test_obj", tags=["foo", "bar"])
        ],
        object_placements={"test_obj": [[2, 2]]},
    )
    grid = MettaGrid(config)
    # Get the object at 2,2 and check has_tag
    # Note: We'll need to expose has_tag through bindings
```

**Step 2: Implement has_tag, add_tag, remove_tag on GridObject**

Add to `grid_object.hpp`:
```cpp
class TagIndex;  // Forward declaration at top

class GridObject : public HasVibe, public Alignable, public HasInventory, public Usable {
public:
  // ... existing members ...

  // Tag mutation methods
  bool has_tag(int tag_id) const;
  void add_tag(int tag_id);
  void remove_tag(int tag_id);

  // Set the tag index reference (called by MettaGrid)
  void set_tag_index(TagIndex* index) { _tag_index = index; }

private:
  TagIndex* _tag_index = nullptr;
};
```

Add to `grid_object.cpp`:
```cpp
#include "core/tag_index.hpp"

bool GridObject::has_tag(int tag_id) const {
  return std::find(tag_ids.begin(), tag_ids.end(), tag_id) != tag_ids.end();
}

void GridObject::add_tag(int tag_id) {
  if (has_tag(tag_id)) return;
  tag_ids.push_back(tag_id);
  if (_tag_index != nullptr) {
    _tag_index->on_tag_added(this, tag_id);
  }
}

void GridObject::remove_tag(int tag_id) {
  auto it = std::find(tag_ids.begin(), tag_ids.end(), tag_id);
  if (it == tag_ids.end()) return;
  tag_ids.erase(it);
  if (_tag_index != nullptr) {
    _tag_index->on_tag_removed(this, tag_id);
  }
}
```

**Step 3: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_index.py -v`
Expected: PASS

**Step 4: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/core/grid_object.hpp \
        packages/mettagrid/cpp/src/mettagrid/core/grid_object.cpp \
        packages/mettagrid/tests/test_tag_index.py
git commit -m "feat(mettagrid): add mutable tag methods to GridObject"
```

---

## Task 3: Integrate TagIndex with MettaGrid

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/mettagrid.hpp`
- Modify: `packages/mettagrid/cpp/src/mettagrid/mettagrid.cpp`
- Test: `packages/mettagrid/tests/test_tag_index.py`

**Step 1: Write the failing test**

```python
# Add to packages/mettagrid/tests/test_tag_index.py
def test_tag_index_integration(self):
    """MettaGrid should populate TagIndex on object creation."""
    from mettagrid.config import MettaGridConfig, GridObjectTypeConfig
    from mettagrid import MettaGrid

    config = MettaGridConfig(
        width=5, height=5,
        objects=[
            GridObjectTypeConfig(type_name="type_a", tags=["foo"]),
            GridObjectTypeConfig(type_name="type_b", tags=["foo", "bar"]),
        ],
        object_placements={
            "type_a": [[0, 0], [1, 1]],  # 2 objects with tag "foo"
            "type_b": [[2, 2]],           # 1 object with tags "foo" and "bar"
        },
    )
    grid = MettaGrid(config)

    # Total objects with tag "foo" should be 3
    # Total objects with tag "bar" should be 1
    tag_index = grid.tag_index()
    foo_id = config.id_map.tag_name_to_id["foo"]
    bar_id = config.id_map.tag_name_to_id["bar"]

    assert tag_index.count_objects_with_tag(foo_id) == 3
    assert tag_index.count_objects_with_tag(bar_id) == 1
```

**Step 2: Add TagIndex to MettaGrid**

In `mettagrid.hpp`, add:
```cpp
#include "core/tag_index.hpp"

class MettaGrid {
  // ... existing ...
  mettagrid::TagIndex& tag_index() { return _tag_index; }

private:
  mettagrid::TagIndex _tag_index;
};
```

In `mettagrid.cpp`, when creating objects:
```cpp
// After creating object:
obj->set_tag_index(&_tag_index);
_tag_index.register_object(obj);
```

Add binding:
```cpp
// In mettagrid_c.cpp
.def("tag_index", &MettaGrid::tag_index, py::return_value_policy::reference)
```

**Step 3: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_index.py -v`
Expected: PASS

**Step 4: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/mettagrid.hpp \
        packages/mettagrid/cpp/src/mettagrid/mettagrid.cpp \
        packages/mettagrid/cpp/bindings/mettagrid_c.cpp \
        packages/mettagrid/tests/test_tag_index.py
git commit -m "feat(mettagrid): integrate TagIndex with MettaGrid"
```

---

## Task 4: AddTagMutation and RemoveTagMutation

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/handler_config.hpp` (add configs)
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/mutations/mutation.hpp` (add mutations)
- Modify: `packages/mettagrid/python/src/mettagrid/config/mutation_config.py`
- Test: `packages/mettagrid/tests/test_tag_mutations.py`

**Step 1: Write the failing test**

```python
# packages/mettagrid/tests/test_tag_mutations.py
"""Tests for AddTagMutation and RemoveTagMutation."""

import pytest
from mettagrid.config.mutation_config import AddTagMutation, RemoveTagMutation


class TestTagMutationConfig:
    def test_add_tag_mutation_creation(self):
        mutation = AddTagMutation(tag="foo", target="target")
        assert mutation.mutation_type == "add_tag"
        assert mutation.tag == "foo"
        assert mutation.target == "target"

    def test_remove_tag_mutation_creation(self):
        mutation = RemoveTagMutation(tag="foo", target="target")
        assert mutation.mutation_type == "remove_tag"
        assert mutation.tag == "foo"
```

**Step 2: Run test to verify it fails**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_mutations.py -v`
Expected: FAIL with "cannot import name 'AddTagMutation'"

**Step 3: Add Python config classes**

```python
# Add to packages/mettagrid/python/src/mettagrid/config/mutation_config.py

class AddTagMutation(Mutation):
    """Add a tag to an entity."""

    mutation_type: Literal["add_tag"] = "add_tag"
    target: Literal["actor", "target"] = Field(
        default="target",
        description="Entity to add tag to",
    )
    tag: str = Field(description="Tag name to add")


class RemoveTagMutation(Mutation):
    """Remove a tag from an entity."""

    mutation_type: Literal["remove_tag"] = "remove_tag"
    target: Literal["actor", "target"] = Field(
        default="target",
        description="Entity to remove tag from",
    )
    tag: str = Field(description="Tag name to remove")
```

Update `AnyMutation` union to include the new types.

**Step 4: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_mutations.py -v`
Expected: PASS

**Step 5: Add C++ config structs and mutation classes**

In `handler_config.hpp`:
```cpp
struct AddTagMutationConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = -1;
};

struct RemoveTagMutationConfig {
  EntityRef entity = EntityRef::target;
  int tag_id = -1;
};
```

In `mutation.hpp`:
```cpp
class AddTagMutation : public Mutation {
public:
  explicit AddTagMutation(const AddTagMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    GridObject* obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (obj != nullptr) {
      obj->add_tag(_config.tag_id);
    }
  }

private:
  AddTagMutationConfig _config;
};

class RemoveTagMutation : public Mutation {
public:
  explicit RemoveTagMutation(const RemoveTagMutationConfig& config) : _config(config) {}

  void apply(HandlerContext& ctx) override {
    GridObject* obj = dynamic_cast<GridObject*>(ctx.resolve(_config.entity));
    if (obj != nullptr) {
      obj->remove_tag(_config.tag_id);
    }
  }

private:
  RemoveTagMutationConfig _config;
};
```

**Step 6: Update Python->C++ config conversion**

In `mettagrid_c_config.py`, add conversion for new mutation types.

**Step 7: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/handler/handler_config.hpp \
        packages/mettagrid/cpp/include/mettagrid/handler/mutations/mutation.hpp \
        packages/mettagrid/python/src/mettagrid/config/mutation_config.py \
        packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py \
        packages/mettagrid/tests/test_tag_mutations.py
git commit -m "feat(mettagrid): add AddTagMutation and RemoveTagMutation"
```

---

## Task 5: TagFilter Accessor for Tag ID

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/filters/filter.hpp`
- Test: Implicit via Task 6

**Step 1: Add tag_id() accessor to TagFilter**

The EventScheduler needs to inspect TagFilter's tag_id to find the most selective tag. Add:

```cpp
class TagFilter : public Filter {
public:
  // ... existing ...

  int tag_id() const { return _config.tag_id; }
};
```

**Step 2: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/handler/filters/filter.hpp
git commit -m "feat(mettagrid): add tag_id accessor to TagFilter"
```

---

## Task 6: EventScheduler Pre-filtering with TagIndex

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/event_scheduler.hpp`
- Modify: `packages/mettagrid/cpp/src/mettagrid/handler/event_scheduler.cpp`
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/event.hpp` (add get_filters())
- Test: `packages/mettagrid/tests/test_event_tag_filtering.py`

**Step 1: Write the failing test**

```python
# packages/mettagrid/tests/test_event_tag_filtering.py
"""Tests for event filtering using TagIndex."""

import pytest
from mettagrid.config import MettaGridConfig, GridObjectTypeConfig
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter_config import TagFilter
from mettagrid.config.mutation_config import LogStat
from mettagrid import MettaGrid


class TestEventTagFiltering:
    def test_event_uses_tag_index(self):
        """Event should only iterate objects with matching tag."""
        config = MettaGridConfig(
            width=10, height=10,
            objects=[
                GridObjectTypeConfig(type_name="target_obj", tags=["target_tag"]),
                GridObjectTypeConfig(type_name="other_obj", tags=["other_tag"]),
            ],
            object_placements={
                "target_obj": [[0, 0]],
                "other_obj": [[i, i] for i in range(1, 9)],  # 8 other objects
            },
            events={
                "test_event": EventConfig(
                    name="test_event",
                    timesteps=periodic(start=1, period=100, end=2),
                    filters=[TagFilter(entity="target", tag="target_tag")],
                    mutations=[LogStat(stat="test.applied")],
                ),
            },
        )
        grid = MettaGrid(config)

        # Step to timestep 1 when event fires
        grid.step([0] * grid.num_agents)

        # Event should have applied only to the 1 target_obj, not the 8 other_objs
        # (We'd check stats or add a counter mechanism)
```

**Step 2: Modify EventScheduler to accept TagIndex**

In `event_scheduler.hpp`:
```cpp
#include "core/tag_index.hpp"

class EventScheduler {
public:
  int process_timestep(int timestep,
                       const std::function<std::vector<HasInventory*>()>& get_targets,
                       TagIndex& tag_index);
};
```

In `event_scheduler.cpp`:
```cpp
int EventScheduler::process_timestep(
    int timestep,
    const std::function<std::vector<HasInventory*>()>& get_targets,
    TagIndex& tag_index) {

  int events_fired = 0;

  while (_next_idx < _schedule.size() && _schedule[_next_idx].first <= timestep) {
    if (_schedule[_next_idx].first == timestep) {
      Event* event = _schedule[_next_idx].second;

      // Find the most selective TagFilter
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

      // Get candidates from tag index
      std::vector<HasInventory*> candidates;
      if (best_tag_id >= 0) {
        const auto& tagged_objs = tag_index.get_objects_with_tag(best_tag_id);
        candidates.reserve(tagged_objs.size());
        for (GridObject* obj : tagged_objs) {
          candidates.push_back(obj);
        }
      } else {
        // Fallback to all targets (should not happen with validation)
        candidates = get_targets();
      }

      int max_targets = event->max_targets();
      int applied_count = 0;

      for (HasInventory* target : candidates) {
        if (max_targets > 0 && applied_count >= max_targets) break;
        if (event->try_apply(target)) {
          applied_count++;
        }
      }
      events_fired++;
    }
    _next_idx++;
  }

  return events_fired;
}
```

**Step 3: Add get_filters() to Event**

In `event.hpp`:
```cpp
class Event {
public:
  // ... existing ...
  const std::vector<std::unique_ptr<Filter>>& get_filters() const { return _filters; }
};
```

**Step 4: Update MettaGrid to pass TagIndex to scheduler**

Update the call site in `mettagrid.cpp` where `process_timestep` is called.

**Step 5: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_event_tag_filtering.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/handler/event_scheduler.hpp \
        packages/mettagrid/cpp/src/mettagrid/handler/event_scheduler.cpp \
        packages/mettagrid/cpp/include/mettagrid/handler/event.hpp \
        packages/mettagrid/cpp/src/mettagrid/mettagrid.cpp \
        packages/mettagrid/tests/test_event_tag_filtering.py
git commit -m "feat(mettagrid): EventScheduler uses TagIndex for pre-filtering"
```

---

## Task 7: Event Validation - Require TagFilter

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/handler/event.cpp`
- Modify: `packages/mettagrid/python/src/mettagrid/config/event_config.py`
- Test: `packages/mettagrid/tests/test_event_validation.py`

**Step 1: Write the failing test**

```python
# packages/mettagrid/tests/test_event_validation.py
"""Tests for event validation."""

import pytest
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.mutation_config import LogStat


class TestEventValidation:
    def test_event_without_tag_filter_raises(self):
        """Event without TagFilter should raise validation error."""
        with pytest.raises(ValueError, match="must have at least one TagFilter"):
            EventConfig(
                name="invalid_event",
                timesteps=periodic(start=1, period=10, end=100),
                filters=[],  # No TagFilter!
                mutations=[LogStat(stat="test")],
            )
```

**Step 2: Run test to verify it fails**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_event_validation.py -v`
Expected: FAIL (no validation yet)

**Step 3: Add Python validation**

In `event_config.py`:
```python
from pydantic import model_validator
from mettagrid.config.filter_config import TagFilter

class EventConfig(Config):
    # ... existing fields ...

    @model_validator(mode="after")
    def validate_has_tag_filter(self) -> "EventConfig":
        tag_filters = [f for f in self.filters if isinstance(f, TagFilter)]
        if not tag_filters:
            raise ValueError(
                f"Event '{self.name}' must have at least one TagFilter. "
                "Events require tag filters for efficient object lookup."
            )
        return self
```

**Step 4: Run test to verify it passes**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_event_validation.py -v`
Expected: PASS

**Step 5: Add C++ validation (defense in depth)**

In `event.cpp` constructor:
```cpp
Event::Event(const EventConfig& config) {
  // ... existing init ...

  bool has_tag_filter = false;
  for (const auto& filter : _filters) {
    if (dynamic_cast<TagFilter*>(filter.get()) != nullptr) {
      has_tag_filter = true;
      break;
    }
  }

  if (!has_tag_filter) {
    throw std::invalid_argument(
        "Event '" + _name + "' must have at least one TagFilter.");
  }
}
```

**Step 6: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/event_config.py \
        packages/mettagrid/cpp/src/mettagrid/handler/event.cpp \
        packages/mettagrid/tests/test_event_validation.py
git commit -m "feat(mettagrid): require TagFilter on events for efficient lookup"
```

---

## Task 8: Update Existing Events to Have TagFilters

**Files:**
- Check: `packages/cogames/` for any event configs without TagFilters
- Test: Run existing tests

**Step 1: Search for events without TagFilters**

```bash
cd /Users/daveey/code/metta/.worktrees/tag-index
grep -r "EventConfig" packages/cogames --include="*.py" -A 5
```

**Step 2: Add TagFilters to any events missing them**

Each event needs at least one TagFilter. If an event should apply to all agents, add:
```python
filters=[TagFilter(entity="target", tag="agent")]
```

**Step 3: Run all event tests**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_*event*.py packages/cogames/tests/ -v`
Expected: PASS

**Step 4: Commit**

```bash
git add packages/cogames/
git commit -m "fix(cogames): add TagFilters to all events for new validation"
```

---

## Task 9: Remove Debug Logging from EventScheduler

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/handler/event_scheduler.cpp`
- Modify: `packages/mettagrid/cpp/src/mettagrid/handler/event.cpp`

**Step 1: Remove or guard cout statements**

In `event_scheduler.cpp`, remove or wrap in `#ifdef DEBUG`:
```cpp
// Remove these lines or wrap in #ifdef DEBUG
std::cout << "[Event] timestep=" << timestep << ...
```

Similarly in `event.cpp`.

**Step 2: Run tests to verify no regressions**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/handler/event_scheduler.cpp \
        packages/mettagrid/cpp/src/mettagrid/handler/event.cpp
git commit -m "perf(mettagrid): remove debug logging from event system"
```

---

## Task 10: Integration Test - Tag Mutations with Index Sync

**Files:**
- Test: `packages/mettagrid/tests/test_tag_index.py`

**Step 1: Write integration test**

```python
# Add to test_tag_index.py
def test_tag_mutations_sync_with_index(self):
    """AddTagMutation/RemoveTagMutation should keep TagIndex in sync."""
    from mettagrid.config import MettaGridConfig, GridObjectTypeConfig
    from mettagrid.config.event_config import EventConfig, once
    from mettagrid.config.filter_config import TagFilter
    from mettagrid.config.mutation_config import AddTagMutation
    from mettagrid import MettaGrid

    config = MettaGridConfig(
        width=5, height=5,
        objects=[
            GridObjectTypeConfig(type_name="obj", tags=["initial"]),
        ],
        object_placements={"obj": [[0, 0]]},
        events={
            "add_new_tag": EventConfig(
                name="add_new_tag",
                timesteps=once(1),
                filters=[TagFilter(entity="target", tag="initial")],
                mutations=[AddTagMutation(tag="new_tag")],
            ),
        },
    )
    grid = MettaGrid(config)

    tag_index = grid.tag_index()
    new_tag_id = config.id_map.tag_name_to_id["new_tag"]

    # Before event fires
    assert tag_index.count_objects_with_tag(new_tag_id) == 0

    # Step to timestep 1
    grid.step([0] * grid.num_agents)

    # After event fires, object should have new tag
    assert tag_index.count_objects_with_tag(new_tag_id) == 1
```

**Step 2: Run test**

Run: `cd /Users/daveey/code/metta/.worktrees/tag-index && metta pytest packages/mettagrid/tests/test_tag_index.py -v`
Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_tag_index.py
git commit -m "test(mettagrid): add integration test for tag mutation index sync"
```

---

## Task 11: Final Verification

**Step 1: Run all mettagrid tests**

```bash
cd /Users/daveey/code/metta/.worktrees/tag-index
metta pytest packages/mettagrid/tests/ -v
```

**Step 2: Run cogames tests**

```bash
metta pytest packages/cogames/tests/ -v
```

**Step 3: Build check**

```bash
metta install
```

**Step 4: Final commit if any cleanup needed**

```bash
git status
# Commit any remaining changes
```

---

## Summary

| Task | Description | New Files | Modified Files |
|------|-------------|-----------|----------------|
| 1 | TagIndex class | tag_index.hpp/cpp, test | CMakeLists, bindings |
| 2 | GridObject mutable tags | - | grid_object.hpp/cpp |
| 3 | Integrate with MettaGrid | - | mettagrid.hpp/cpp |
| 4 | Tag mutations | test | mutation.hpp, mutation_config.py |
| 5 | TagFilter accessor | - | filter.hpp |
| 6 | EventScheduler pre-filtering | test | event_scheduler.hpp/cpp |
| 7 | Event validation | test | event.cpp, event_config.py |
| 8 | Update existing events | - | cogames configs |
| 9 | Remove debug logging | - | event_scheduler.cpp, event.cpp |
| 10 | Integration test | - | test_tag_index.py |
| 11 | Final verification | - | - |
