# AOE Presence Deltas Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add presence-based resource deltas to AOEs - resources added on enter, subtracted on exit.

**Architecture:** Track which entities are "inside" each AOE (in range AND passing filters). On state transitions, apply presence_deltas. Tick mutations remain optional.

**Tech Stack:** C++ (mettagrid core), Python (config), pybind11 (bindings)

---

## Task 1: Add presence_deltas to C++ AOEConfig

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/handler_config.hpp:198-207`

**Step 1: Add presence_deltas field to AOEConfig struct**

In `handler_config.hpp`, add the field after `effect_self`:

```cpp
struct AOEConfig {
  int target_tag = 0;                     // Tag ID to select targets from TagIndex
  int range = 1;                          // L-infinity (Chebyshev) distance
  bool mobile = false;                    // If true, re-evaluate position each tick
  bool effect_self = false;               // If false, source is excluded from its own effect
  std::vector<FilterConfig> filters;      // All must pass for AOE to affect target
  std::vector<MutationConfig> mutations;  // Applied to targets within range (per tick)

  // NEW: Presence-based resource deltas (enter: +delta, exit: -delta)
  std::unordered_map<InventoryItem, InventoryDelta> presence_deltas;

  AOEConfig() = default;
};
```

**Step 2: Add include for unordered_map**

At top of file, add:
```cpp
#include <unordered_map>
```

**Step 3: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 4: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/handler/handler_config.hpp
git commit -m "feat(aoe): add presence_deltas field to AOEConfig"
```

---

## Task 2: Add pybind11 binding for presence_deltas

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/handler/handler_bindings.hpp:228-233`

**Step 1: Add def_readwrite for presence_deltas**

After `.def_readwrite("effect_self", &AOEConfig::effect_self)`, add:

```cpp
      .def_readwrite("presence_deltas", &AOEConfig::presence_deltas)
```

**Step 2: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/handler/handler_bindings.hpp
git commit -m "feat(aoe): add presence_deltas pybind11 binding"
```

---

## Task 3: Add _inside tracking to AOETracker header

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/core/aoe_tracker.hpp`

**Step 1: Add includes at top**

```cpp
#include <unordered_set>
```

**Step 2: Add helper method declarations to AOESource**

After `bool try_apply(GridObject* target);`, add:

```cpp
  // Check if target passes filters (without applying mutations)
  bool passes_filters(GridObject* target) const;

  // Check if this AOE has presence deltas
  bool has_presence_deltas() const { return !config.presence_deltas.empty(); }

  // Check if this AOE has mutations
  bool has_mutations() const { return !mutations.empty(); }

  // Apply presence deltas to target (multiplier: +1 for enter, -1 for exit)
  void apply_presence_deltas(GridObject* target, int multiplier);
```

**Step 3: Add _inside map to AOETracker private section**

After `std::vector<std::shared_ptr<AOESource>> _mobile_sources;`, add:

```cpp
  // Track which targets are currently "inside" each AOE (in range AND passing filters)
  // Used for enter/exit detection
  std::unordered_map<AOESource*, std::unordered_set<GridObject*>> _inside;
```

**Step 4: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 5: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/core/aoe_tracker.hpp
git commit -m "feat(aoe): add _inside tracking map and AOESource helper methods"
```

---

## Task 4: Implement AOESource helper methods

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp`

**Step 1: Implement passes_filters method**

After `AOESource::try_apply`, add:

```cpp
bool AOESource::passes_filters(GridObject* target) const {
  HandlerContext ctx(source, target);
  for (const auto& filter : filters) {
    if (!filter->passes(ctx)) {
      return false;
    }
  }
  return true;
}
```

**Step 2: Implement apply_presence_deltas method**

```cpp
void AOESource::apply_presence_deltas(GridObject* target, int multiplier) {
  auto* has_inv = dynamic_cast<HasInventory*>(target);
  if (!has_inv) {
    return;
  }

  for (const auto& [resource_id, delta] : config.presence_deltas) {
    has_inv->add_resource(resource_id, delta * multiplier);
  }
}
```

**Step 3: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 4: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp
git commit -m "feat(aoe): implement AOESource passes_filters and apply_presence_deltas"
```

---

## Task 5: Refactor apply_fixed to use enter/exit tracking

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp:241-255`

**Step 1: Rewrite apply_fixed to track enter/exit**

Replace the existing `apply_fixed` method:

```cpp
void AOETracker::apply_fixed(GridObject& target) {
  auto cell_it = _cell_effects.find(target.location);
  if (cell_it == _cell_effects.end()) {
    return;
  }

  for (const auto& aoe_source : cell_it->second) {
    // Skip if target is the source and effect_self is false
    if (!aoe_source->config.effect_self && aoe_source->source == &target) {
      continue;
    }

    bool now_inside = aoe_source->passes_filters(&target);
    auto& inside_set = _inside[aoe_source.get()];
    bool was_inside = inside_set.contains(&target);

    if (now_inside && !was_inside) {
      // Enter event
      inside_set.insert(&target);
      aoe_source->apply_presence_deltas(&target, +1);
    } else if (!now_inside && was_inside) {
      // Exit event
      inside_set.erase(&target);
      aoe_source->apply_presence_deltas(&target, -1);
    }

    // Apply tick mutations if inside and has mutations
    if (now_inside && aoe_source->has_mutations()) {
      aoe_source->try_apply(&target);
    }
  }
}
```

**Step 2: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp
git commit -m "feat(aoe): refactor apply_fixed with enter/exit tracking"
```

---

## Task 6: Refactor apply_mobile to use enter/exit tracking

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp:263-279`

**Step 1: Rewrite apply_mobile**

Replace the existing `apply_mobile` method:

```cpp
void AOETracker::apply_mobile(const std::vector<Agent*>& agents) {
  for (const auto& aoe_source : _mobile_sources) {
    auto& inside_set = _inside[aoe_source.get()];
    std::unordered_set<GridObject*> now_inside_set;

    for (Agent* agent : agents) {
      // Skip if agent is the source and effect_self is false
      if (!aoe_source->config.effect_self && aoe_source->source == agent) {
        continue;
      }

      // Check if agent is within range
      if (!in_range(aoe_source->source->location, agent->location, aoe_source->config.range)) {
        continue;
      }

      // Check filters
      if (aoe_source->passes_filters(agent)) {
        now_inside_set.insert(agent);
      }
    }

    // Process enter events
    for (auto* target : now_inside_set) {
      if (!inside_set.contains(target)) {
        aoe_source->apply_presence_deltas(target, +1);
      }
      // Apply tick mutations if has mutations
      if (aoe_source->has_mutations()) {
        aoe_source->try_apply(target);
      }
    }

    // Process exit events
    for (auto* target : inside_set) {
      if (!now_inside_set.contains(target)) {
        aoe_source->apply_presence_deltas(target, -1);
      }
    }

    inside_set = std::move(now_inside_set);
  }
}
```

**Step 2: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp
git commit -m "feat(aoe): refactor apply_mobile with enter/exit tracking"
```

---

## Task 7: Handle exit on unregister_fixed

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp:190-231`

**Step 1: Add exit handling to unregister_fixed**

At the end of `unregister_fixed`, before `_fixed_sources.erase(sources_it);`, add:

```cpp
  // Apply exit deltas to all targets currently inside this source's AOEs
  for (const auto& aoe_source : sources_it->second) {
    auto inside_it = _inside.find(aoe_source.get());
    if (inside_it != _inside.end()) {
      for (auto* target : inside_it->second) {
        aoe_source->apply_presence_deltas(target, -1);
      }
      _inside.erase(inside_it);
    }
  }
```

**Step 2: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp
git commit -m "feat(aoe): handle exit deltas on unregister_fixed"
```

---

## Task 8: Handle exit on unregister_mobile

**Files:**
- Modify: `packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp:233-239`

**Step 1: Add exit handling to unregister_mobile**

Replace `unregister_mobile`:

```cpp
void AOETracker::unregister_mobile(GridObject& source) {
  auto it = _mobile_sources.begin();
  while (it != _mobile_sources.end()) {
    if ((*it)->source == &source) {
      // Apply exit deltas to all targets currently inside
      auto inside_it = _inside.find(it->get());
      if (inside_it != _inside.end()) {
        for (auto* target : inside_it->second) {
          (*it)->apply_presence_deltas(target, -1);
        }
        _inside.erase(inside_it);
      }
      it = _mobile_sources.erase(it);
    } else {
      ++it;
    }
  }
}
```

**Step 2: Verify compilation**

Run: `cd packages/mettagrid && bazel build //cpp:mettagrid_c`
Expected: BUILD SUCCESS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/src/mettagrid/core/aoe_tracker.cpp
git commit -m "feat(aoe): handle exit deltas on unregister_mobile"
```

---

## Task 9: Add presence_deltas to Python AOEConfig

**Files:**
- Modify: `packages/mettagrid/python/src/mettagrid/config/handler_config.py:81-113`

**Step 1: Add presence_deltas field**

Add after `effect_self` field:

```python
    presence_deltas: dict[str, int] = Field(
        default_factory=dict,
        description="Resource deltas applied on enter (+) and exit (-). "
        "Example: {'max_cargo': 2} adds 2 on enter, subtracts 2 on exit.",
    )
```

**Step 2: Verify Python config loads**

Run: `cd packages/mettagrid && uv run python -c "from mettagrid.config.handler_config import AOEConfig; print(AOEConfig(target_tag='type:agent', presence_deltas={'max_cargo': 2}))"`
Expected: AOEConfig object prints successfully

**Step 3: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/handler_config.py
git commit -m "feat(aoe): add presence_deltas to Python AOEConfig"
```

---

## Task 10: Convert presence_deltas in mettagrid_c_config.py

**Files:**
- Modify: `packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py:267-278`

**Step 1: Add presence_deltas conversion**

In `_convert_aoes_to_aoe_configs`, after setting `cpp_aoe.effect_self`, add:

```python
        # Convert presence_deltas: resource_name -> resource_id
        if aoe.presence_deltas:
            cpp_aoe.presence_deltas = {
                resource_name_to_id[name]: delta
                for name, delta in aoe.presence_deltas.items()
                if name in resource_name_to_id
            }
```

**Step 2: Verify conversion works**

Run: `cd packages/mettagrid && uv run python -c "
from mettagrid.config.handler_config import AOEConfig, typeTag
from mettagrid.config.mettagrid_config import MettaGridConfig
cfg = MettaGridConfig.EmptyRoom(num_agents=1)
cfg.game.resource_names = ['energy', 'max_cargo']
print('Config created successfully')
"`
Expected: "Config created successfully"

**Step 3: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py
git commit -m "feat(aoe): convert presence_deltas from Python to C++"
```

---

## Task 11: Write test for basic presence deltas

**Files:**
- Modify: `packages/mettagrid/tests/test_aoe_effects.py`

**Step 1: Add test class for presence deltas**

Add at end of file:

```python
class TestAOEPresenceDeltas:
    """Test AOE presence delta behavior (enter/exit resource changes)."""

    def test_presence_delta_on_enter(self):
        """Test that presence_deltas are applied when agent enters AOE."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#", "#", "#"],
                ["#", "@", ".", ".", ".", ".", "#"],  # Agent starts far from source
                ["#", ".", ".", ".", ".", ".", "#"],
                ["#", ".", ".", ".", ".", ".", "#"],
                ["#", ".", ".", ".", ".", "S", "#"],  # AOE source
                ["#", "#", "#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["energy", "max_cargo"]
        cfg.game.agent.inventory.initial = {"energy": 0, "max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "energy": ResourceLimitsConfig(min=1000, resources=["energy"]),
            "max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True
        cfg.game.actions.move.enabled = True

        # AOE source with presence_deltas only (no tick mutations)
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    presence_deltas={"max_cargo": 5},  # +5 on enter
                ),
            ],
        )

        sim = Simulation(cfg)

        # Initial: agent outside AOE range
        max_cargo_before = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_before == 10, f"Initial max_cargo should be 10, got {max_cargo_before}"

        # Move agent toward AOE source (several moves to get in range)
        for _ in range(3):
            sim.agent(0).set_action(Action(name="move", direction="down"))
            sim.step()

        # Agent should now be in range, presence delta applied
        max_cargo_after = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_after == 15, f"After entering AOE, max_cargo should be 15, got {max_cargo_after}"
```

**Step 2: Run the test**

Run: `cd packages/mettagrid && metta pytest tests/test_aoe_effects.py::TestAOEPresenceDeltas::test_presence_delta_on_enter -v`
Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_aoe_effects.py
git commit -m "test(aoe): add test for presence delta on enter"
```

---

## Task 12: Write test for presence delta on exit

**Files:**
- Modify: `packages/mettagrid/tests/test_aoe_effects.py`

**Step 1: Add exit test**

Add to `TestAOEPresenceDeltas` class:

```python
    def test_presence_delta_on_exit(self):
        """Test that presence_deltas are reversed when agent exits AOE."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent starts inside AOE
                ["#", ".", "S", ".", "#"],  # AOE source (range 2)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=0, max=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True
        cfg.game.actions.move.enabled = True

        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=1,  # Only 1 cell range
                    presence_deltas={"max_cargo": 5},
                ),
            ],
        )

        sim = Simulation(cfg)

        # First tick: agent enters AOE, gets +5
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()
        max_cargo_inside = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_inside == 15, f"Inside AOE, max_cargo should be 15, got {max_cargo_inside}"

        # Move agent away from AOE source
        sim.agent(0).set_action(Action(name="move", direction="up"))
        sim.step()

        # Agent exited AOE, presence delta reversed
        max_cargo_outside = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_outside == 10, f"After exiting AOE, max_cargo should be 10, got {max_cargo_outside}"
```

**Step 2: Run the test**

Run: `cd packages/mettagrid && metta pytest tests/test_aoe_effects.py::TestAOEPresenceDeltas::test_presence_delta_on_exit -v`
Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_aoe_effects.py
git commit -m "test(aoe): add test for presence delta on exit"
```

---

## Task 13: Write test for presence delta stacking

**Files:**
- Modify: `packages/mettagrid/tests/test_aoe_effects.py`

**Step 1: Add stacking test**

Add to `TestAOEPresenceDeltas` class:

```python
    def test_presence_deltas_stack_from_multiple_sources(self):
        """Test that presence_deltas stack when in multiple AOEs."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", "S", ".", "S", "#"],  # Two AOE sources
                ["#", ".", "@", ".", "#"],  # Agent in range of both
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=0, max=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    presence_deltas={"max_cargo": 3},
                ),
            ],
        )

        sim = Simulation(cfg)

        # First tick: agent enters both AOEs, gets +3 from each = +6 total
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        max_cargo = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo == 16, f"In 2 overlapping AOEs, max_cargo should be 16 (10+3+3), got {max_cargo}"
```

**Step 2: Run the test**

Run: `cd packages/mettagrid && metta pytest tests/test_aoe_effects.py::TestAOEPresenceDeltas::test_presence_deltas_stack_from_multiple_sources -v`
Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_aoe_effects.py
git commit -m "test(aoe): add test for presence delta stacking"
```

---

## Task 14: Write test for filter-based exit

**Files:**
- Modify: `packages/mettagrid/tests/test_aoe_effects.py`

**Step 1: Add filter-based exit test**

Add to `TestAOEPresenceDeltas` class:

```python
    def test_presence_delta_exit_on_filter_change(self):
        """Test that changing alignment triggers exit when filter no longer passes."""
        cfg = MettaGridConfig.EmptyRoom(num_agents=1, with_walls=True).with_ascii_map(
            [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", ".", "@", ".", "#"],  # Agent (initially unaligned)
                ["#", ".", "S", ".", "#"],  # AOE source (cogs collective)
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "aoe_source"},
        )

        cfg.game.resource_names = ["max_cargo"]
        cfg.game.agent.inventory.initial = {"max_cargo": 10}
        cfg.game.agent.inventory.limits = {
            "max_cargo": ResourceLimitsConfig(min=0, max=100, resources=["max_cargo"]),
        }
        cfg.game.agent.inventory.regen_amounts = {}
        cfg.game.inventory_regen_interval = 0
        cfg.game.actions.noop.enabled = True

        # AOE only affects agents in DIFFERENT collective
        cfg.game.objects["aoe_source"] = GridObjectConfig(
            name="aoe_source",
            map_name="aoe_source",
            collective="cogs",
            aoes=[
                AOEConfig(
                    target_tag=typeTag("agent"),
                    range=2,
                    filters=[AlignmentFilter(alignment=AlignmentCondition.DIFFERENT_COLLECTIVE)],
                    presence_deltas={"max_cargo": 5},
                ),
            ],
        )

        cfg.game.collectives = {
            "cogs": CollectiveConfig(
                inventory=InventoryConfig(limits={"max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"])})
            ),
            "clips": CollectiveConfig(
                inventory=InventoryConfig(limits={"max_cargo": ResourceLimitsConfig(min=100, resources=["max_cargo"])})
            ),
        }

        # Agent starts in clips collective (different from source)
        cfg.game.agent.collective = "clips"

        sim = Simulation(cfg)

        # First tick: agent is different_collective, enters AOE
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        max_cargo_inside = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_inside == 15, f"Agent in different collective should get presence delta, got {max_cargo_inside}"

        # Change agent to same collective (cogs) - should trigger exit
        sim.agent(0).set_collective("cogs")
        sim.agent(0).set_action(Action(name="noop"))
        sim.step()

        max_cargo_after = sim.agent(0).inventory.get("max_cargo", 0)
        assert max_cargo_after == 10, f"After joining same collective, presence delta should be removed, got {max_cargo_after}"
```

**Step 2: Run the test**

Run: `cd packages/mettagrid && metta pytest tests/test_aoe_effects.py::TestAOEPresenceDeltas::test_presence_delta_exit_on_filter_change -v`
Expected: PASS (or may need `set_collective` API - adjust test if needed)

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_aoe_effects.py
git commit -m "test(aoe): add test for filter-based exit"
```

---

## Task 15: Run all AOE tests and verify

**Step 1: Run full test suite**

Run: `cd packages/mettagrid && metta pytest tests/test_aoe_effects.py -v`
Expected: All tests PASS

**Step 2: Commit any fixes if needed**

If any tests fail, fix them and commit.

---

## Task 16: Final cleanup and verification

**Step 1: Run linter**

Run: `cd packages/mettagrid && uv run ruff check --fix .`

**Step 2: Run full build**

Run: `cd packages/mettagrid && bazel build //...`
Expected: BUILD SUCCESS

**Step 3: Verify no regressions**

Run: `cd packages/mettagrid && metta pytest tests/ -v --tb=short`
Expected: All tests PASS

**Step 4: Create final commit if needed**

```bash
git add -A
git commit -m "chore: cleanup and final verification"
```

---

## Summary of Changes

| File | Change |
|------|--------|
| `handler_config.hpp` | Add `presence_deltas` field to `AOEConfig` |
| `handler_bindings.hpp` | Add pybind11 binding for `presence_deltas` |
| `aoe_tracker.hpp` | Add `_inside` map and helper methods |
| `aoe_tracker.cpp` | Implement enter/exit tracking logic |
| `handler_config.py` | Add `presence_deltas` field to Python `AOEConfig` |
| `mettagrid_c_config.py` | Convert `presence_deltas` from Python to C++ |
| `test_aoe_effects.py` | Add tests for presence deltas |
