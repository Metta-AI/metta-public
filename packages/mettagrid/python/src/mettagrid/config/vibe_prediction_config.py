"""Vibe prediction configuration.

Agents can predict future events/states by setting vibes. When predictions
match, agents receive rewards scaled logarithmically by prediction lead time.
"""

from typing import Annotated, Literal, Union

from pydantic import Discriminator, Field, Tag

from mettagrid.base_config import Config


class VibePredictionRule(Config):
    """Base class for vibe prediction rules."""

    base_reward: float = Field(default=1.0, description="Reward when prediction matches")
    max_horizon: int = Field(default=100, description="Max steps for logarithmic decay")


class EventPredictionRule(VibePredictionRule):
    """Triggers when a stat changes by at least min_delta."""

    rule_type: Literal["event"] = "event"
    stat: str = Field(description="Stat to monitor, e.g., 'carbon.gained'")
    min_delta: float = Field(default=0, description="Minimum change to trigger")


class RangePredictionRule(VibePredictionRule):
    """Triggers while stat is within range."""

    rule_type: Literal["range"] = "range"
    stat: str = Field(description="Stat to monitor, e.g., 'carbon.amount'")
    min_value: float | None = Field(default=None, description="Stat must be > min_value")
    max_value: float | None = Field(default=None, description="Stat must be < max_value")


class EndStatePredictionRule(VibePredictionRule):
    """Evaluated once at episode end."""

    rule_type: Literal["end_state"] = "end_state"
    stat: str = Field(description="Stat to check at episode end")
    min_value: float | None = Field(default=None, description="Stat must be > min_value")
    max_value: float | None = Field(default=None, description="Stat must be < max_value")


def _get_rule_discriminator(v: dict | VibePredictionRule) -> str:
    """Discriminator function for VibePredictionRule subclasses."""
    if isinstance(v, dict):
        return v.get("rule_type", "event")
    return getattr(v, "rule_type", "event")


# Union type with discriminator for proper deserialization
AnyVibePredictionRule = Annotated[
    Union[
        Annotated[EventPredictionRule, Tag("event")],
        Annotated[RangePredictionRule, Tag("range")],
        Annotated[EndStatePredictionRule, Tag("end_state")],
    ],
    Discriminator(_get_rule_discriminator),
]
