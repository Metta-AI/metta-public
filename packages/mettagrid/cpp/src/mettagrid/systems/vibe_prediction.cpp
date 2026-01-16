#include "systems/vibe_prediction.hpp"

#include <cmath>

#include "objects/agent.hpp"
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

  std::visit(
      [&](auto&& rule) {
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
      },
      rule_it->second);

  // Reset timestamp on trigger
  if (triggered) {
    agent.vibe_set_step = current_step;

    // Track stats
    const std::string& vibe_name = std::to_string(agent.vibe);
    agent.stats.add("vibe_prediction.reward", reward);
    agent.stats.add("vibe_prediction." + vibe_name + ".reward", reward);
    agent.stats.incr("vibe_prediction." + vibe_name + ".triggered");
  }

  update_prev_stats(agent.stats);
  return reward;
}

void VibePredictionEvaluator::update_prev_stats(const StatsTracker& stats) {
  // Only track stats that are used in EventRules
  for (const auto& [vibe_id, rule] : rules) {
    std::visit(
        [&](auto&& r) {
          using T = std::decay_t<decltype(r)>;
          if constexpr (std::is_same_v<T, EventRule>) {
            prev_stats[r.stat] = stats.get(r.stat);
          }
        },
        rule);
  }
}
