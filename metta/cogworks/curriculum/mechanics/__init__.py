"""Game mechanics for curriculum-based training."""

from .base import GameMechanic
from .config_helpers import (
    add_initial_inventory,
    add_inventory_max_reward,
    add_inventory_reward,
    add_stat_reward,
)
from .registry import get_mechanic, get_mechanics

__all__ = [
    "GameMechanic",
    "add_initial_inventory",
    "add_inventory_max_reward",
    "add_inventory_reward",
    "add_stat_reward",
    "get_mechanic",
    "get_mechanics",
]
