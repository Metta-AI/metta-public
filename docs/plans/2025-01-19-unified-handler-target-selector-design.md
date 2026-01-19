# Unified Handler & Target Selector Design

## Overview

Unify all effect systems (on_use, on_update, AOE, Event) to use the same execution model with `HandlerContext(actor, target)`, and introduce explicit target selection via `target_tag` for multi-target systems.

## Core Principles

1. **All handlers use `HandlerContext(actor, target)`** - same filter/mutation execution path
2. **`target_tag` required for multi-target systems** - Events, AOEs, NearFilter
3. **TagIndex is the source of truth** - no hardcoded object type lists
4. **`typeTag()` helper** - Python config uses `typeTag("agent")` → resolves to `type:agent` tag ID

## Handler Context by Type

| Type | Actor | Target | Trigger |
|------|-------|--------|---------|
| `on_use` | Agent performing action | Object being used | Action |
| `on_update` | `nullptr` | Object that changed | State change |
| `aoe` | Source object | Affected object | Tick + proximity |
| `event` | `nullptr` | Selected object | Timestep |

## Target Selection with `target_tag`

Events, AOEs, and NearFilter query `TagIndex` using a required `target_tag`.

### Python Config API

```python
def typeTag(type_name: str) -> int:
    """Returns tag ID for 'type:{type_name}'"""
    return resolve_tag(f"type:{type_name}")

# Event
EventConfig(
    name="damage_all_agents",
    timesteps=[100],
    target_tag=typeTag("agent"),  # Required
    filters=[...],
    mutations=[...],
)

# AOE
AOEConfig(
    range=3,
    mobile=True,
    target_tag=typeTag("agent"),  # Required
    filters=[...],
    mutations=[...],
)

# NearFilter (select by non-type tag, scope with ObjectTypeFilter)
NearFilterConfig(
    target_tag=typeTag("beacon"),
    range=5,
    filters=[ObjectTypeFilter(tag="type:healing_beacon")],
)
```

### ObjectTypeFilter Retained

Used when `target_tag` is a non-type tag and you need to filter by type:
- `target_tag=typeTag("status:vulnerable")` + `ObjectTypeFilter(tag="type:agent")` → only vulnerable agents

## AOE Changes

### Fixed AOE (spatial + tag filtering)
1. Pre-compute affected cells based on `range`
2. When object enters cell, check if it has `target_tag`
3. If yes, run filters and apply mutations

### Mobile AOE (TagIndex-based)
1. Each tick, query `TagIndex::get_objects_with_tag(target_tag)`
2. For each candidate within `range` of source, run filters and apply mutations

### API Changes

```cpp
// Before
void AOETracker::apply_mobile(const std::vector<Agent*>& agents);

// After
void AOETracker::apply_mobile(TagIndex& tag_index);
```

### AOEConfig

```cpp
struct AOEConfig {
  int range = 1;        // Renamed from radius
  bool mobile = false;
  int target_tag = 0;   // NEW: required
  std::vector<FilterConfig> filters;
  std::vector<MutationConfig> mutations;
};
```

## NearFilter Changes

Uses `target_tag` to query TagIndex, then filters by range and inner filters.

### NearFilterConfig

```cpp
struct NearFilterConfig {
  EntityRef entity = EntityRef::target;
  int target_tag = 0;   // NEW: required
  int range = 1;        // Renamed from radius
  std::vector<InnerFilterConfig> inner_filters;
};
```

### Execution Flow

1. Get entity position from context
2. Query `TagIndex::get_objects_with_tag(target_tag)`
3. For each candidate within `range`: run `inner_filters`
4. If any candidate passes all inner filters → NearFilter passes

### Callback Removed

`NearFilter` no longer needs `_is_near` callback - uses `TagIndex` reference directly.

## Implementation Checklist

### Python Config Files

- [ ] `mettagrid_config.py` - Add `typeTag()` helper
- [ ] `handler_config.py` - `AOEConfig.target_tag`, rename `radius` → `range`
- [ ] `event_config.py` - Add required `target_tag` field
- [ ] `filter_config.py` - `NearFilterConfig.target_tag`, rename `radius` → `range`

### C++ Headers

- [ ] `handler_config.hpp` - `AOEConfig.target_tag`, `NearFilterConfig.target_tag`, rename `radius` → `range`
- [ ] `event_scheduler.hpp` - Use `target_tag` from `EventConfig`
- [ ] `aoe_tracker.hpp` - `AOESource.target_tag`, change `apply_mobile()` signature
- [ ] `filter.hpp` - Update `NearFilter` to use TagIndex, remove callback

### C++ Implementation

- [ ] `event.cpp` - Ensure `try_apply` works with `HandlerContext(nullptr, target)`
- [ ] `event_scheduler.cpp` - Use `EventConfig.target_tag` for TagIndex lookup
- [ ] `aoe_tracker.cpp` - Add tag filtering to fixed AOE, rewrite mobile AOE
- [ ] NearFilter implementation - Use TagIndex directly

### Callsite Updates

- [ ] All `AOEConfig` usages - Add `target_tag=typeTag("...")`
- [ ] All `EventConfig` usages - Add `target_tag=typeTag("...")`
- [ ] All `NearFilterConfig` usages - Add `target_tag`, rename `radius` → `range`
- [ ] `apply_mobile()` callers - Pass `TagIndex&` instead of `std::vector<Agent*>`
