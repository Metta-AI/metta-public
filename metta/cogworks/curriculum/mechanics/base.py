"""Base class for game mechanics in the curriculum system."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Literal

if TYPE_CHECKING:
    from mettagrid.config.mettagrid_config import MettaGridConfig


@dataclass
class GameMechanic:
    """A game mechanic that can be promoted by the curriculum.

    Attributes:
        name: Unique identifier for this mechanic (e.g., "attack", "collect_ore")
        stat_keys: Stats keys to read from episode stats (e.g., ["agent.attack_count"])
        threshold: Graduation threshold - mechanic is learned when usage exceeds this
        use_more_fn: Function that modifies config to encourage this mechanic's usage
        aggregation: How to combine multiple stat keys (sum, mean, max, min)
    """

    name: str
    stat_keys: list[str]
    threshold: float
    use_more_fn: Callable[["MettaGridConfig"], "MettaGridConfig"]
    aggregation: Literal["sum", "mean", "max", "min"] = "sum"

    def use_amount(self, stats: dict) -> float:
        """Extract usage metric from episode stats.

        Args:
            stats: Episode stats dictionary with nested keys like {"agent": {"attack_count": 5}}

        Returns:
            Aggregated usage value
        """
        values = []
        for key in self.stat_keys:
            value = self._get_nested_stat(stats, key)
            if value is not None:
                values.append(value)

        if not values:
            return 0.0

        if self.aggregation == "sum":
            return sum(values)
        elif self.aggregation == "mean":
            return sum(values) / len(values)
        elif self.aggregation == "max":
            return max(values)
        elif self.aggregation == "min":
            return min(values)
        return 0.0

    def _get_nested_stat(self, stats: dict, key: str) -> float | None:
        """Get a nested stat value using dot notation.

        Args:
            stats: Nested stats dictionary
            key: Dot-separated key like "agent.attack_count"

        Returns:
            The stat value or None if not found
        """
        parts = key.split(".")
        current = stats
        for part in parts:
            if isinstance(current, dict) and part in current:
                current = current[part]
            else:
                return None
        return float(current) if isinstance(current, (int, float)) else None

    def use_more(self, config: "MettaGridConfig") -> "MettaGridConfig":
        """Return a modified config that encourages this mechanic's usage.

        Args:
            config: Base environment configuration

        Returns:
            Modified configuration with rewards/setup to encourage this mechanic
        """
        return self.use_more_fn(deepcopy(config))
