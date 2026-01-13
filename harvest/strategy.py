"""Mission-specific strategies for harvest policy.

Provides strategy patterns that adapt agent behavior based on detected
mission characteristics. Each strategy encapsulates the behavioral
differences needed for different mission types.

Strategy Selection:
- TrainingFacilityStrategy: Small maps (< 200 cells), high station density
- OpenWorldStrategy: Large maps (> 10000 cells), low station density
- DefaultStrategy: Medium maps, balanced approach

Usage:
    strategy = select_strategy_for_mission(mission_profile)
    action = strategy.select_exploration_action(state, ...)
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .state import HarvestState, MissionProfile


class HarvestStrategy(ABC):
    """Abstract base class for mission-specific strategies.

    Strategies encapsulate behavioral differences for different mission types,
    allowing the main policy to remain clean while adapting to varying environments.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Strategy name for logging."""
        ...

    @abstractmethod
    def get_exploration_priority(self, state: HarvestState) -> str:
        """Determine what to prioritize during exploration.

        Args:
            state: Current agent state

        Returns:
            Priority: "stations", "extractors", "area", or "balanced"
        """
        ...

    @abstractmethod
    def should_return_to_base_for_safety(self, state: HarvestState) -> bool:
        """Check if agent should return to base for safety reasons.

        In large maps, agents may need to return periodically to avoid
        getting lost. In small maps, this is less important.

        Args:
            state: Current agent state

        Returns:
            True if should return to base
        """
        ...

    @abstractmethod
    def get_energy_reserve_for_exploration(self, state: HarvestState) -> int:
        """Get minimum energy to keep in reserve while exploring.

        Larger maps need bigger reserves to ensure return trip.

        Args:
            state: Current agent state

        Returns:
            Minimum energy to maintain
        """
        ...

    def get_max_exploration_distance(self, state: HarvestState) -> int:
        """Get maximum distance to explore from known base.

        Args:
            state: Current agent state

        Returns:
            Max Manhattan distance from nearest charger
        """
        # Default: scale with energy
        return max(20, state.energy - 30)


class TrainingFacilityStrategy(HarvestStrategy):
    """Strategy for small, dense training facility maps.

    Characteristics:
    - Small map (typically 13x13 = 169 cells)
    - High station density (all stations visible quickly)
    - Short travel distances
    - Stations usually near spawn

    Behavior adjustments:
    - Prioritize finding all stations quickly
    - Don't worry about energy reserves
    - Aggressive exploration (small area to cover)
    - Never need to return to base for safety
    """

    @property
    def name(self) -> str:
        return "TrainingFacility"

    def get_exploration_priority(self, state: HarvestState) -> str:
        """In training facility, prioritize finding all stations first."""
        # If we don't have all stations, find them
        stations_found = sum(1 for s in state.discovery.stations.values() if s is not None)
        if stations_found < 3:
            return "stations"

        # If we have stations but not all extractors, find those
        total_extractors = sum(len(e) for e in state.discovery.extractors.values())
        if total_extractors < 4:  # Need at least one of each type
            return "extractors"

        return "balanced"

    def should_return_to_base_for_safety(self, state: HarvestState) -> bool:
        """Never need to return for safety in small maps."""
        return False

    def get_energy_reserve_for_exploration(self, state: HarvestState) -> int:
        """Minimal reserve needed in small maps."""
        return 15  # Just enough to reach charger

    def get_max_exploration_distance(self, state: HarvestState) -> int:
        """Can explore entire map in small maps."""
        return 50  # More than enough for training facility


class OpenWorldStrategy(HarvestStrategy):
    """Strategy for large, sparse open world maps.

    Characteristics:
    - Large map (100x100+ = 10000+ cells)
    - Low station density (stations far apart)
    - Long travel distances
    - Risk of getting lost without landmarks

    Behavior adjustments:
    - Prioritize area coverage
    - Maintain significant energy reserves
    - Conservative exploration (avoid getting stranded)
    - Periodic return to base to avoid drift
    """

    @property
    def name(self) -> str:
        return "OpenWorld"

    def get_exploration_priority(self, state: HarvestState) -> str:
        """In open world, prioritize area coverage for resources."""
        # If low on discovered extractors, prioritize finding more
        total_extractors = sum(len(e) for e in state.discovery.extractors.values())
        if total_extractors < 8:  # Need more extractors in large maps
            return "extractors"

        # Otherwise, cover area to find resources
        return "area"

    def should_return_to_base_for_safety(self, state: HarvestState) -> bool:
        """Return to base periodically to avoid getting lost."""
        # Return if we've been exploring for too long without good position fix
        if state.steps_since_last_triangulation > 50:
            return True

        # Return if energy is getting low
        if state.energy < 60:
            return True

        return False

    def get_energy_reserve_for_exploration(self, state: HarvestState) -> int:
        """Need significant reserves in large maps."""
        # Reserve enough to return from max exploration distance
        charger_pos = state.discovery.stations.get("charger")
        if charger_pos:
            current_distance = abs(state.row - charger_pos[0]) + abs(state.col - charger_pos[1])
            return max(40, current_distance + 20)
        return 50  # Conservative when charger unknown

    def get_max_exploration_distance(self, state: HarvestState) -> int:
        """Limit exploration distance to ensure safe return."""
        # Don't explore too far from charger
        return min(80, state.energy - 40)


class DefaultStrategy(HarvestStrategy):
    """Default strategy for medium-sized maps.

    Balanced approach suitable for most missions.
    """

    @property
    def name(self) -> str:
        return "Default"

    def get_exploration_priority(self, state: HarvestState) -> str:
        """Balanced priority - find what's needed."""
        stations_found = sum(1 for s in state.discovery.stations.values() if s is not None)
        if stations_found < 3:
            return "stations"

        total_extractors = sum(len(e) for e in state.discovery.extractors.values())
        if total_extractors < 4:
            return "extractors"

        return "balanced"

    def should_return_to_base_for_safety(self, state: HarvestState) -> bool:
        """Return if significantly far from base with low energy."""
        if state.energy < 40:
            charger_pos = state.discovery.stations.get("charger")
            if charger_pos:
                distance = abs(state.row - charger_pos[0]) + abs(state.col - charger_pos[1])
                if distance > state.energy - 20:
                    return True
        return False

    def get_energy_reserve_for_exploration(self, state: HarvestState) -> int:
        """Moderate reserves for medium maps."""
        return 30


def select_strategy_for_mission(profile: Optional[MissionProfile]) -> HarvestStrategy:
    """Select appropriate strategy based on mission profile.

    Args:
        profile: Mission profile with detected characteristics

    Returns:
        Strategy instance appropriate for the mission
    """
    if profile is None:
        return DefaultStrategy()

    # Use estimated_total_cells and station_density for classification
    total_cells = profile.estimated_total_cells
    density = profile.station_density

    # Training Facility: small, dense
    if total_cells > 0 and total_cells < 500 and density > 5.0:
        return TrainingFacilityStrategy()

    # Open World: large, sparse
    if total_cells > 5000 or (profile.map_size == "large" and density < 1.0):
        return OpenWorldStrategy()

    # Also check max_station_distance as indicator
    if profile.max_station_distance > 50:
        return OpenWorldStrategy()

    # Default for everything else
    return DefaultStrategy()
