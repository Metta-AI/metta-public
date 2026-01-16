#ifndef PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_HPP_
#define PACKAGES_METTAGRID_CPP_INCLUDE_METTAGRID_SYSTEMS_VIBE_PREDICTION_HPP_

#include <cmath>
#include <string>
#include <unordered_map>

#include "core/types.hpp"
#include "systems/vibe_prediction_types.hpp"

// Forward declarations
class Agent;
class StatsTracker;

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
