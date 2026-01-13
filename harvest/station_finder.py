"""Station and extractor finding for harvest agents.

Locates stations (chargers, assemblers, chests) and resource extractors
in observations and on the map. Provides filtering and selection logic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from mettagrid.simulator.interface import AgentObservation

    from .state import HarvestState
    from .types import ExtractorInfo


class StationFinder:
    """Finds stations and extractors in observations and on the map.

    Provides methods to:
    - Find objects in current observation
    - Find objects on discovered map
    - Select best extractor (nearest, ready, unused)
    - Select best charger (nearest, reliable)
    """

    def __init__(self, obs_hr: int, obs_wr: int, logger):
        """Initialize station finder.

        Args:
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            logger: Logger instance
        """
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._logger = logger

    def find_in_observation(
        self,
        obs: AgentObservation,
        tag_names: dict[int, str],
        object_type: str,
        current_pos: tuple[int, int],
    ) -> Optional[tuple[int, int]]:
        """Find an object in current observation.

        Args:
            obs: Current observation
            tag_names: Mapping of tag IDs to names
            object_type: Type of object to find ("charger", "assembler", "chest", etc.)
            current_pos: Agent's current position

        Returns:
            World position of object, or None if not found
        """
        if not obs.tokens:
            return None

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()

            if object_type.lower() in tag_name:
                obs_r, obs_c = tok.location

                # Convert to world position
                world_r = obs_r - self._obs_hr + current_pos[0]
                world_c = obs_c - self._obs_wr + current_pos[1]

                return (world_r, world_c)

        return None

    def find_nearest_charger(
        self,
        state: HarvestState,
        current_pos: tuple[int, int],
        prefer_reliable: bool = True,
    ) -> Optional[tuple[int, int]]:
        """Find nearest charger, optionally filtering by reliability.

        Args:
            state: Agent state
            current_pos: Current position
            prefer_reliable: If True, prefer chargers with good success rate

        Returns:
            Position of nearest suitable charger, or None
        """
        if not state.discovery.discovered_chargers:
            return state.discovery.stations.get("charger")

        # Filter chargers by reliability if requested
        candidates = state.discovery.discovered_chargers

        if prefer_reliable:
            reliable_chargers = [
                pos
                for pos in candidates
                if pos in state.discovery.charger_info and state.discovery.charger_info[pos].is_reliable
            ]

            # If we have reliable chargers, only consider those
            if reliable_chargers:
                candidates = reliable_chargers

        # Find nearest
        nearest = min(
            candidates,
            key=lambda pos: abs(pos[0] - current_pos[0]) + abs(pos[1] - current_pos[1]),
            default=None,
        )

        return nearest

    def find_best_extractor(
        self, state: HarvestState, resource_type: str, current_pos: tuple[int, int]
    ) -> Optional[ExtractorInfo]:
        """Find best extractor for a resource type.

        Selection criteria (in priority order):
        1. Not depleted (remaining_uses > 0)
        2. Not on cooldown (cooldown_remaining == 0)
        3. Not already used (if single-use)
        4. Nearest (Manhattan distance)

        Args:
            state: Agent state
            resource_type: Resource to extract
            current_pos: Current position

        Returns:
            Best extractor, or None if no suitable extractors
        """
        extractors = state.discovery.extractors.get(resource_type, [])

        if not extractors:
            return None

        # Filter out depleted extractors
        available = [
            ext
            for ext in extractors
            if not ext.clipped and ext.position not in state.discovery.used_extractors
        ]

        if not available:
            return None

        # Prefer ready extractors (not on cooldown)
        ready = [ext for ext in available if ext.cooldown_remaining == 0]

        # If we have ready extractors, choose from those
        candidates = ready if ready else available

        # Find nearest
        best = min(
            candidates,
            key=lambda ext: abs(ext.position[0] - current_pos[0])
            + abs(ext.position[1] - current_pos[1]),
            default=None,
        )

        return best

    def count_available_extractors(
        self, state: HarvestState, resource_type: str
    ) -> int:
        """Count available (not depleted) extractors for a resource.

        Args:
            state: Agent state
            resource_type: Resource type

        Returns:
            Number of available extractors
        """
        extractors = state.discovery.extractors.get(resource_type, [])

        available = [
            ext
            for ext in extractors
            if not ext.clipped and ext.position not in state.discovery.used_extractors
        ]

        return len(available)

    def get_extractor_at_position(
        self, state: HarvestState, position: tuple[int, int]
    ) -> Optional[ExtractorInfo]:
        """Get extractor at a specific position.

        Args:
            state: Agent state
            position: Position to check

        Returns:
            Extractor at position, or None
        """
        for resource_type in ["carbon", "oxygen", "germanium", "silicon"]:
            for extractor in state.discovery.extractors[resource_type]:
                if extractor.position == position:
                    return extractor

        return None

    def mark_extractor_used(self, state: HarvestState, extractor: ExtractorInfo):
        """Mark an extractor as used.

        Args:
            state: Agent state
            extractor: Extractor to mark
        """
        extractor.times_used += 1
        extractor.last_seen_step = state.step_count

        # If extractor is depleted, mark it
        if extractor.clipped or extractor.remaining_uses == 0:
            state.discovery.used_extractors.add(extractor.position)
            self._logger.info(
                f"  EXTRACTOR: Marked {extractor.resource_type} extractor at "
                f"{extractor.position} as depleted"
            )

    def update_extractor_from_observation(
        self, state: HarvestState, obs: AgentObservation, tag_names: dict[int, str]
    ):
        """Update extractor states from current observation.

        Scans observation for extractors and updates their cooldown/state.

        Args:
            state: Agent state
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        if not obs.tokens:
            return

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()

            # Check if it's an extractor
            resource_type = None
            if "carbon_extractor" in tag_name:
                resource_type = "carbon"
            elif "oxygen_extractor" in tag_name:
                resource_type = "oxygen"
            elif "germanium_extractor" in tag_name:
                resource_type = "germanium"
            elif "silicon_extractor" in tag_name:
                resource_type = "silicon"

            if resource_type is None:
                continue

            # Get world position
            obs_r, obs_c = tok.location
            world_r = obs_r - self._obs_hr + state.row
            world_c = obs_c - self._obs_wr + state.col
            position = (world_r, world_c)

            # Find this extractor in state
            extractor = self.get_extractor_at_position(state, position)

            if extractor is None:
                continue  # Not discovered yet

            # Update state from observation - scan all tokens at this location
            obs_r, obs_c = tok.location
            for t in obs.tokens:
                if t.location != (obs_r, obs_c):
                    continue

                feature_name = t.feature.name

                if feature_name == "cooldown_remaining":
                    extractor.cooldown_remaining = t.value
                elif feature_name == "clipped":
                    extractor.clipped = bool(t.value)
                elif feature_name == "remaining_uses":
                    extractor.remaining_uses = t.value

            extractor.last_seen_step = state.step_count

    def find_assembler_in_observation(
        self,
        obs: AgentObservation,
        tag_names: dict[int, str],
        current_pos: tuple[int, int],
    ) -> Optional[tuple[int, int]]:
        """Find assembler in observation.

        Args:
            obs: Current observation
            tag_names: Mapping of tag IDs to names
            current_pos: Current position

        Returns:
            Assembler position, or None
        """
        return self.find_in_observation(obs, tag_names, "assembler", current_pos)

    def find_chest_in_observation(
        self,
        obs: AgentObservation,
        tag_names: dict[int, str],
        current_pos: tuple[int, int],
    ) -> Optional[tuple[int, int]]:
        """Find chest in observation.

        Args:
            obs: Current observation
            tag_names: Mapping of tag IDs to names
            current_pos: Current position

        Returns:
            Chest position, or None
        """
        return self.find_in_observation(obs, tag_names, "chest", current_pos)

    def find_charger_in_observation(
        self,
        obs: AgentObservation,
        tag_names: dict[int, str],
        current_pos: tuple[int, int],
    ) -> Optional[tuple[int, int]]:
        """Find charger in observation.

        Args:
            obs: Current observation
            tag_names: Mapping of tag IDs to names
            current_pos: Current position

        Returns:
            Charger position, or None
        """
        return self.find_in_observation(obs, tag_names, "charger", current_pos)

    def is_adjacent_to_station(
        self, current_pos: tuple[int, int], station_pos: tuple[int, int]
    ) -> bool:
        """Check if current position is adjacent to a station.

        Args:
            current_pos: Current position
            station_pos: Station position

        Returns:
            True if adjacent
        """
        dr = abs(current_pos[0] - station_pos[0])
        dc = abs(current_pos[1] - station_pos[1])

        # Adjacent means Manhattan distance == 1
        return dr + dc == 1

    def get_station_use_position(
        self, current_pos: tuple[int, int], station_pos: tuple[int, int]
    ) -> Optional[tuple[int, int]]:
        """Get position to use a station from.

        If we're adjacent, return current position.
        Otherwise, return None.

        Args:
            current_pos: Current position
            station_pos: Station position

        Returns:
            Use position, or None if not adjacent
        """
        if self.is_adjacent_to_station(current_pos, station_pos):
            return current_pos

        return None

    def select_charger_for_recharge(
        self, state: HarvestState, current_pos: tuple[int, int]
    ) -> Optional[tuple[int, int]]:
        """Select charger for recharging.

        Prioritizes:
        1. Reliable chargers (good success rate)
        2. Nearest charger

        Args:
            state: Agent state
            current_pos: Current position

        Returns:
            Selected charger position, or None
        """
        # Try to find a reliable, nearby charger
        charger = self.find_nearest_charger(state, current_pos, prefer_reliable=True)

        if charger is None:
            # Fall back to any charger
            charger = self.find_nearest_charger(
                state, current_pos, prefer_reliable=False
            )

        return charger
