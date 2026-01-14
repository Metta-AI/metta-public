"""Discovery state manager for harvest agents.

Centralizes all mutations to DiscoveryState to ensure consistent state
transitions and make the discovery lifecycle explicit.

Categories of state managed:
1. Station discovery - stations (assembler, chest, charger), discovered_chargers
2. Extractor management - extractors, used_extractors, blocked_extractors, blacklisted_extractors
3. Resource tracking - found_resource_types, scarce_resources, heart_recipe
4. Charger tracking - charger_info
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .state import ChargerInfo, DiscoveryState, ExtractorRevisit, Position
    from .types import ExtractorInfo


class DiscoveryStateManager:
    """Centralizes discovery state mutations.

    Instead of directly mutating state.discovery fields from multiple files,
    this manager provides explicit methods for each state transition.
    This makes the discovery lifecycle clearer and prevents inconsistent
    state combinations.
    """

    # =========================================================================
    # STATION MANAGEMENT
    # =========================================================================

    @staticmethod
    def set_station(
        discovery: DiscoveryState,
        station_type: str,
        position: Position,
        mark_certain: bool = True,
    ) -> None:
        """Set a station position.

        When a station is visually confirmed (e.g., seen in observation),
        setting it automatically clears the uncertainty flag, restoring
        confidence in its position.

        Args:
            discovery: Discovery state
            station_type: "assembler", "chest", or "charger"
            position: Station position
            mark_certain: If True, clear uncertainty flag (default: True)
        """
        if station_type == "assembler":
            discovery.stations.assembler = position
            if mark_certain:
                discovery.stations.assembler_uncertain = False
        elif station_type == "chest":
            discovery.stations.chest = position
            if mark_certain:
                discovery.stations.chest_uncertain = False
        elif station_type == "charger":
            discovery.stations.charger = position
            if mark_certain:
                discovery.stations.charger_uncertain = False
        else:
            raise ValueError(f"Unknown station type: {station_type}")

    @staticmethod
    def clear_station(discovery: DiscoveryState, station_type: str) -> None:
        """Clear a station position.

        Args:
            discovery: Discovery state
            station_type: "assembler", "chest", or "charger"
        """
        if station_type == "assembler":
            discovery.stations.assembler = None
        elif station_type == "chest":
            discovery.stations.chest = None
        elif station_type == "charger":
            discovery.stations.charger = None

    @staticmethod
    def mark_all_stations_uncertain(discovery: DiscoveryState) -> None:
        """Mark all station positions as uncertain due to position drift.

        CRITICAL: Don't clear positions! Keep them for approximate navigation.
        The agent can still navigate toward uncertain positions and re-discover
        landmarks visually. This is FAR better than forgetting them entirely.

        Used when position drift is detected and landmarks are suspect.

        Args:
            discovery: Discovery state
        """
        # Mark all known stations as uncertain (but keep their positions!)
        if discovery.stations.assembler is not None:
            discovery.stations.assembler_uncertain = True
        if discovery.stations.chest is not None:
            discovery.stations.chest_uncertain = True
        if discovery.stations.charger is not None:
            discovery.stations.charger_uncertain = True

        # Clear alternate observations since position is unreliable
        discovery.station_alternate_observations["assembler"].clear()
        discovery.station_alternate_observations["chest"].clear()

    @staticmethod
    def clear_all_stations(discovery: DiscoveryState) -> None:
        """Clear all station positions (DEPRECATED - use mark_all_stations_uncertain instead).

        LEGACY METHOD: This method is deprecated. Use mark_all_stations_uncertain()
        to preserve positions instead of deleting them.

        Args:
            discovery: Discovery state
        """
        discovery.stations.assembler = None
        discovery.stations.chest = None
        discovery.stations.charger = None
        discovery.stations.assembler_uncertain = False
        discovery.stations.chest_uncertain = False
        discovery.stations.charger_uncertain = False
        discovery.station_alternate_observations["assembler"].clear()
        discovery.station_alternate_observations["chest"].clear()

    @staticmethod
    def add_alternate_observation(
        discovery: DiscoveryState,
        station_type: str,
        position: Position,
    ) -> int:
        """Add an alternate station observation for position verification.

        Args:
            discovery: Discovery state
            station_type: "assembler" or "chest"
            position: Observed position

        Returns:
            Current observation count for this position
        """
        if station_type in discovery.station_alternate_observations:
            alt_obs = discovery.station_alternate_observations[station_type]
            alt_obs[position] = alt_obs.get(position, 0) + 1
            return alt_obs[position]
        return 0

    @staticmethod
    def clear_alternate_observations(discovery: DiscoveryState, station_type: str) -> None:
        """Clear alternate observations for a station type.

        Args:
            discovery: Discovery state
            station_type: "assembler" or "chest"
        """
        if station_type in discovery.station_alternate_observations:
            discovery.station_alternate_observations[station_type].clear()

    # =========================================================================
    # CHARGER MANAGEMENT
    # =========================================================================

    @staticmethod
    def register_charger(
        discovery: DiscoveryState,
        position: Position,
        charger_info: "ChargerInfo",
    ) -> None:
        """Register a discovered charger.

        Note: discovered_chargers is derived from charger_info.keys(),
        so adding to charger_info automatically updates discovered_chargers.

        Args:
            discovery: Discovery state
            position: Charger position
            charger_info: ChargerInfo object
        """
        discovery.charger_info[position] = charger_info

        # Set as primary charger if none set
        if discovery.stations.charger is None:
            discovery.stations.charger = position

    @staticmethod
    def record_charger_approach(
        discovery: DiscoveryState,
        position: Position,
        step_count: int,
        charger_info_class: type,
    ) -> None:
        """Record an approach to a charger.

        Args:
            discovery: Discovery state
            position: Charger position
            step_count: Current step number
            charger_info_class: ChargerInfo class for creating new instances
        """
        if position not in discovery.charger_info:
            discovery.charger_info[position] = charger_info_class(position=position)

        discovery.charger_info[position].times_approached += 1
        discovery.charger_info[position].last_attempt_step = step_count

    @staticmethod
    def record_charger_success(
        discovery: DiscoveryState,
        position: Position,
        charger_info_class: type,
    ) -> None:
        """Record successful use of a charger.

        Args:
            discovery: Discovery state
            position: Charger position
            charger_info_class: ChargerInfo class for creating new instances
        """
        if position not in discovery.charger_info:
            discovery.charger_info[position] = charger_info_class(position=position)

        discovery.charger_info[position].times_successfully_used += 1

    @staticmethod
    def clear_charger_info(discovery: DiscoveryState) -> None:
        """Clear all charger tracking info.

        Used when position drift invalidates charger locations.

        Args:
            discovery: Discovery state
        """
        discovery.charger_info.clear()

    # =========================================================================
    # EXTRACTOR MANAGEMENT
    # =========================================================================

    @staticmethod
    def add_extractor(
        discovery: DiscoveryState,
        resource_type: str,
        extractor: "ExtractorInfo",
    ) -> None:
        """Add a discovered extractor.

        Args:
            discovery: Discovery state
            resource_type: "carbon", "oxygen", "germanium", or "silicon"
            extractor: ExtractorInfo object
        """
        discovery.extractors[resource_type].append(extractor)
        discovery.found_resource_types.add(resource_type)

    @staticmethod
    def mark_extractor_used(discovery: DiscoveryState, position: Position) -> None:
        """Mark an extractor as used (depleted).

        Args:
            discovery: Discovery state
            position: Extractor position
        """
        discovery.used_extractors.add(position)

    @staticmethod
    def mark_extractor_blocked(
        discovery: DiscoveryState,
        position: Position,
        step_count: int,
    ) -> None:
        """Mark an extractor as temporarily blocked.

        Args:
            discovery: Discovery state
            position: Extractor position
            step_count: Step when blocked
        """
        discovery.blocked_extractors[position] = step_count

    @staticmethod
    def unblock_extractor(discovery: DiscoveryState, position: Position) -> None:
        """Remove extractor from blocked list.

        Args:
            discovery: Discovery state
            position: Extractor position
        """
        if position in discovery.blocked_extractors:
            del discovery.blocked_extractors[position]

    @staticmethod
    def blacklist_extractor(
        discovery: DiscoveryState,
        position: Position,
        step_count: int,
    ) -> None:
        """Blacklist an extractor (longer-term block).

        Args:
            discovery: Discovery state
            position: Extractor position
            step_count: Step when blacklisted
        """
        discovery.blacklisted_extractors[position] = step_count

    @staticmethod
    def unblacklist_extractor(discovery: DiscoveryState, position: Position) -> None:
        """Remove extractor from blacklist.

        Args:
            discovery: Discovery state
            position: Extractor position
        """
        if position in discovery.blacklisted_extractors:
            del discovery.blacklisted_extractors[position]

    @staticmethod
    def record_extraction_attempt(
        discovery: DiscoveryState,
        position: Position,
    ) -> int:
        """Record an extraction attempt and return new count.

        Args:
            discovery: Discovery state
            position: Extractor position

        Returns:
            New attempt count
        """
        current = discovery.extraction_attempts.get(position, 0)
        discovery.extraction_attempts[position] = current + 1
        return current + 1

    @staticmethod
    def clear_extraction_attempts(discovery: DiscoveryState, position: Position) -> None:
        """Clear extraction attempts for a position.

        Args:
            discovery: Discovery state
            position: Extractor position
        """
        if position in discovery.extraction_attempts:
            del discovery.extraction_attempts[position]

    @staticmethod
    def clear_all_extractors(discovery: DiscoveryState) -> None:
        """Clear all extractor data.

        Used when position drift invalidates extractor locations.

        Args:
            discovery: Discovery state
        """
        discovery.extractors = {
            "carbon": [],
            "oxygen": [],
            "germanium": [],
            "silicon": [],
        }

    # =========================================================================
    # RESOURCE TRACKING
    # =========================================================================

    @staticmethod
    def mark_resource_found(discovery: DiscoveryState, resource_type: str) -> None:
        """Mark a resource type as discovered.

        Args:
            discovery: Discovery state
            resource_type: Resource type name
        """
        discovery.found_resource_types.add(resource_type)

    @staticmethod
    def update_scarce_resources(
        discovery: DiscoveryState,
        scarce_set: set[str],
    ) -> set[str]:
        """Update the set of scarce resources.

        Args:
            discovery: Discovery state
            scarce_set: New set of scarce resources

        Returns:
            Set of newly scarce resources
        """
        previous = discovery.scarce_resources.copy()
        discovery.scarce_resources = scarce_set
        return scarce_set - previous

    @staticmethod
    def set_heart_recipe(
        discovery: DiscoveryState,
        recipe: Optional[dict[str, int]],
    ) -> None:
        """Set the heart crafting recipe.

        Args:
            discovery: Discovery state
            recipe: Recipe dict mapping resource to amount
        """
        discovery.heart_recipe = recipe

    @staticmethod
    def update_inventory_snapshot(
        discovery: DiscoveryState,
        snapshot: dict[str, int],
    ) -> None:
        """Update the last inventory snapshot.

        Args:
            discovery: Discovery state
            snapshot: Inventory snapshot dict
        """
        discovery.last_inventory_snapshot = snapshot

    # =========================================================================
    # COMPOUND OPERATIONS
    # =========================================================================

    @staticmethod
    def reset_on_drift(discovery: DiscoveryState) -> None:
        """Reset discovery state when position drift is detected.

        CRITICAL CHANGE: Mark stations as UNCERTAIN instead of clearing them!
        This allows the agent to navigate toward approximate positions and
        re-discover landmarks visually, which is essential for large maps.

        Args:
            discovery: Discovery state
        """
        DiscoveryStateManager.clear_all_extractors(discovery)
        DiscoveryStateManager.mark_all_stations_uncertain(discovery)  # Changed from clear_all_stations
        DiscoveryStateManager.clear_charger_info(discovery)

    @staticmethod
    def add_assembler_to_discovered(discovery: DiscoveryState, position: Position) -> None:
        """Add a position to the discovered assemblers set.

        Args:
            discovery: Discovery state
            position: Assembler position
        """
        discovery.discovered_assemblers.add(position)

    @staticmethod
    def remove_assembler_from_discovered(discovery: DiscoveryState, position: Position) -> None:
        """Remove a position from the discovered assemblers set.

        Args:
            discovery: Discovery state
            position: Assembler position
        """
        if position in discovery.discovered_assemblers:
            discovery.discovered_assemblers.remove(position)

    @staticmethod
    def add_chest_to_discovered(discovery: DiscoveryState, position: Position) -> None:
        """Add a position to the discovered chests set.

        Args:
            discovery: Discovery state
            position: Chest position
        """
        discovery.discovered_chests.add(position)

    @staticmethod
    def add_extractor_to_revisit(
        discovery: DiscoveryState,
        position: Position,
        revisit_info: "ExtractorRevisit",
    ) -> None:
        """Add an extractor to the revisit queue.

        Args:
            discovery: Discovery state
            position: Extractor position
            revisit_info: ExtractorRevisit object
        """
        discovery.extractors_to_revisit[position] = revisit_info
