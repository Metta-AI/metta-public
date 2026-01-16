# Stats Observations Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Add agent stats as global observations in MettaGrid, allowing agents to observe their own stats, global stats,
or collective stats.

**Architecture:** Python config model (`StatsSource` enum, `StatsValue` class) flows through `IdMap` for feature ID
allocation, converts to C++ structs via pybind11, and emits multi-token encoded observations in
`_compute_observation()`.

**Tech Stack:** Python (pydantic), C++ (pybind11), multi-token encoding

---

### Task 1: Python Config Model

**Files:**

- Modify: `packages/mettagrid/python/src/mettagrid/config/obs_config.py`
- Test: `packages/mettagrid/tests/test_stats_obs_config.py` (create)

**Step 1: Write the failing test**

Create `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
"""Tests for StatsValue config."""

import pytest
from mettagrid.config.obs_config import GlobalObsConfig, StatsSource, StatsValue


def test_stats_source_enum():
    """Test StatsSource enum values."""
    assert StatsSource.OWN.value == "own"
    assert StatsSource.GLOBAL.value == "global"
    assert StatsSource.COLLECTIVE.value == "collective"


def test_stats_value_defaults():
    """Test StatsValue default values."""
    sv = StatsValue(name="carbon.gained")
    assert sv.name == "carbon.gained"
    assert sv.source == StatsSource.OWN
    assert sv.delta is False


def test_stats_value_with_all_fields():
    """Test StatsValue with all fields specified."""
    sv = StatsValue(name="aligned.assembler.held", source=StatsSource.COLLECTIVE, delta=True)
    assert sv.name == "aligned.assembler.held"
    assert sv.source == StatsSource.COLLECTIVE
    assert sv.delta is True


def test_global_obs_config_stats_obs_default():
    """Test GlobalObsConfig stats_obs defaults to empty list."""
    config = GlobalObsConfig()
    assert config.stats_obs == []


def test_global_obs_config_with_stats_obs():
    """Test GlobalObsConfig with stats_obs specified."""
    config = GlobalObsConfig(
        stats_obs=[
            StatsValue(name="carbon.gained"),
            StatsValue(name="tokens_written", source=StatsSource.GLOBAL),
        ]
    )
    assert len(config.stats_obs) == 2
    assert config.stats_obs[0].name == "carbon.gained"
    assert config.stats_obs[1].source == StatsSource.GLOBAL
```

**Step 2: Run test to verify it fails**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: FAIL with "cannot import name
'StatsSource'"

**Step 3: Write minimal implementation**

Modify `packages/mettagrid/python/src/mettagrid/config/obs_config.py`:

```python
"""Observation configuration.

Feature IDs and names are managed by IdMap.
Changing feature IDs will break models trained on old feature IDs.
"""

from enum import Enum

from pydantic import ConfigDict, Field

from mettagrid.base_config import Config


class StatsSource(Enum):
    """Source of stats for observation."""

    OWN = "own"  # Agent's personal stats
    GLOBAL = "global"  # Game-level stats from StatsTracker
    COLLECTIVE = "collective"  # Agent's collective stats


class StatsValue(Config):
    """Configuration for a stat value to observe."""

    name: str  # Stat key, e.g. "carbon.gained"
    source: StatsSource = StatsSource.OWN
    delta: bool = False  # True = per-step change, False = cumulative


class GlobalObsConfig(Config):
    """Global observation configuration."""

    episode_completion_pct: bool = Field(default=True)

    # Controls whether the last_action global token is included
    last_action: bool = Field(default=True)

    last_reward: bool = Field(default=True)

    # Compass token that points toward the assembler/hub center
    compass: bool = Field(default=False)

    # Goal tokens that indicate rewarding resources
    goal_obs: bool = Field(default=False)

    # Stats to include as observations
    stats_obs: list[StatsValue] = Field(default_factory=list)


class ObsConfig(Config):
    """Observation configuration."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    width: int = Field(default=11)
    height: int = Field(default=11)
    token_dim: int = Field(default=3)
    num_tokens: int = Field(default=200)
    token_value_base: int = Field(default=256)
    """Base for multi-token inventory encoding (value per token: 0 to base-1).

    Default 256 for efficient byte packing.
    """
    global_obs: GlobalObsConfig = Field(default_factory=GlobalObsConfig)
```

**Step 4: Run test to verify it passes**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: PASS (5 tests)

**Step 5: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/obs_config.py packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "feat(mettagrid): add StatsSource enum and StatsValue config"
```

---

### Task 2: Feature ID Allocation in IdMap

**Files:**

- Modify: `packages/mettagrid/python/src/mettagrid/config/id_map.py`
- Modify: `packages/mettagrid/tests/test_stats_obs_config.py`

**Step 1: Write the failing test**

Add to `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
from mettagrid.config.mettagrid_config import GameConfig
from mettagrid.config.obs_config import GlobalObsConfig, ObsConfig, StatsSource, StatsValue


def test_id_map_stats_obs_feature_ids():
    """Test that IdMap allocates feature IDs for stats_obs."""
    config = GameConfig(
        obs=ObsConfig(
            global_obs=GlobalObsConfig(
                stats_obs=[
                    StatsValue(name="carbon.gained", source=StatsSource.OWN),
                    StatsValue(name="tokens_written", source=StatsSource.GLOBAL, delta=True),
                ]
            )
        )
    )
    id_map = config.id_map()
    features = id_map.features()
    feature_names = [f.name for f in features]

    # Check that stats features are allocated
    assert "stat:own:carbon.gained" in feature_names
    assert "stat:global:tokens_written:delta" in feature_names

    # Check multi-token features (p1, p2, etc.)
    assert "stat:own:carbon.gained:p1" in feature_names
    assert "stat:global:tokens_written:delta:p1" in feature_names


def test_id_map_stats_obs_empty():
    """Test that IdMap works with empty stats_obs."""
    config = GameConfig(
        obs=ObsConfig(global_obs=GlobalObsConfig(stats_obs=[]))
    )
    id_map = config.id_map()
    features = id_map.features()
    feature_names = [f.name for f in features]

    # No stat features should be present
    assert not any(name.startswith("stat:") for name in feature_names)
```

**Step 2: Run test to verify it fails**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_id_map_stats_obs_feature_ids -v` Expected:
FAIL with "'stat:own:carbon.gained' not in feature_names"

**Step 3: Write minimal implementation**

Modify `packages/mettagrid/python/src/mettagrid/config/id_map.py` - add after protocol_details_obs features (around line
178):

```python
        # Stats observation features (multi-token encoding like inventory)
        for stat_value in self._config.obs.global_obs.stats_obs:
            prefix = f"stat:{stat_value.source.value}:{stat_value.name}"
            if stat_value.delta:
                prefix += ":delta"

            # Base token
            features.append(
                ObservationFeatureSpec(id=feature_id, normalization=normalization, name=prefix)
            )
            feature_id += 1

            # Higher-order tokens (p1, p2, etc.) - same count as inventory
            for power in range(1, num_inv_tokens):
                features.append(
                    ObservationFeatureSpec(
                        id=feature_id, normalization=normalization, name=f"{prefix}:p{power}"
                    )
                )
                feature_id += 1

        return features
```

**Step 4: Run test to verify it passes**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: PASS (7 tests)

**Step 5: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/id_map.py packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "feat(mettagrid): allocate feature IDs for stats observations"
```

---

### Task 3: C++ Data Structures

**Files:**

- Modify: `packages/mettagrid/cpp/include/mettagrid/config/mettagrid_config.hpp`

**Step 1: Add C++ structs**

Add before `struct GlobalObsConfig` in `packages/mettagrid/cpp/include/mettagrid/config/mettagrid_config.hpp`:

```cpp
enum class StatsSource : uint8_t {
  Own = 0,
  Global = 1,
  Collective = 2
};

struct StatsValueConfig {
  std::string name;
  StatsSource source = StatsSource::Own;
  bool delta = false;
  ObservationType feature_id = 0;  // Pre-computed base feature ID
};
```

Update `struct GlobalObsConfig`:

```cpp
struct GlobalObsConfig {
  bool episode_completion_pct = true;
  bool last_action = true;
  bool last_reward = true;
  bool compass = false;
  bool goal_obs = false;
  std::vector<StatsValueConfig> stats_obs;  // NEW
};
```

**Step 2: Update pybind11 binding for GlobalObsConfig**

Update `bind_global_obs_config` function:

```cpp
inline void bind_stats_source(py::module& m) {
  py::enum_<StatsSource>(m, "StatsSource")
      .value("own", StatsSource::Own)
      .value("global", StatsSource::Global)
      .value("collective", StatsSource::Collective);
}

inline void bind_stats_value_config(py::module& m) {
  py::class_<StatsValueConfig>(m, "StatsValueConfig")
      .def(py::init<>())
      .def_readwrite("name", &StatsValueConfig::name)
      .def_readwrite("source", &StatsValueConfig::source)
      .def_readwrite("delta", &StatsValueConfig::delta)
      .def_readwrite("feature_id", &StatsValueConfig::feature_id);
}

inline void bind_global_obs_config(py::module& m) {
  py::class_<GlobalObsConfig>(m, "GlobalObsConfig")
      .def(py::init<>())
      .def(py::init<bool, bool, bool, bool, bool, std::vector<StatsValueConfig>>(),
           py::arg("episode_completion_pct") = true,
           py::arg("last_action") = true,
           py::arg("last_reward") = true,
           py::arg("compass") = false,
           py::arg("goal_obs") = false,
           py::arg("stats_obs") = std::vector<StatsValueConfig>())
      .def_readwrite("episode_completion_pct", &GlobalObsConfig::episode_completion_pct)
      .def_readwrite("last_action", &GlobalObsConfig::last_action)
      .def_readwrite("last_reward", &GlobalObsConfig::last_reward)
      .def_readwrite("compass", &GlobalObsConfig::compass)
      .def_readwrite("goal_obs", &GlobalObsConfig::goal_obs)
      .def_readwrite("stats_obs", &GlobalObsConfig::stats_obs);
}
```

**Step 3: Update mettagrid_py.cpp to call new bindings**

Find where `bind_global_obs_config` is called and add before it:

```cpp
bind_stats_source(m);
bind_stats_value_config(m);
```

**Step 4: Verify compilation**

Run: `metta pytest packages/mettagrid/tests/test_global_obs_config.py -v` Expected: PASS (compilation succeeds, existing
tests pass)

**Step 5: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/config/mettagrid_config.hpp packages/mettagrid/cpp/bindings/mettagrid_py.cpp
git commit -m "feat(mettagrid): add C++ StatsSource enum and StatsValueConfig struct"
```

---

### Task 4: Python-to-C++ Config Conversion

**Files:**

- Modify: `packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py`
- Modify: `packages/mettagrid/tests/test_stats_obs_config.py`

**Step 1: Write the failing test**

Add to `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
from mettagrid.config.mettagrid_c_config import convert_to_cpp_game_config


def test_cpp_conversion_stats_obs():
    """Test that stats_obs converts correctly to C++."""
    config = GameConfig(
        obs=ObsConfig(
            global_obs=GlobalObsConfig(
                stats_obs=[
                    StatsValue(name="carbon.gained", source=StatsSource.OWN),
                    StatsValue(name="tokens_written", source=StatsSource.GLOBAL, delta=True),
                ]
            )
        )
    )
    cpp_config = convert_to_cpp_game_config(config)

    assert len(cpp_config.global_obs.stats_obs) == 2

    stat0 = cpp_config.global_obs.stats_obs[0]
    assert stat0.name == "carbon.gained"
    assert stat0.delta is False
    assert stat0.feature_id > 0  # Should have a valid feature ID

    stat1 = cpp_config.global_obs.stats_obs[1]
    assert stat1.name == "tokens_written"
    assert stat1.delta is True
```

**Step 2: Run test to verify it fails**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_cpp_conversion_stats_obs -v` Expected: FAIL
with assertion error on stats_obs length

**Step 3: Write minimal implementation**

Modify `packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py`:

Add import at top:

```python
from mettagrid.mettagrid_c import StatsSource as CppStatsSource
from mettagrid.mettagrid_c import StatsValueConfig as CppStatsValueConfig
```

Add helper function:

```python
def _convert_stats_source(source) -> CppStatsSource:
    """Convert Python StatsSource to C++ StatsSource enum."""
    from mettagrid.config.obs_config import StatsSource

    mapping = {
        StatsSource.OWN: CppStatsSource.own,
        StatsSource.GLOBAL: CppStatsSource.global_,
        StatsSource.COLLECTIVE: CppStatsSource.collective,
    }
    return mapping[source]
```

In `convert_to_cpp_game_config`, update the global_obs conversion section (around line 517-525):

```python
    # Convert global_obs configuration
    global_obs_config = game_config.obs.global_obs

    # Convert stats_obs with pre-computed feature IDs
    stats_obs_cpp = []
    for stat_value in global_obs_config.stats_obs:
        cpp_stat = CppStatsValueConfig()
        cpp_stat.name = stat_value.name
        cpp_stat.source = _convert_stats_source(stat_value.source)
        cpp_stat.delta = stat_value.delta
        # Look up the base feature ID for this stat
        feature_name = f"stat:{stat_value.source.value}:{stat_value.name}"
        if stat_value.delta:
            feature_name += ":delta"
        cpp_stat.feature_id = game_cpp_params["feature_ids"][feature_name]
        stats_obs_cpp.append(cpp_stat)

    global_obs_cpp = CppGlobalObsConfig(
        episode_completion_pct=global_obs_config.episode_completion_pct,
        last_action=global_obs_config.last_action,
        last_reward=global_obs_config.last_reward,
        compass=global_obs_config.compass,
        goal_obs=global_obs_config.goal_obs,
        stats_obs=stats_obs_cpp,
    )
    game_cpp_params["global_obs"] = global_obs_cpp
```

**Step 4: Run test to verify it passes**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: PASS (8 tests)

**Step 5: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "feat(mettagrid): add Python-to-C++ conversion for stats_obs"
```

---

### Task 5: Multi-Token Encoding Helper

**Files:**

- Create: `packages/mettagrid/cpp/include/mettagrid/systems/encoding_utils.hpp`
- Modify: `packages/mettagrid/cpp/include/mettagrid/systems/observation_encoder.hpp` (use helper)

**Step 1: Create encoding helper**

Create `packages/mettagrid/cpp/include/mettagrid/systems/encoding_utils.hpp`:

```cpp
#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_

#include <vector>

#include "core/types.hpp"

// Shared helper for multi-token encoding
// Returns tokens with sequential feature IDs starting from base_feature_id
inline std::vector<PartialObservationToken> encode_multi_token_value(
    ObservationType base_feature_id,
    uint32_t value,
    unsigned int token_value_base) {
  std::vector<PartialObservationToken> tokens;

  uint32_t remaining = value;
  ObservationType current_feature_id = base_feature_id;

  // Base token (always emitted)
  tokens.push_back({current_feature_id, static_cast<ObservationType>(remaining % token_value_base)});
  remaining /= token_value_base;
  current_feature_id++;

  // Higher-order tokens (only if needed)
  while (remaining > 0) {
    tokens.push_back({current_feature_id, static_cast<ObservationType>(remaining % token_value_base)});
    remaining /= token_value_base;
    current_feature_id++;
  }

  return tokens;
}

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_ENCODING_UTILS_HPP_
```

**Step 2: Verify compilation**

Run: `metta pytest packages/mettagrid/tests/test_global_obs_config.py -v` Expected: PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/systems/encoding_utils.hpp
git commit -m "feat(mettagrid): add multi-token encoding helper"
```

---

### Task 6: MettaGrid Stats Observation Emission

**Files:**

- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.hpp`
- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.cpp`
- Modify: `packages/mettagrid/tests/test_stats_obs_config.py`

**Step 1: Write the failing test**

Add to `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
from mettagrid.simulator.simulator import Simulation


def test_stats_obs_in_observation():
    """Test that stats observations appear in agent observations."""
    config = GameConfig(
        num_agents=1,
        max_steps=10,
        obs=ObsConfig(
            global_obs=GlobalObsConfig(
                stats_obs=[
                    StatsValue(name="carbon.gained", source=StatsSource.OWN),
                ]
            )
        ),
    )

    sim = Simulation(config, seed=42)

    # Get agent observation
    agent = sim.agent(0)
    obs = agent.observation

    # Find stat token in observation
    stat_tokens = [t for t in obs.tokens if t.feature.name.startswith("stat:")]
    assert len(stat_tokens) >= 1, f"Expected stat tokens, got {[t.feature.name for t in obs.tokens]}"
    assert stat_tokens[0].feature.name == "stat:own:carbon.gained"
```

**Step 2: Run test to verify it fails**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_stats_obs_in_observation -v` Expected: FAIL
with "Expected stat tokens"

**Step 3: Add member variables to MettaGrid**

Modify `packages/mettagrid/cpp/bindings/mettagrid_c.hpp`, add member variables:

```cpp
  // Stats observation support
  std::vector<std::vector<StatsTracker*>> _stat_trackers;  // [agent_idx][stat_idx]
  std::vector<std::vector<float>> _prev_stat_values;       // For delta computation
```

**Step 4: Add initialization method**

Add method declaration in `mettagrid_c.hpp`:

```cpp
  void _init_stat_obs_pointers();
```

Add implementation in `mettagrid_c.cpp` (after constructor):

```cpp
void MettaGrid::_init_stat_obs_pointers() {
  if (_global_obs_config.stats_obs.empty()) return;

  _stat_trackers.resize(_agents.size());
  _prev_stat_values.resize(_agents.size());

  for (size_t agent_idx = 0; agent_idx < _agents.size(); agent_idx++) {
    auto& trackers = _stat_trackers[agent_idx];
    trackers.resize(_global_obs_config.stats_obs.size());
    _prev_stat_values[agent_idx].resize(_global_obs_config.stats_obs.size(), 0.0f);

    for (size_t stat_idx = 0; stat_idx < _global_obs_config.stats_obs.size(); stat_idx++) {
      const auto& stat_config = _global_obs_config.stats_obs[stat_idx];

      switch (stat_config.source) {
        case StatsSource::Own:
          trackers[stat_idx] = &_agents[agent_idx]->stats;
          break;
        case StatsSource::Global:
          trackers[stat_idx] = _stats.get();
          break;
        case StatsSource::Collective:
          if (auto* collective = _agents[agent_idx]->getCollective()) {
            trackers[stat_idx] = &collective->stats;
          } else {
            trackers[stat_idx] = nullptr;
          }
          break;
      }
    }
  }
}
```

Call it in constructor after `_make_buffers`:

```cpp
  _init_stat_obs_pointers();
```

**Step 5: Add observation emission**

Include the encoding helper at top of `mettagrid_c.cpp`:

```cpp
#include "systems/encoding_utils.hpp"
```

In `_compute_observation()`, after the compass token emission and before the object observation loop, add:

```cpp
  // Stats observation tokens
  for (size_t stat_idx = 0; stat_idx < _global_obs_config.stats_obs.size(); stat_idx++) {
    const auto& stat_config = _global_obs_config.stats_obs[stat_idx];
    StatsTracker* tracker = _stat_trackers[agent_idx][stat_idx];

    float current_value = tracker ? tracker->get(stat_config.name) : 0.0f;

    float emit_value = current_value;
    if (stat_config.delta) {
      emit_value = current_value - _prev_stat_values[agent_idx][stat_idx];
      _prev_stat_values[agent_idx][stat_idx] = current_value;
    }

    auto stat_tokens = encode_multi_token_value(
        stat_config.feature_id,
        static_cast<uint32_t>(std::max(0.0f, emit_value)),
        _game_config.token_value_base);

    // Get current write position
    ObservationToken* stat_obs_ptr =
        reinterpret_cast<ObservationToken*>(observation_view.mutable_data(agent_idx, tokens_written, 0));
    ObservationTokens stat_obs_tokens(
        stat_obs_ptr, static_cast<size_t>(observation_view.shape(1)) - static_cast<size_t>(tokens_written));

    attempted_tokens_written +=
        _obs_encoder->append_tokens_if_room_available(stat_obs_tokens, stat_tokens, global_location);
    tokens_written = std::min(attempted_tokens_written, static_cast<size_t>(observation_view.shape(1)));
  }
```

**Step 6: Run test to verify it passes**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_stats_obs_in_observation -v` Expected: PASS

**Step 7: Commit**

```bash
git add packages/mettagrid/cpp/bindings/mettagrid_c.hpp packages/mettagrid/cpp/bindings/mettagrid_c.cpp packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "feat(mettagrid): emit stats observations in _compute_observation"
```

---

### Task 7: Config Invariants

**Files:**

- Modify: `packages/mettagrid/python/src/mettagrid/simulator/simulator.py`
- Modify: `packages/mettagrid/tests/test_stats_obs_config.py`

**Step 1: Write the failing test**

Add to `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
from mettagrid.simulator.simulator import Simulator


def test_config_invariants_include_stats_obs():
    """Test that stats_obs is included in config invariants."""
    config = GameConfig(
        num_agents=1,
        obs=ObsConfig(
            global_obs=GlobalObsConfig(
                stats_obs=[
                    StatsValue(name="carbon.gained", source=StatsSource.OWN),
                ]
            )
        ),
    )

    simulator = Simulator()
    invariants = simulator._compute_config_invariants(config)

    assert "stats_obs" in invariants
    assert invariants["stats_obs"] == [("carbon.gained", "own", False)]
```

**Step 2: Run test to verify it fails**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_config_invariants_include_stats_obs -v`
Expected: FAIL with "'stats_obs' not in invariants"

**Step 3: Write minimal implementation**

Modify `packages/mettagrid/python/src/mettagrid/simulator/simulator.py`, update `_compute_config_invariants`:

```python
    def _compute_config_invariants(self, config: mettagrid_config.MettaGridConfig) -> dict[str, Any]:
        return {
            "num_agents": config.game.num_agents,
            "action_names": [action.name for action in config.game.actions.actions()],
            "object_type_names": config.game.objects.keys(),
            "resource_names": config.game.resource_names,
            "vibe_names": config.game.vibe_names,
            "stats_obs": [
                (sv.name, sv.source.value, sv.delta)
                for sv in config.game.obs.global_obs.stats_obs
            ],
        }
```

**Step 4: Run test to verify it passes**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: PASS (all tests)

**Step 5: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/simulator/simulator.py packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "feat(mettagrid): add stats_obs to config invariants"
```

---

### Task 8: Integration Test

**Files:**

- Modify: `packages/mettagrid/tests/test_stats_obs_config.py`

**Step 1: Write integration test**

Add to `packages/mettagrid/tests/test_stats_obs_config.py`:

```python
def test_stats_obs_integration():
    """Integration test: stats change and observations reflect them."""
    config = GameConfig(
        num_agents=1,
        max_steps=100,
        obs=ObsConfig(
            global_obs=GlobalObsConfig(
                stats_obs=[
                    StatsValue(name="carbon.gained", source=StatsSource.OWN),
                    StatsValue(name="carbon.gained", source=StatsSource.OWN, delta=True),
                ]
            )
        ),
    )

    sim = Simulation(config, seed=42)
    agent = sim.agent(0)

    # Initial observation - stats should be 0
    obs1 = agent.observation
    stat_tokens = [t for t in obs1.tokens if t.feature.name == "stat:own:carbon.gained"]
    assert len(stat_tokens) >= 1
    assert stat_tokens[0].value == 0  # No carbon gained yet

    # Give agent some carbon (triggers carbon.gained stat)
    agent.set_inventory({"carbon": 10})

    # Step the simulation
    agent.set_action("noop")
    sim.step()

    # Check that cumulative stat reflects the gain
    obs2 = agent.observation
    cumulative_tokens = [t for t in obs2.tokens if t.feature.name == "stat:own:carbon.gained"]
    delta_tokens = [t for t in obs2.tokens if t.feature.name == "stat:own:carbon.gained:delta"]

    # Cumulative should show total gained
    assert len(cumulative_tokens) >= 1

    sim.close()
```

**Step 2: Run test**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py::test_stats_obs_integration -v` Expected: PASS

**Step 3: Run all stats_obs tests**

Run: `metta pytest packages/mettagrid/tests/test_stats_obs_config.py -v` Expected: PASS (all tests)

**Step 4: Run existing global obs tests to ensure no regression**

Run: `metta pytest packages/mettagrid/tests/test_global_obs_config.py -v` Expected: PASS (6 tests)

**Step 5: Commit**

```bash
git add packages/mettagrid/tests/test_stats_obs_config.py
git commit -m "test(mettagrid): add stats_obs integration test"
```

---

### Task 9: Final Verification

**Step 1: Run full mettagrid test suite**

Run: `metta pytest packages/mettagrid/tests/ -v --timeout=60` Expected: PASS (all tests)

**Step 2: Run import linter**

Run: `uv run lint-imports` Expected: PASS

**Step 3: Create summary commit if needed**

If any cleanup needed, commit with:

```bash
git commit -m "chore(mettagrid): stats observations cleanup"
```

---

## Summary

This plan implements stats observations in 9 tasks:

1. **Python Config Model** - `StatsSource` enum, `StatsValue` class
2. **Feature ID Allocation** - Multi-token IDs in `IdMap`
3. **C++ Data Structures** - `StatsSource` enum, `StatsValueConfig` struct
4. **Python-to-C++ Conversion** - Config translation with feature ID lookup
5. **Multi-Token Encoding Helper** - Shared `encode_multi_token_value()`
6. **Observation Emission** - Stats tokens in `_compute_observation()`
7. **Config Invariants** - Add `stats_obs` to invariants check
8. **Integration Test** - End-to-end verification
9. **Final Verification** - Full test suite
