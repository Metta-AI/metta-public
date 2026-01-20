"""Event configuration for timestep-based events.

Events allow applying mutations to filtered objects at specific timesteps.
This provides a declarative way to define game events like periodic effects,
timed triggers, or scripted scenarios.

Example:
    EventConfig(
        name="periodic_damage",
        timesteps=periodic(start=100, period=50, end=1000),
        filters=[TagFilter(name="type", value="enemy")],
        mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"hp": -10})]
    )
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field

from mettagrid.base_config import Config
from mettagrid.config.filter_config import AnyFilter, typeTag
from mettagrid.config.mutation_config import AnyMutation


def periodic(start: int, period: int, end: Optional[int] = None) -> list[int]:
    """Generate periodic timesteps.

    Args:
        start: First timestep to fire
        period: Interval between firings
        end: Last timestep to fire (inclusive). If None, generates up to 100000.

    Returns:
        List of timesteps
    """
    if period <= 0:
        raise ValueError(f"period must be positive, got {period}")
    if end is None:
        end = 100000
    return list(range(start, end + 1, period))


def once(timestep: int) -> list[int]:
    """Generate a single timestep event.

    Args:
        timestep: The timestep to fire

    Returns:
        List containing single timestep
    """
    return [timestep]


class EventConfig(Config):
    """Configuration for a timestep-based event.

    Events fire at specified timesteps, applying mutations to all objects
    that pass the filters. Each event automatically logs a stat when it fires.

    Attributes:
        name: Unique name for this event (used in stat logging as event.<name>)
        target_tag: Tag to select targets from TagIndex (use typeTag() helper)
        timesteps: List of timesteps when this event fires
        filters: List of filters to select target objects (all must pass)
        mutations: List of mutations to apply to matching objects
        max_targets: Maximum number of targets to apply mutations to (0 = unlimited, default 1)

    Example:
        EventConfig(
            name="damage_agents",
            target_tag=typeTag("agent"),  # Select all agents from TagIndex
            timesteps=periodic(100, 50),
            filters=[isNotAlignedToActor()],  # Then filter
            mutations=[ResourceDeltaMutation(target=EntityTarget.TARGET, deltas={"hp": -10})]
        )
    """

    name: str = Field(description="Unique name for this event")
    target_tag: str = Field(
        description="Tag to select targets from TagIndex (use typeTag() helper)",
    )
    timesteps: list[int] = Field(
        default_factory=list,
        description="List of timesteps when this event fires",
    )
    filters: list[AnyFilter] = Field(
        default_factory=list,
        description="Filters to select target objects (all must pass)",
    )
    mutations: list[AnyMutation] = Field(
        default_factory=list,
        description="Mutations to apply to matching objects",
    )
    max_targets: int = Field(
        default=1,
        ge=0,
        description="Maximum number of targets to apply mutations to (0 = unlimited)",
    )


# Re-export for convenience
__all__ = [
    "EventConfig",
    "periodic",
    "once",
    "typeTag",  # Re-exported from filter_config
]
