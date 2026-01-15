"""State tracking for harvest policy.

Handles observation processing, position tracking, and object discovery.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .discovery_state_manager import DiscoveryStateManager
from .nav_state_manager import NavigationStateManager
from .state import ChargerInfo

if TYPE_CHECKING:
    from .state import HarvestState


class StateTracker:
    """Tracks agent state and processes observations."""

    def __init__(self, obs_hr: int, obs_wr: int, tag_names: dict, logger):
        """Initialize state tracker.

        Args:
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            tag_names: Mapping of tag IDs to names
            logger: Logger instance
        """
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._tag_names = tag_names
        self._logger = logger

    def update_position_history(self, state: HarvestState):
        """Update position history for nav failure detection.

        Keeps last 10 positions.

        Args:
            state: Current agent state (will be modified)
        """
        current_pos = (state.row, state.col)
        NavigationStateManager.add_to_position_history(state.nav, current_pos, max_length=10)

        # Count how many recent positions are same as current
        same_position_count = sum(1 for pos in state.nav.position_history if pos == current_pos)

        # If nav failing (same position for 5+ steps), update consecutive_failed_moves
        if same_position_count >= 5:
            NavigationStateManager.record_same_position(state.nav, same_position_count)

    def discover_objects_in_observation(self, state: HarvestState):
        """Process observation to discover chargers and extractors.

        Args:
            state: Current agent state (will be modified)
        """
        if state.current_obs is None or not state.current_obs.tokens:
            return

        # Process each token in observation
        for tok in state.current_obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = self._tag_names.get(tok.value, "").lower()

            # Convert observation position to world position
            obs_r, obs_c = tok.location
            world_r = obs_r - self._obs_hr + state.row
            world_c = obs_c - self._obs_wr + state.col

            # Check bounds
            if not (0 <= world_r < state.map_height and 0 <= world_c < state.map_width):
                continue

            world_pos = (world_r, world_c)

            # Discover chargers - charger_info is single source of truth
            if "charger" in tag_name:
                if world_pos not in state.discovery.charger_info:
                    DiscoveryStateManager.register_charger(
                        state.discovery, world_pos, ChargerInfo(position=world_pos)
                    )
                    self._logger.info(f"  ★ DISCOVERED charger at {world_pos}")

            # Note: Extractor discovery is handled by ObjectDiscovery.discover_objects_from_observation()
            # which creates proper ExtractorInfo objects in state.discovery.extractors

            # Discover assembler
            if "assembler" in tag_name:
                # ALWAYS update last_assembler_seen_step when assembler is visible
                # This is critical for tethering - keeps agent aware of assembler location
                state.last_assembler_seen_step = state.step_count

                # Only update assembler_area_position when belief confidence is HIGH
                # This ensures we store an accurate position for later navigation
                belief_conf = state.belief.position.confidence if state.belief else 0.0
                if belief_conf >= 0.7:
                    state.assembler_area_position = (state.row, state.col)
                    self._logger.warning(
                        f"  📍 ANCHOR: Stored assembler area position {state.assembler_area_position} "
                        f"(conf={belief_conf:.2f})"
                    )
                elif belief_conf >= 0.3 and state.assembler_area_position is None:
                    # Fallback: if we never got high confidence, store with moderate confidence
                    state.assembler_area_position = (state.row, state.col)
                    self._logger.warning(
                        f"  📍 ANCHOR (moderate): Stored assembler area position {state.assembler_area_position} "
                        f"(conf={belief_conf:.2f})"
                    )

                if world_pos not in state.discovery.discovered_assemblers:
                    DiscoveryStateManager.add_assembler_to_discovered(state.discovery, world_pos)
                    self._logger.info(f"  ★ DISCOVERED assembler at {world_pos}")

            # Discover chest
            if "chest" in tag_name:
                if world_pos not in state.discovery.discovered_chests:
                    DiscoveryStateManager.add_chest_to_discovered(state.discovery, world_pos)
                    self._logger.info(f"  ★ DISCOVERED chest at {world_pos}")

    def update_explored_cells(self, state: HarvestState):
        """Mark cells in current observation as explored.

        Args:
            state: Current agent state (will be modified)
        """
        if state.current_obs is None:
            return

        # Mark all cells in observation as explored
        for obs_r in range(2 * self._obs_hr + 1):
            for obs_c in range(2 * self._obs_wr + 1):
                world_r = obs_r - self._obs_hr + state.row
                world_c = obs_c - self._obs_wr + state.col

                # Check bounds
                if 0 <= world_r < state.map_height and 0 <= world_c < state.map_width:
                    state.explored_cells.add((world_r, world_c))
