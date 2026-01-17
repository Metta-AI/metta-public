"""Helper functions for modifying MettaGridConfig to encourage mechanics."""

from __future__ import annotations

from copy import deepcopy
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mettagrid.config.mettagrid_config import MettaGridConfig


def add_stat_reward(config: "MettaGridConfig", stat_key: str, amount: float) -> "MettaGridConfig":
    """Add a reward for a stat.

    Args:
        config: Environment configuration
        stat_key: Stat key to reward (e.g., "attack_count")
        amount: Reward amount per unit of stat

    Returns:
        Modified configuration
    """
    config = deepcopy(config)
    if config.game.agent.rewards.stats is None:
        config.game.agent.rewards.stats = {}
    config.game.agent.rewards.stats[stat_key] = amount
    return config


def add_inventory_reward(config: "MettaGridConfig", resource: str, amount: float) -> "MettaGridConfig":
    """Add a reward for holding a resource.

    Args:
        config: Environment configuration
        resource: Resource name (e.g., "ore_red")
        amount: Reward amount per unit held

    Returns:
        Modified configuration
    """
    config = deepcopy(config)
    if config.game.agent.rewards.inventory is None:
        config.game.agent.rewards.inventory = {}
    config.game.agent.rewards.inventory[resource] = amount
    return config


def add_inventory_max_reward(config: "MettaGridConfig", resource: str, amount: float) -> "MettaGridConfig":
    """Add a bonus reward for reaching inventory capacity.

    Args:
        config: Environment configuration
        resource: Resource name
        amount: Bonus reward at capacity

    Returns:
        Modified configuration
    """
    config = deepcopy(config)
    if config.game.agent.rewards.inventory_max is None:
        config.game.agent.rewards.inventory_max = {}
    config.game.agent.rewards.inventory_max[resource] = amount
    return config


def add_initial_inventory(config: "MettaGridConfig", resource: str, amount: int) -> "MettaGridConfig":
    """Give agents starting resources.

    Args:
        config: Environment configuration
        resource: Resource name
        amount: Starting amount

    Returns:
        Modified configuration
    """
    config = deepcopy(config)
    if config.game.agent.inventory.initial is None:
        config.game.agent.inventory.initial = {}
    config.game.agent.inventory.initial[resource] = amount
    return config
