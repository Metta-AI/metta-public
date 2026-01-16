"""Tests for vibe prediction config classes."""

from mettagrid.config.mettagrid_config import AgentConfig
from mettagrid.config.vibe_prediction_config import (
    EndStatePredictionRule,
    EventPredictionRule,
    RangePredictionRule,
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
