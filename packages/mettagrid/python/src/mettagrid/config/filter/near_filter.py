"""Near filter configuration and helper functions."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from mettagrid.config.filter.filter import Filter, HandlerTarget, InnerFilter


class NearFilter(Filter):
    """Filter that checks if target is within radius of an object matching inner filters.

    This is useful for proximity-based mechanics. The filter passes if:
    - Target is within the specified radius of an object that passes ALL inner filters

    Examples:
        isNear(isAlignedTo("clips"), radius=2)  # Near objects aligned to clips
        isNear(hasTag("type:junction"), radius=3)  # Near junctions
    """

    filter_type: Literal["near"] = "near"
    target: HandlerTarget = Field(
        default=HandlerTarget.TARGET,
        description="Entity to check the filter against",
    )
    inner_filters: list[InnerFilter] = Field(
        default_factory=list,
        description="Filters that nearby objects must pass (all must match)",
    )
    radius: int = Field(default=1, description="Chebyshev distance (square radius) to check")


# ===== Helper Filter Functions =====


def isNear(inner_filter: InnerFilter, radius: int = 1) -> NearFilter:
    """Filter: target is within radius of an object matching the inner filter.

    This is useful for proximity-based mechanics. The filter passes if:
    - Target is within radius tiles of an object that passes the inner filter

    Examples:
        isNear(isAlignedTo("clips"), radius=2)  # Near clips-aligned objects
        isNear(hasTag("type:junction"), radius=3)  # Near junctions

    Args:
        inner_filter: Filter that nearby objects must pass
        radius: Chebyshev distance (square radius) to check
    """
    return NearFilter(inner_filters=[inner_filter], radius=radius)
