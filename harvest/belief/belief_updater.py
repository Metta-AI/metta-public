"""Belief updater for processing observations and updating belief state.

This module is the main integration point between raw observations and
the probabilistic belief state. It consolidates all the logic for:
- Position updates from triangulation and particle filter
- Object discovery with confidence tracking
- Drift detection and recovery
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from harvest.state import HarvestState
    from mettagrid.simulator.interface import AgentObservation

from .belief_state import BeliefState


class BeliefUpdater:
    """Processes observations and updates belief state.

    Consolidates position tracking, object discovery, and confidence
    management into a single coherent update step.

    Usage:
        updater = BeliefUpdater(obs_hr, obs_wr, logger)
        belief = updater.update(belief, obs, state, tag_names)
        if belief.can_update_map():
            # Safe to update map
    """

    def __init__(
        self,
        obs_hr: int,
        obs_wr: int,
        logger: Optional[logging.Logger] = None,
    ):
        """Initialize belief updater.

        Args:
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            logger: Optional logger for debugging
        """
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._logger = logger or logging.getLogger("BeliefUpdater")

    def update(
        self,
        belief: BeliefState,
        obs: AgentObservation,
        state: HarvestState,
        tag_names: dict[int, str],
        motion_delta: Optional[tuple[int, int]] = None,
    ) -> BeliefState:
        """Main update method - processes observation and updates belief.

        This is the primary entry point. Call once per step.

        Args:
            belief: Current belief state
            obs: Current observation
            state: Harvest state (for accessing discovered landmarks)
            tag_names: Tag ID to name mapping
            motion_delta: Intended motion (dr, dc) from last action

        Returns:
            Updated belief state
        """
        belief.update_step(state.step_count)

        # Step 1: Prediction - update position belief for intended motion
        if motion_delta:
            dr, dc = motion_delta
            belief.position.predict(dr, dc)

        # Step 2: Position update from triangulation
        # Note: The main harvest_policy.py handles triangulation directly
        # and calls belief.position.update_from_triangulation()
        # This method is kept for completeness but triangulation is handled externally
        _triangulation_succeeded = self._update_position_from_triangulation(
            belief, obs, state, tag_names
        )

        # Step 3: Particle filter is handled separately in harvest_policy.py
        # The belief.position.confidence will decay naturally without updates

        # Step 4: Clamp position to map bounds
        belief.position.clamp_to_bounds(state.map_height, state.map_width)

        # Step 5: Drift detection
        if belief.position.detect_drift():
            self._logger.warning(
                f"  BELIEF: Drift detected at step {state.step_count}! "
                f"Resetting beliefs."
            )
            belief.reset_on_drift()

        # Step 6: Object discovery (only if position confidence is reasonable)
        if belief.position.confidence > 0.3:
            self._update_object_beliefs(belief, obs, state, tag_names)

        # Log belief state periodically
        if state.step_count % 50 == 0:
            self._logger.debug(f"  BELIEF: {belief}")

        return belief

    def _update_position_from_triangulation(
        self,
        belief: BeliefState,
        obs: AgentObservation,
        state: HarvestState,
        tag_names: dict[int, str],
    ) -> bool:
        """Update position belief from landmark triangulation.

        Uses known landmark positions to calculate agent position.

        Args:
            belief: Belief state to update
            obs: Current observation
            state: Harvest state with discovered landmarks
            tag_names: Tag ID to name mapping

        Returns:
            True if triangulation succeeded
        """
        if not obs or not obs.tokens:
            return False

        # Collect known landmark positions (world coordinates)
        known_landmarks: dict[tuple[int, int], str] = {}

        # Add discovered stations
        for station_type, station_pos in state.discovery.stations.items():
            if station_pos:
                known_landmarks[station_pos] = station_type

        # Add discovered extractors
        for resource_type, extractor_list in state.discovery.extractors.items():
            for extractor_info in extractor_list:
                extractor_pos = extractor_info.position
                known_landmarks[extractor_pos] = f"{resource_type}_extractor"

        if not known_landmarks:
            return False  # No known landmarks yet

        # Find landmarks in current observation and compute position votes
        position_votes: list[tuple[int, int]] = []
        current_pos = belief.position.position

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()
            obs_pos = tok.location

            # Find matching landmarks
            for landmark_world_pos, landmark_name in known_landmarks.items():
                landmark_type = landmark_name.lower()
                if landmark_type in tag_name:
                    obs_r, obs_c = obs_pos
                    world_r, world_c = landmark_world_pos

                    # Calculate implied agent position from this landmark
                    implied_r = world_r - (obs_r - self._obs_hr)
                    implied_c = world_c - (obs_c - self._obs_wr)
                    implied_pos = (implied_r, implied_c)

                    # Distance from current belief
                    distance = (
                        abs(implied_r - current_pos[0]) +
                        abs(implied_c - current_pos[1])
                    )

                    # Only accept if within reasonable range
                    if distance < 100:
                        position_votes.append(implied_pos)
                    break

        if not position_votes:
            return False

        # Compute median position
        rows = sorted(pos[0] for pos in position_votes)
        cols = sorted(pos[1] for pos in position_votes)

        median_r = rows[len(rows) // 2]
        median_c = cols[len(cols) // 2]

        # Update belief using Kalman filter equations
        # Observation variance depends on number of landmarks
        obs_variance = 4.0 / len(position_votes)  # More landmarks = less variance

        accepted = belief.position.update_from_triangulation(
            median_r, median_c, obs_variance, state.step_count
        )

        if accepted and len(position_votes) >= 2:
            self._logger.debug(
                f"  BELIEF: Triangulation from {len(position_votes)} landmarks "
                f"-> ({median_r}, {median_c}), conf={belief.position.confidence:.2f}"
            )

        return accepted

    def _update_object_beliefs(
        self,
        belief: BeliefState,
        obs: AgentObservation,
        state: HarvestState,
        tag_names: dict[int, str],
    ) -> None:
        """Update beliefs about objects (stations, extractors).

        Args:
            belief: Belief state to update
            obs: Current observation
            state: Harvest state
            tag_names: Tag ID to name mapping
        """
        if not obs or not obs.tokens:
            return

        agent_row, agent_col = belief.position.position

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()
            obs_r, obs_c = tok.location

            # Convert observation position to world position
            world_r = agent_row + (obs_r - self._obs_hr)
            world_c = agent_col + (obs_c - self._obs_wr)
            world_pos = (world_r, world_c)

            # Check for stations
            if "assembler" in tag_name:
                belief.update_station_belief("assembler", world_pos, state.step_count)
            elif "chest" in tag_name:
                belief.update_station_belief("chest", world_pos, state.step_count)
            elif "charger" in tag_name:
                belief.update_station_belief("charger", world_pos, state.step_count)

            # Check for extractors
            for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                if f"{resource}_extractor" in tag_name or f"{resource}extractor" in tag_name:
                    belief.add_extractor_belief(resource, world_pos, state.step_count)
                    break

    def sync_belief_to_state(
        self,
        belief: BeliefState,
        state: HarvestState,
    ) -> None:
        """Sync belief state back to HarvestState.

        This is the bridge between the belief system and the existing
        HarvestState. Only syncs when confidence is high enough.

        Args:
            belief: Current belief state
            state: Harvest state to update
        """
        # Sync position if confidence is reasonable
        if belief.position.confidence > 0.5:
            state.row = belief.position.row
            state.col = belief.position.col

        # Sync triangulation count
        state.triangulation_success_count = belief.position.triangulation_count

    def should_sync_map(self, belief: BeliefState) -> bool:
        """Check if it's safe to sync map updates.

        Conservative check that prevents map corruption from
        uncertain position updates.

        Args:
            belief: Current belief state

        Returns:
            True if safe to update map
        """
        return belief.can_update_map()
