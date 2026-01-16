# Stats Observations Design

## Overview

Add the ability to include agent stats as global observations in MettaGrid. Agents can observe their own stats, global
game stats, or their collective's stats. Values use multi-token encoding (like inventory) to preserve precision for
large values.

## Config Model

### Python (`obs_config.py`)

```python
from enum import Enum

class StatsSource(Enum):
    OWN = "own"           # Agent's personal stats
    GLOBAL = "global"     # Game-level stats from StatsTracker
    COLLECTIVE = "collective"  # Agent's collective stats

class StatsValue(Config):
    name: str                              # Stat key, e.g. "carbon.gained"
    source: StatsSource = StatsSource.OWN
    delta: bool = False                    # True = per-step change, False = cumulative

class GlobalObsConfig(Config):
    episode_completion_pct: bool = True
    last_action: bool = True
    last_reward: bool = True
    compass: bool = False
    goal_obs: bool = False
    stats_obs: list[StatsValue] = Field(default_factory=list)
```

### Usage Example

```python
global_obs=GlobalObsConfig(
    stats_obs=[
        StatsValue(name="carbon.gained", source=StatsSource.OWN),
        StatsValue(name="carbon.lost", source=StatsSource.OWN, delta=True),
        StatsValue(name="aligned.assembler.held", source=StatsSource.COLLECTIVE),
        StatsValue(name="tokens_written", source=StatsSource.GLOBAL),
    ]
)
```

## Feature ID Allocation

Feature IDs are allocated in `IdMap._compute_features()` using multi-token encoding.

```python
# After existing features...

token_value_base = self._config.obs.token_value_base
num_stat_tokens = num_inventory_tokens_needed(65535, token_value_base)
normalization = float(token_value_base)

for stat_value in self._config.obs.global_obs.stats_obs:
    prefix = f"stat:{stat_value.source.value}:{stat_value.name}"
    if stat_value.delta:
        prefix += ":delta"

    # Base token
    features.append(ObservationFeatureSpec(id=feature_id, normalization=normalization, name=prefix))
    feature_id += 1

    # Higher-order tokens (p1, p2, etc.)
    for power in range(1, num_stat_tokens):
        features.append(ObservationFeatureSpec(
            id=feature_id, normalization=normalization, name=f"{prefix}:p{power}"
        ))
        feature_id += 1
```

Feature name examples:

- `stat:own:carbon.gained` (base token)
- `stat:own:carbon.gained:p1` (higher-order token)
- `stat:own:carbon.lost:delta` (delta variant)
- `stat:collective:aligned.assembler.held`

## C++ Data Structures

### `mettagrid_config.hpp`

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
    ObservationType feature_id;  // Pre-computed base feature ID
};

struct GlobalObsConfig {
    bool episode_completion_pct = true;
    bool last_action = true;
    bool last_reward = true;
    bool compass = false;
    bool goal_obs = false;
    std::vector<StatsValueConfig> stats_obs;
};
```

### MettaGrid Member Variables

```cpp
// Pre-computed stat tracker pointers per agent per stat config
// Indexed by [agent_idx][stat_config_idx]
std::vector<std::vector<StatsTracker*>> _stat_trackers;

// For delta computation - previous values
std::vector<std::vector<float>> _prev_stat_values;
```

## Shared Multi-Token Encoding Helper

### `observation_encoder.hpp`

```cpp
inline std::vector<PartialObservationToken> encode_multi_token_value(
    ObservationType base_feature_id,
    uint32_t value,
    unsigned int token_value_base
) {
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
```

## Pointer Initialization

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

## Observation Emission

In `_compute_observation()`, after existing global tokens:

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
        _token_value_base
    );

    attempted_tokens_written += _obs_encoder->append_tokens_if_room_available(
        agent_obs_tokens, stat_tokens, global_location);
}
```

## Python-to-C++ Conversion

In `mettagrid_c_config.py`:

```python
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

global_obs_cpp.stats_obs = stats_obs_cpp
```

## Pybind11 Bindings

```cpp
py::enum_<StatsSource>(m, "StatsSource")
    .value("own", StatsSource::Own)
    .value("global", StatsSource::Global)
    .value("collective", StatsSource::Collective);

py::class_<StatsValueConfig>(m, "StatsValueConfig")
    .def(py::init<>())
    .def_readwrite("name", &StatsValueConfig::name)
    .def_readwrite("source", &StatsValueConfig::source)
    .def_readwrite("delta", &StatsValueConfig::delta)
    .def_readwrite("feature_id", &StatsValueConfig::feature_id);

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
```

## Config Invariants

In `simulator.py` `_compute_config_invariants()`:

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

## Files to Modify

1. `packages/mettagrid/python/src/mettagrid/config/obs_config.py` - Add `StatsSource`, `StatsValue`, update
   `GlobalObsConfig`
2. `packages/mettagrid/python/src/mettagrid/config/id_map.py` - Add feature ID allocation for stats
3. `packages/mettagrid/cpp/include/mettagrid/config/mettagrid_config.hpp` - Add C++ `StatsSource`, `StatsValueConfig`,
   update `GlobalObsConfig`
4. `packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py` - Add Python-to-C++ conversion
5. `packages/mettagrid/cpp/bindings/mettagrid_c.cpp` - Add pointer initialization, observation emission
6. `packages/mettagrid/cpp/include/mettagrid/systems/observation_encoder.hpp` - Add shared `encode_multi_token_value()`
   helper
7. `packages/mettagrid/cpp/bindings/mettagrid_py.cpp` - Add pybind11 bindings
8. `packages/mettagrid/python/src/mettagrid/simulator/simulator.py` - Update config invariants
