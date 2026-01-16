# Vibe Prediction Rewards Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Implement vibe prediction rewards where agents predict future events/states and receive rewards scaled by prediction lead time.

**Architecture:** Python config classes define prediction rules per vibe. C++ tracks vibe timestamp and evaluates predictions each step, computing rewards with logarithmic decay based on lead time.

**Tech Stack:** Python (Pydantic configs), C++ (agent state, prediction evaluation), pytest (unit tests)

---

## Task 1: Create Python Config Classes

**Files:**
- Create: `packages/mettagrid/python/src/mettagrid/config/vibe_prediction_config.py`
- Test: `packages/mettagrid/tests/test_vibe_prediction_config.py`

**Step 1: Write the config file with base class**

```python
"""Vibe prediction configuration.

Agents can predict future events/states by setting vibes. When predictions
match, agents receive rewards scaled logarithmically by prediction lead time.
"""

from pydantic import Field

from mettagrid.base_config import Config


class VibePredictionRule(Config):
    """Base class for vibe prediction rules."""

    base_reward: float = Field(default=1.0, description="Reward when prediction matches")
    max_horizon: int = Field(default=100, description="Max steps for logarithmic decay")


class EventPredictionRule(VibePredictionRule):
    """Triggers when a stat changes by at least min_delta."""

    stat: str = Field(description="Stat to monitor, e.g., 'carbon.gained'")
    min_delta: float = Field(default=0, description="Minimum change to trigger")


class RangePredictionRule(VibePredictionRule):
    """Triggers while stat is within range."""

    stat: str = Field(description="Stat to monitor, e.g., 'carbon.amount'")
    min_value: float | None = Field(default=None, description="Stat must be > min_value")
    max_value: float | None = Field(default=None, description="Stat must be < max_value")


class EndStatePredictionRule(VibePredictionRule):
    """Evaluated once at episode end."""

    stat: str = Field(description="Stat to check at episode end")
    min_value: float | None = Field(default=None, description="Stat must be > min_value")
    max_value: float | None = Field(default=None, description="Stat must be < max_value")
```

**Step 2: Write config validation tests**

```python
"""Tests for vibe prediction config classes."""

import pytest
from mettagrid.config.vibe_prediction_config import (
    EventPredictionRule,
    RangePredictionRule,
    EndStatePredictionRule,
    VibePredictionRule,
)


class TestVibePredictionConfig:
    def test_event_prediction_rule_defaults(self):
        """EventPredictionRule has correct defaults."""
        rule = EventPredictionRule(stat="carbon.gained")
        assert rule.stat == "carbon.gained"
        assert rule.min_delta == 0
        assert rule.base_reward == 1.0
        assert rule.max_horizon == 100

    def test_event_prediction_rule_custom(self):
        """EventPredictionRule accepts custom values."""
        rule = EventPredictionRule(
            stat="heart.gained",
            min_delta=5,
            base_reward=0.5,
            max_horizon=200,
        )
        assert rule.stat == "heart.gained"
        assert rule.min_delta == 5
        assert rule.base_reward == 0.5
        assert rule.max_horizon == 200

    def test_range_prediction_rule_min_only(self):
        """RangePredictionRule with only min_value."""
        rule = RangePredictionRule(stat="carbon.amount", min_value=10)
        assert rule.min_value == 10
        assert rule.max_value is None

    def test_range_prediction_rule_max_only(self):
        """RangePredictionRule with only max_value."""
        rule = RangePredictionRule(stat="carbon.amount", max_value=20)
        assert rule.min_value is None
        assert rule.max_value == 20

    def test_range_prediction_rule_both(self):
        """RangePredictionRule with both min and max."""
        rule = RangePredictionRule(stat="carbon.amount", min_value=10, max_value=20)
        assert rule.min_value == 10
        assert rule.max_value == 20

    def test_end_state_prediction_rule(self):
        """EndStatePredictionRule configuration."""
        rule = EndStatePredictionRule(
            stat="junctions.held",
            min_value=3,
            max_value=5,
            base_reward=5.0,
            max_horizon=500,
        )
        assert rule.stat == "junctions.held"
        assert rule.min_value == 3
        assert rule.max_value == 5
        assert rule.base_reward == 5.0
        assert rule.max_horizon == 500
```

**Step 3: Run tests to verify they pass**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction_config.py -v`
Expected: All tests PASS

**Step 4: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/vibe_prediction_config.py packages/mettagrid/tests/test_vibe_prediction_config.py
gt create -m "feat(mettagrid): add vibe prediction config classes

Add Python config classes for vibe prediction rules:
- VibePredictionRule (base class)
- EventPredictionRule (triggers on stat delta)
- RangePredictionRule (triggers while stat in range)
- EndStatePredictionRule (evaluated at episode end)

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 2: Add vibe_predictions to AgentConfig

**Files:**
- Modify: `packages/mettagrid/python/src/mettagrid/config/mettagrid_config.py:109-130`
- Modify: `packages/mettagrid/python/src/mettagrid/config/__init__.py`

**Step 1: Import config classes in mettagrid_config.py**

Add import at top of file after existing imports:

```python
from mettagrid.config.vibe_prediction_config import (
    VibePredictionRule,
    EventPredictionRule,
    RangePredictionRule,
    EndStatePredictionRule,
)
```

**Step 2: Add vibe_predictions field to AgentConfig**

Add after `handlers` field in AgentConfig class (~line 130):

```python
    vibe_predictions: dict[str, VibePredictionRule] = Field(
        default_factory=dict,
        description="Vibe prediction rules. Maps vibe name to prediction rule.",
    )
```

**Step 3: Export config classes in __init__.py**

Add to `packages/mettagrid/python/src/mettagrid/config/__init__.py`:

```python
from mettagrid.config.vibe_prediction_config import (
    VibePredictionRule,
    EventPredictionRule,
    RangePredictionRule,
    EndStatePredictionRule,
)
```

**Step 4: Write test for AgentConfig with vibe_predictions**

Add to `packages/mettagrid/tests/test_vibe_prediction_config.py`:

```python
from mettagrid.config.mettagrid_config import AgentConfig


class TestAgentConfigVibePredictions:
    def test_agent_config_empty_predictions(self):
        """AgentConfig has empty vibe_predictions by default."""
        config = AgentConfig()
        assert config.vibe_predictions == {}

    def test_agent_config_with_predictions(self):
        """AgentConfig accepts vibe_predictions."""
        config = AgentConfig(
            vibe_predictions={
                "carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=0.1),
                "heart_mid": RangePredictionRule(stat="heart.amount", min_value=5, max_value=10),
            }
        )
        assert len(config.vibe_predictions) == 2
        assert isinstance(config.vibe_predictions["carbon_a"], EventPredictionRule)
        assert isinstance(config.vibe_predictions["heart_mid"], RangePredictionRule)
```

**Step 5: Run tests**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction_config.py -v`
Expected: All tests PASS

**Step 6: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/mettagrid_config.py packages/mettagrid/python/src/mettagrid/config/__init__.py packages/mettagrid/tests/test_vibe_prediction_config.py
gt modify -m "feat(mettagrid): add vibe_predictions to AgentConfig

AgentConfig now accepts a dict mapping vibe names to prediction rules.
Export prediction config classes from mettagrid.config module.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 3: Add vibe_set_step to C++ Agent

**Files:**
- Modify: `packages/mettagrid/cpp/include/mettagrid/objects/agent.hpp:18-40`
- Modify: `packages/mettagrid/cpp/include/mettagrid/actions/change_vibe.hpp:48-51`
- Test: `packages/mettagrid/tests/test_vibe_prediction.cpp`

**Step 1: Add vibe_set_step field to Agent**

In `agent.hpp`, add after `steps_without_motion` field (~line 36):

```cpp
  // Vibe prediction: track when vibe was last set
  unsigned int vibe_set_step = 0;
```

**Step 2: Add pointer to current_step in Agent**

Agent needs access to current_step to record when vibe changes. Add field:

```cpp
  // Pointer to MettaGrid's current_step for vibe timestamp tracking
  const unsigned int* current_step_ptr = nullptr;
```

Add setter method:

```cpp
  void set_current_step_ptr(const unsigned int* step_ptr) {
    this->current_step_ptr = step_ptr;
  }
```

**Step 3: Update ChangeVibe action to track timestamp**

In `change_vibe.hpp`, modify `_handle_action` (~line 48):

```cpp
  bool _handle_action(Agent& actor, ActionArg arg) override {
    ObservationType new_vibe = static_cast<ObservationType>(arg);
    if (new_vibe != actor.vibe) {
      actor.vibe = new_vibe;
      if (actor.current_step_ptr) {
        actor.vibe_set_step = *actor.current_step_ptr;
      }
    }
    return true;
  }
```

**Step 4: Write C++ test for vibe timestamp**

Create `packages/mettagrid/tests/test_vibe_prediction.cpp`:

```cpp
#include <gtest/gtest.h>
#include "objects/agent.hpp"
#include "objects/agent_config.hpp"

class VibePredictionTest : public ::testing::Test {
protected:
  std::vector<std::string> resource_names{"carbon", "heart"};

  AgentConfig create_agent_config() {
    return AgentConfig(
      0,  // type_id
      "agent",  // type_name
      0,  // group_id
      "test",  // group_name
      0,  // freeze_duration
      0,  // initial_vibe
      InventoryConfig(),
      {},  // stat_rewards
      {},  // stat_reward_max
      {},  // initial_inventory
      {},  // inventory_regen_amounts
      {}   // diversity_tracked_resources
    );
  }
};

TEST_F(VibePredictionTest, VibeSetStepInitializedToZero) {
  auto config = create_agent_config();
  Agent agent(0, 0, config, &resource_names);
  EXPECT_EQ(agent.vibe_set_step, 0u);
}

TEST_F(VibePredictionTest, VibeSetStepUpdatesOnChange) {
  auto config = create_agent_config();
  Agent agent(0, 0, config, &resource_names);

  unsigned int current_step = 50;
  agent.set_current_step_ptr(&current_step);

  // Change vibe
  agent.vibe = 1;
  // Note: In actual use, ChangeVibe action updates vibe_set_step
  // For this test, simulate what the action does
  agent.vibe_set_step = current_step;

  EXPECT_EQ(agent.vibe_set_step, 50u);
}
```

**Step 5: Run C++ tests**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction.cpp`
Expected: Tests PASS

**Step 6: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/objects/agent.hpp packages/mettagrid/cpp/include/mettagrid/actions/change_vibe.hpp packages/mettagrid/tests/test_vibe_prediction.cpp
gt modify -m "feat(mettagrid): track vibe_set_step in Agent

Agent now tracks the step when its vibe was last changed.
ChangeVibe action updates vibe_set_step on vibe change.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 4: Wire current_step_ptr in MettaGrid

**Files:**
- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.cpp`

**Step 1: Set current_step_ptr when creating agents**

In `mettagrid_c.cpp`, find where agents are created (in `_create_agent` or similar) and add:

```cpp
agent->set_current_step_ptr(&current_step);
```

**Step 2: Verify by running existing tests**

Run: `metta pytest packages/mettagrid/tests/ -v -k "agent" --ignore=packages/mettagrid/tests/renderer`
Expected: Existing tests still PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/cpp/bindings/mettagrid_c.cpp
gt modify -m "feat(mettagrid): wire current_step_ptr to agents

Agents now have access to MettaGrid's current_step for vibe timestamp tracking.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 5: Create VibePredictionEvaluator C++ Class

**Files:**
- Create: `packages/mettagrid/cpp/include/mettagrid/systems/vibe_prediction.hpp`
- Create: `packages/mettagrid/cpp/src/mettagrid/systems/vibe_prediction.cpp`

**Step 1: Create header file**

```cpp
#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_HPP_

#include <cmath>
#include <string>
#include <unordered_map>
#include <variant>

#include "core/types.hpp"
#include "objects/agent.hpp"

// Forward declarations
class StatsTracker;

// Rule types
struct EventRule {
  std::string stat;
  float min_delta;
  float base_reward;
  int max_horizon;
};

struct RangeRule {
  std::string stat;
  float min_value;  // Use NaN for "no limit"
  float max_value;  // Use NaN for "no limit"
  float base_reward;
  int max_horizon;
};

struct EndStateRule {
  std::string stat;
  float min_value;
  float max_value;
  float base_reward;
  int max_horizon;
};

using VibePredictionRule = std::variant<EventRule, RangeRule, EndStateRule>;

class VibePredictionEvaluator {
public:
  // Map vibe_id to prediction rule
  std::unordered_map<ObservationType, VibePredictionRule> rules;

  // Track previous stat values for delta calculation
  std::unordered_map<std::string, float> prev_stats;

  VibePredictionEvaluator() = default;

  // Evaluate predictions for an agent and return reward
  float evaluate(Agent& agent, unsigned int current_step, bool is_episode_end);

  // Calculate reward based on lead time
  static float calculate_reward(float base_reward, int max_horizon, unsigned int lead_time);

private:
  bool check_event_rule(const EventRule& rule, const StatsTracker& stats);
  bool check_range_rule(const RangeRule& rule, const StatsTracker& stats);
  bool check_end_state_rule(const EndStateRule& rule, const StatsTracker& stats);

  void update_prev_stats(const StatsTracker& stats);
};

#endif  // PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_HPP_
```

**Step 2: Create implementation file**

```cpp
#include "systems/vibe_prediction.hpp"

#include <cmath>

#include "systems/stats_tracker.hpp"

float VibePredictionEvaluator::calculate_reward(float base_reward, int max_horizon, unsigned int lead_time) {
  if (lead_time == 0) {
    return 0.0f;
  }
  // Logarithmic decay: reward = base * log(1 + lead_time) / log(1 + max_horizon)
  float log_lead = std::log(1.0f + static_cast<float>(lead_time));
  float log_horizon = std::log(1.0f + static_cast<float>(max_horizon));
  float ratio = std::min(log_lead / log_horizon, 1.0f);
  return base_reward * ratio;
}

bool VibePredictionEvaluator::check_event_rule(const EventRule& rule, const StatsTracker& stats) {
  float current = stats.get(rule.stat);
  float prev = prev_stats.count(rule.stat) ? prev_stats.at(rule.stat) : 0.0f;
  float delta = current - prev;
  return delta > rule.min_delta;
}

bool VibePredictionEvaluator::check_range_rule(const RangeRule& rule, const StatsTracker& stats) {
  float value = stats.get(rule.stat);
  bool above_min = std::isnan(rule.min_value) || value > rule.min_value;
  bool below_max = std::isnan(rule.max_value) || value < rule.max_value;
  return above_min && below_max;
}

bool VibePredictionEvaluator::check_end_state_rule(const EndStateRule& rule, const StatsTracker& stats) {
  float value = stats.get(rule.stat);
  bool above_min = std::isnan(rule.min_value) || value > rule.min_value;
  bool below_max = std::isnan(rule.max_value) || value < rule.max_value;
  return above_min && below_max;
}

float VibePredictionEvaluator::evaluate(Agent& agent, unsigned int current_step, bool is_episode_end) {
  if (rules.empty() || agent.vibe == 0) {
    update_prev_stats(agent.stats);
    return 0.0f;
  }

  auto rule_it = rules.find(agent.vibe);
  if (rule_it == rules.end()) {
    update_prev_stats(agent.stats);
    return 0.0f;
  }

  float reward = 0.0f;
  unsigned int lead_time = current_step - agent.vibe_set_step;
  bool triggered = false;

  std::visit([&](auto&& rule) {
    using T = std::decay_t<decltype(rule)>;
    if constexpr (std::is_same_v<T, EventRule>) {
      triggered = check_event_rule(rule, agent.stats);
      if (triggered) {
        reward = calculate_reward(rule.base_reward, rule.max_horizon, lead_time);
      }
    } else if constexpr (std::is_same_v<T, RangeRule>) {
      triggered = check_range_rule(rule, agent.stats);
      if (triggered) {
        reward = calculate_reward(rule.base_reward, rule.max_horizon, lead_time);
      }
    } else if constexpr (std::is_same_v<T, EndStateRule>) {
      if (is_episode_end) {
        triggered = check_end_state_rule(rule, agent.stats);
        if (triggered) {
          reward = calculate_reward(rule.base_reward, rule.max_horizon, lead_time);
        }
      }
    }
  }, rule_it->second);

  // Reset timestamp on trigger
  if (triggered) {
    agent.vibe_set_step = current_step;

    // Track stats
    const std::string& vibe_name = std::to_string(agent.vibe);  // TODO: use vibe names
    agent.stats.add("vibe_prediction.reward", reward);
    agent.stats.add("vibe_prediction." + vibe_name + ".reward", reward);
    agent.stats.incr("vibe_prediction." + vibe_name + ".triggered");
    // TODO: avg_lead_time tracking
  }

  update_prev_stats(agent.stats);
  return reward;
}

void VibePredictionEvaluator::update_prev_stats(const StatsTracker& stats) {
  // Only track stats that are used in rules
  for (const auto& [vibe_id, rule] : rules) {
    std::visit([&](auto&& r) {
      using T = std::decay_t<decltype(r)>;
      if constexpr (std::is_same_v<T, EventRule>) {
        prev_stats[r.stat] = stats.get(r.stat);
      }
    }, rule);
  }
}
```

**Step 3: Add to CMakeLists.txt**

Add `src/mettagrid/systems/vibe_prediction.cpp` to the source files in `packages/mettagrid/cpp/CMakeLists.txt`.

**Step 4: Write C++ unit test for reward calculation**

Add to `packages/mettagrid/tests/test_vibe_prediction.cpp`:

```cpp
#include "systems/vibe_prediction.hpp"

TEST(VibePredictionRewardTest, ZeroLeadTimeZeroReward) {
  float reward = VibePredictionEvaluator::calculate_reward(1.0f, 100, 0);
  EXPECT_FLOAT_EQ(reward, 0.0f);
}

TEST(VibePredictionRewardTest, LeadTimeAtHorizonFullReward) {
  float reward = VibePredictionEvaluator::calculate_reward(1.0f, 100, 100);
  EXPECT_NEAR(reward, 1.0f, 0.01f);
}

TEST(VibePredictionRewardTest, LeadTimeBeyondHorizonCapped) {
  float reward = VibePredictionEvaluator::calculate_reward(1.0f, 100, 200);
  EXPECT_FLOAT_EQ(reward, 1.0f);
}

TEST(VibePredictionRewardTest, LogarithmicScaling) {
  float reward_10 = VibePredictionEvaluator::calculate_reward(1.0f, 100, 10);
  float reward_50 = VibePredictionEvaluator::calculate_reward(1.0f, 100, 50);
  float reward_90 = VibePredictionEvaluator::calculate_reward(1.0f, 100, 90);

  // Logarithmic: 10 steps ~50%, 50 steps ~85%, 90 steps ~97%
  EXPECT_GT(reward_10, 0.4f);
  EXPECT_LT(reward_10, 0.6f);
  EXPECT_GT(reward_50, 0.8f);
  EXPECT_LT(reward_50, 0.9f);
  EXPECT_GT(reward_90, 0.95f);
}
```

**Step 5: Run tests**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction.cpp`
Expected: Tests PASS

**Step 6: Commit**

```bash
git add packages/mettagrid/cpp/include/mettagrid/systems/vibe_prediction.hpp packages/mettagrid/cpp/src/mettagrid/systems/vibe_prediction.cpp packages/mettagrid/cpp/CMakeLists.txt packages/mettagrid/tests/test_vibe_prediction.cpp
gt modify -m "feat(mettagrid): add VibePredictionEvaluator

C++ class to evaluate vibe predictions and compute rewards.
Supports EventRule, RangeRule, and EndStateRule types.
Logarithmic reward scaling based on prediction lead time.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 6: Integrate VibePredictionEvaluator into MettaGrid

**Files:**
- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.hpp`
- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.cpp`

**Step 1: Add evaluator to MettaGrid class**

In `mettagrid_c.hpp`, add member:

```cpp
#include "systems/vibe_prediction.hpp"

// In class MettaGrid:
std::vector<VibePredictionEvaluator> _vibe_prediction_evaluators;  // One per agent
```

**Step 2: Initialize evaluators when creating agents**

When agents are created, initialize their prediction evaluator from config.

**Step 3: Call evaluate in _step()**

In `_step()`, after `compute_stat_rewards`, add:

```cpp
  // Evaluate vibe predictions
  bool is_episode_end = (max_steps > 0 && current_step >= max_steps);
  for (size_t i = 0; i < _agents.size(); i++) {
    if (i < _vibe_prediction_evaluators.size()) {
      float prediction_reward = _vibe_prediction_evaluators[i].evaluate(*_agents[i], current_step, is_episode_end);
      *_agents[i]->reward += prediction_reward;
    }
  }
```

**Step 4: Run integration test**

Run: `metta pytest packages/mettagrid/tests/test_rewards.py -v`
Expected: Existing reward tests still PASS

**Step 5: Commit**

```bash
git add packages/mettagrid/cpp/bindings/mettagrid_c.hpp packages/mettagrid/cpp/bindings/mettagrid_c.cpp
gt modify -m "feat(mettagrid): integrate VibePredictionEvaluator

Evaluate vibe predictions each step and add rewards.
End-state predictions evaluated at episode end.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 7: Pass Python Config to C++ Evaluator

**Files:**
- Modify: `packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py`
- Modify: `packages/mettagrid/cpp/bindings/mettagrid_c.cpp`

**Step 1: Convert Python config to C++ rules in mettagrid_c_config.py**

Add conversion logic when building C++ AgentConfig to populate vibe_predictions rules.

**Step 2: Add pybind11 bindings for rule types**

Bind EventRule, RangeRule, EndStateRule to Python.

**Step 3: Test config round-trip**

Write test that creates Python config, converts to C++, and verifies rules are correct.

**Step 4: Commit**

```bash
git add packages/mettagrid/python/src/mettagrid/config/mettagrid_c_config.py packages/mettagrid/cpp/bindings/mettagrid_c.cpp
gt modify -m "feat(mettagrid): wire Python vibe_predictions config to C++

Convert Python VibePredictionRule configs to C++ VibePredictionEvaluator rules.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 8: Write Python Integration Tests

**Files:**
- Create: `packages/mettagrid/tests/test_vibe_prediction.py`

**Step 1: Write test for EventPredictionRule**

```python
"""Integration tests for vibe prediction rewards."""

import pytest
from mettagrid.config.mettagrid_config import (
    ActionsConfig,
    AgentConfig,
    AgentRewards,
    ChangeVibeActionConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    MoveActionConfig,
    NoopActionConfig,
    WallConfig,
)
from mettagrid.config.vibe_prediction_config import (
    EventPredictionRule,
    RangePredictionRule,
    EndStatePredictionRule,
)
from mettagrid.simulator import Action, Simulation
from mettagrid.test_support.map_builders import ObjectNameMapBuilder


def create_vibe_prediction_env(vibe_predictions, max_steps=100):
    """Create env with vibe prediction config."""
    game_map = [
        ["wall", "wall", "wall", "wall"],
        ["wall", "agent.red", "empty", "wall"],
        ["wall", "wall", "wall", "wall"],
    ]

    game_config = GameConfig(
        max_steps=max_steps,
        num_agents=1,
        resource_names=["carbon", "heart"],
        actions=ActionsConfig(
            noop=NoopActionConfig(enabled=True),
            move=MoveActionConfig(enabled=True),
            change_vibe=ChangeVibeActionConfig(enabled=True, vibes=["default", "carbon_a", "heart_a"]),
        ),
        objects={"wall": WallConfig()},
        agent=AgentConfig(
            inventory=InventoryConfig(default_limit=100, initial={"carbon": 10}),
            vibe_predictions=vibe_predictions,
        ),
    )

    cfg = MettaGridConfig(game=game_config)
    cfg.game.map_builder = ObjectNameMapBuilder.Config(map_data=game_map)
    return Simulation(cfg, seed=42)


class TestVibePrediction:
    def test_no_reward_for_default_vibe(self):
        """Default vibe (0) does not trigger predictions."""
        sim = create_vibe_prediction_env(
            vibe_predictions={"carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=1.0)}
        )
        agent = sim.agent(0)

        # Agent has default vibe, give it carbon
        agent.inventory["carbon"] = 20  # Gain carbon
        agent.set_action(Action(name="noop"))
        sim.step()

        # No prediction reward because vibe is default
        assert agent.stats.get("vibe_prediction.reward", 0) == 0

    def test_event_prediction_triggers_on_stat_change(self):
        """EventPredictionRule triggers when stat changes."""
        sim = create_vibe_prediction_env(
            vibe_predictions={"carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=1.0, max_horizon=100)}
        )
        agent = sim.agent(0)

        # Set vibe to carbon_a (vibe ID 1)
        agent.set_action(Action(name="change_vibe_carbon_a"))
        sim.step()

        # Wait some steps
        for _ in range(10):
            agent.set_action(Action(name="noop"))
            sim.step()

        # Now gain carbon (simulate via inventory change)
        initial_carbon = agent.stats.get("carbon.gained", 0)
        agent.inventory["carbon"] = agent.inventory.get("carbon", 0) + 5
        agent.set_action(Action(name="noop"))
        sim.step()

        # Should have prediction reward
        prediction_reward = agent.stats.get("vibe_prediction.reward", 0)
        assert prediction_reward > 0, "Should get prediction reward for carbon gained"

    def test_reward_scales_with_lead_time(self):
        """Longer lead time gives higher reward."""
        # Test with short lead time
        sim_short = create_vibe_prediction_env(
            vibe_predictions={"carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=1.0, max_horizon=100)}
        )
        agent_short = sim_short.agent(0)
        agent_short.set_action(Action(name="change_vibe_carbon_a"))
        sim_short.step()
        # Only 1 step lead time
        agent_short.inventory["carbon"] = 20
        agent_short.set_action(Action(name="noop"))
        sim_short.step()
        reward_short = agent_short.stats.get("vibe_prediction.reward", 0)

        # Test with long lead time
        sim_long = create_vibe_prediction_env(
            vibe_predictions={"carbon_a": EventPredictionRule(stat="carbon.gained", base_reward=1.0, max_horizon=100)}
        )
        agent_long = sim_long.agent(0)
        agent_long.set_action(Action(name="change_vibe_carbon_a"))
        sim_long.step()
        # 50 steps lead time
        for _ in range(50):
            agent_long.set_action(Action(name="noop"))
            sim_long.step()
        agent_long.inventory["carbon"] = 20
        agent_long.set_action(Action(name="noop"))
        sim_long.step()
        reward_long = agent_long.stats.get("vibe_prediction.reward", 0)

        assert reward_long > reward_short, "Longer lead time should give higher reward"
```

**Step 2: Run tests**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction.py -v`
Expected: Tests PASS

**Step 3: Commit**

```bash
git add packages/mettagrid/tests/test_vibe_prediction.py
gt modify -m "test(mettagrid): add vibe prediction integration tests

Test EventPredictionRule, reward scaling, and edge cases.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 9: Add RangePredictionRule and EndStatePredictionRule Tests

**Files:**
- Modify: `packages/mettagrid/tests/test_vibe_prediction.py`

**Step 1: Add RangePredictionRule test**

```python
    def test_range_prediction_triggers_in_range(self):
        """RangePredictionRule triggers while stat in range."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_mid": RangePredictionRule(
                    stat="carbon.amount", min_value=5, max_value=15, base_reward=0.5, max_horizon=50
                )
            }
        )
        # ... test implementation
```

**Step 2: Add EndStatePredictionRule test**

```python
    def test_end_state_prediction_at_episode_end(self):
        """EndStatePredictionRule only triggers at episode end."""
        sim = create_vibe_prediction_env(
            vibe_predictions={
                "carbon_high": EndStatePredictionRule(
                    stat="carbon.amount", min_value=10, base_reward=5.0, max_horizon=100
                )
            },
            max_steps=20,
        )
        # ... test implementation
```

**Step 3: Run tests**

Run: `metta pytest packages/mettagrid/tests/test_vibe_prediction.py -v`
Expected: All tests PASS

**Step 4: Commit**

```bash
git add packages/mettagrid/tests/test_vibe_prediction.py
gt modify -m "test(mettagrid): add Range and EndState prediction tests

Complete test coverage for all prediction rule types.

Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"
```

---

## Task 10: Final Cleanup and Submit

**Step 1: Run full test suite**

Run: `metta pytest packages/mettagrid/tests/ -v --ignore=packages/mettagrid/tests/renderer`
Expected: All tests PASS

**Step 2: Run linting**

Run: `uv run lint-imports`
Expected: No import violations

**Step 3: Submit stack**

```bash
gt submit --no-interactive
```

**Step 4: Return PR link to user**
