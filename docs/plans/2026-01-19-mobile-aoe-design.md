# Mobile AOE Design

## Overview

Extend the AOE system to support mobile AOE sources - objects that move and have their AOE effects re-evaluated each tick.

## Current State

- `AOEEffectGrid` pre-computes affected cells when fixed objects are placed
- Every tick, agents query effects at their location via `apply_effects_at()`
- Efficient for static sources but doesn't support moving AOE emitters

## Design Decisions

1. **Configuration-based**: `mobile: true` flag explicitly marks AOE as mobile
2. **Target pool**: Agents only (for initial implementation)
3. **Processing**: Alongside fixed AOE in step function
4. **Data structure**: Extend `AOEEffectGrid` → rename to `AOETracker`
5. **Unified config**: New `AOEConfig` replaces `AOEEffectConfig`, matches Handler/Event pattern

## Configuration

### New AOEConfig

```python
@dataclass
class AOEConfig:
    radius: int = 1
    mobile: bool = False
    filters: list[FilterConfig] = field(default_factory=list)
    mutations: list[MutationConfig] = field(default_factory=list)
```

### C++ AOEConfig

```cpp
struct AOEConfig {
  int radius = 1;
  bool mobile = false;
  std::vector<FilterConfig> filters;
  std::vector<MutationConfig> mutations;
};
```

### Migration Example

```python
# Old
AOEEffectConfig(range=2, resource_deltas={"energy": 10})

# New
AOEConfig(radius=2, mutations=[ResourceDelta(resource="energy", delta=10)])
```

## AOETracker Class

Renamed from `AOEEffectGrid`, handles both fixed and mobile AOE.

### Public API

```cpp
class AOETracker {
public:
  AOETracker(GridCoord height, GridCoord width);

  // Single registration - routes to fixed or mobile internally
  void register_source(GridObject& source, const AOEConfig& config);
  void unregister_source(GridObject& source);

  // Application
  void apply_fixed(GridObject& target);
  void apply_mobile(const std::vector<Agent*>& agents);

private:
  GridCoord _height, _width;

  // Fixed AOE - cell-based lookup
  std::unordered_map<GridLocation, std::vector<AOESource>, LocationHash> _cell_effects;
  std::unordered_map<GridObject*, std::vector<AOEConfig>> _fixed_sources;

  // Mobile AOE - source list
  std::vector<std::pair<GridObject*, AOEConfig>> _mobile_sources;
};
```

### Implementation

```cpp
void AOETracker::register_source(GridObject& source, const AOEConfig& config) {
  if (config.mobile) {
    _mobile_sources.emplace_back(&source, config);
  } else {
    // Existing cell-based registration logic
    register_fixed_internal(source, config);
  }
}

void AOETracker::apply_mobile(const std::vector<Agent*>& agents) {
  for (auto& [source, config] : _mobile_sources) {
    for (Agent* agent : agents) {
      if (agent == source) continue;
      if (!in_radius(source->location, agent->location, config.radius)) continue;
      try_apply(source, agent, config);
    }
  }
}
```

## MettaGrid Integration

### Registration (in `_init_from_map`)

```cpp
for (const auto& aoe_config : created_object->aoe_configs()) {
  _aoe_tracker->register_source(*created_object, aoe_config);
}
```

### Step Function

```cpp
// Apply fixed AOE effects to all agents at their current location
for (auto* agent : _agents) {
  _aoe_tracker->apply_fixed(*agent);
}

// Apply mobile AOE effects (sources checked against all agents)
_aoe_tracker->apply_mobile(_agents);
```

## Files to Modify

### C++ Changes

| File | Change |
|------|--------|
| `core/aoe_helper.hpp` | Rename to `aoe_tracker.hpp`, add `AOEConfig`, add mobile support |
| `core/aoe_helper.cpp` | Rename to `aoe_tracker.cpp`, implement mobile methods |
| `bindings/mettagrid_c.hpp` | Rename `_aoe_grid` → `_aoe_tracker` |
| `bindings/mettagrid_c.cpp` | Update registration, add `apply_mobile()` in step |
| `handler/handler_config.hpp` | Add standalone `AOEConfig` struct |

### Python Changes

| File | Change |
|------|--------|
| `config/handler_config.py` | Replace `AOEEffectConfig` with `AOEConfig` |
| `config/mettagrid_c_config.py` | Update AOE config conversion |
| `tests/test_aoe_effects.py` | Update to use new `AOEConfig` |

## Future Optimizations (Not in Initial Scope)

- Filter-based target pool deduction (only iterate relevant agents)
- Spatial indexing for `in_radius` checks
- Mobile AOE affecting non-agent objects

## Estimated Scope

~200-300 lines changed across 8-10 files.
