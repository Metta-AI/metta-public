"""Registry of game mechanics for curriculum training."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .base import GameMechanic
from .config_helpers import add_initial_inventory, add_inventory_reward, add_stat_reward

if TYPE_CHECKING:
    from mettagrid.config.mettagrid_config import MettaGridConfig


def _attack_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage attack usage."""
    config = add_stat_reward(config, "attack_count", 0.1)
    # Ensure agents have lasers to attack with
    config = add_initial_inventory(config, "laser", 5)
    return config


def _transfer_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage transfer usage."""
    config = add_stat_reward(config, "transfer_count", 0.1)
    return config


def _collect_ore_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage ore collection."""
    config = add_inventory_reward(config, "ore_red", 0.1)
    return config


def _collect_battery_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage battery collection."""
    config = add_inventory_reward(config, "battery_red", 0.2)
    return config


def _use_assembler_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage assembler usage."""
    config = add_stat_reward(config, "assembler_use_count", 0.2)
    # Provide starting resources for assembler
    config = add_initial_inventory(config, "ore_red", 5)
    return config


def _deposit_heart_use_more(config: "MettaGridConfig") -> "MettaGridConfig":
    """Encourage heart deposits to chests."""
    # Reward having hearts (which requires assembly)
    config = add_inventory_reward(config, "heart", 0.5)
    return config


# Default mechanics registry
MECHANICS: list[GameMechanic] = [
    # === Movement & Basic Actions ===
    GameMechanic(
        name="move",
        stat_keys=["agent.move_count"],
        threshold=10.0,  # Should move at least 10 times per episode
        use_more_fn=lambda cfg: add_stat_reward(cfg, "move_count", 0.01),
    ),
    # === Combat ===
    GameMechanic(
        name="attack",
        stat_keys=["agent.attack_count"],
        threshold=0.5,  # At least 0.5 attacks per agent per episode
        use_more_fn=_attack_use_more,
    ),
    # === Resource Transfer ===
    GameMechanic(
        name="transfer",
        stat_keys=["agent.transfer_count"],
        threshold=0.3,
        use_more_fn=_transfer_use_more,
    ),
    # === Resource Collection ===
    GameMechanic(
        name="collect_ore",
        stat_keys=["agent.ore_red.gained"],
        threshold=2.0,
        use_more_fn=_collect_ore_use_more,
    ),
    GameMechanic(
        name="collect_battery",
        stat_keys=["agent.battery_red.gained"],
        threshold=1.0,
        use_more_fn=_collect_battery_use_more,
    ),
    # === Assembler Usage ===
    GameMechanic(
        name="use_assembler",
        stat_keys=["game.assembler.uses"],
        threshold=1.0,
        use_more_fn=_use_assembler_use_more,
    ),
    # === Heart Economy ===
    GameMechanic(
        name="deposit_heart",
        stat_keys=["game.chest.heart.deposited"],
        threshold=0.5,
        use_more_fn=_deposit_heart_use_more,
    ),
]


def get_mechanics() -> list[GameMechanic]:
    """Get the default list of game mechanics.

    Returns:
        List of GameMechanic objects
    """
    return MECHANICS.copy()


def get_mechanic(name: str) -> GameMechanic | None:
    """Get a mechanic by name.

    Args:
        name: Mechanic name

    Returns:
        GameMechanic or None if not found
    """
    for m in MECHANICS:
        if m.name == name:
            return m
    return None
