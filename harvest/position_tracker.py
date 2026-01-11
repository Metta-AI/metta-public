"""Position tracking and verification for harvest agents.

Manages position updates, landmark-based verification, and drift detection.
Ensures the agent's internal position estimate stays synchronized with reality.
"""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .harvest_policy import HarvestState
    from mettagrid.simulator.interface import AgentObservation


class PositionTracker:
    """Tracks agent position and verifies moves using landmarks.

    CRITICAL: Move actions can fail silently - the agent may think it moved
    but actually stayed in place. We use multiple verification strategies:

    1. Landmark verification: Track observable objects and verify position changes
    2. Energy verification: Compare energy delta to expected move cost
    3. Drift detection: Count consecutive failed moves to detect position errors
    """

    def __init__(self, obs_hr: int, obs_wr: int, logger):
        """Initialize position tracker.

        Args:
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            logger: Logger instance
        """
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._logger = logger

    def update_position_from_observation(
        self,
        state: HarvestState,
        obs: AgentObservation,
        tag_names: dict[int, str]
    ):
        """Update agent position from observation data.

        Reads the position from the observation and updates state.
        Also extracts and stores landmarks for verification.

        Args:
            state: Agent state to update
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        # Extract position from observation
        if not obs.tokens:
            return

        # Position is encoded in the observation - find agent token
        for tok in obs.tokens:
            if tok.feature.name == "tag" and tag_names.get(tok.value, "").lower() == "agent":
                # Agent is always at center of observation
                obs_r, obs_c = tok.location
                # We can infer our world position from where we appear in our own observation
                # But typically the observation is centered on us, so this is already known
                pass

        # Store landmarks for next step's verification
        self._store_landmarks(state, obs, tag_names)

        # Store energy for verification
        state.prev_energy = state.energy

    def verify_move(
        self,
        state: HarvestState,
        intended_direction: str,
        move_deltas: dict[str, tuple[int, int]]
    ) -> bool:
        """Verify that a move actually happened.

        Compares landmarks before/after the move to confirm position changed
        as expected. Falls back to energy-based verification if landmarks
        are insufficient.

        Args:
            state: Agent state
            intended_direction: Direction we tried to move
            move_deltas: Mapping of direction names to (row, col) deltas

        Returns:
            True if move succeeded, False if it failed
        """
        # Landmark verification - compare before/after landmark positions
        if self._verify_with_landmarks(state, intended_direction, move_deltas):
            state.consecutive_failed_moves = 0
            state.last_successful_move_step = state.step_count
            return True

        # Energy verification - did we spend energy?
        if self._verify_with_energy(state):
            state.consecutive_failed_moves = 0
            state.last_successful_move_step = state.step_count
            return True

        # Move failed - update drift tracking
        state.consecutive_failed_moves += 1
        self._logger.debug(
            f"  POSITION: Move {intended_direction} FAILED "
            f"(consecutive failures: {state.consecutive_failed_moves})"
        )

        # If we have many failed moves, we may be stuck or drifted
        if state.consecutive_failed_moves >= 5:
            self._logger.warning(
                f"  POSITION: {state.consecutive_failed_moves} consecutive failed moves! "
                "Possible stuck or drift."
            )

        return False

    def _verify_with_landmarks(
        self,
        state: HarvestState,
        intended_direction: str,
        move_deltas: dict[str, tuple[int, int]]
    ) -> bool:
        """Verify move using landmark positions.

        Args:
            state: Agent state
            intended_direction: Direction we tried to move
            move_deltas: Mapping of direction names to (row, col) deltas

        Returns:
            True if landmarks confirm the move happened
        """
        if not state.prev_landmarks:
            return False  # No landmarks to verify with

        # Expected delta from the move
        expected_dr, expected_dc = move_deltas.get(intended_direction, (0, 0))

        # Check if ANY landmark shifted by the expected amount
        # (in the opposite direction, since we moved and landmarks stayed)
        matches = 0
        for (prev_obs_r, prev_obs_c), tag_id in state.prev_landmarks:
            # Look for this landmark in current observation
            if state.current_obs is None:
                continue

            for tok in state.current_obs.tokens:
                if tok.feature.name == "tag" and tok.value == tag_id:
                    curr_obs_r, curr_obs_c = tok.location

                    # When we move north (-1, 0), landmarks move south in obs (+1, 0)
                    landmark_dr = curr_obs_r - prev_obs_r
                    landmark_dc = curr_obs_c - prev_obs_c

                    if (landmark_dr, landmark_dc) == (-expected_dr, -expected_dc):
                        matches += 1
                        break

        # If at least 2 landmarks confirm the move, trust it
        if matches >= 2:
            self._logger.debug(
                f"  POSITION: Move {intended_direction} VERIFIED by {matches} landmarks"
            )
            return True

        return False

    def _verify_with_energy(self, state: HarvestState) -> bool:
        """Verify move using energy delta.

        Moving costs energy (typically 1 per step). If energy decreased
        appropriately, the move likely succeeded.

        Args:
            state: Agent state

        Returns:
            True if energy delta suggests move succeeded
        """
        if state.prev_energy is None:
            return False

        energy_delta = state.prev_energy - state.energy

        # Normal move costs 1 energy
        if energy_delta == 1:
            self._logger.debug("  POSITION: Move VERIFIED by energy delta")
            return True

        return False

    def _store_landmarks(
        self,
        state: HarvestState,
        obs: AgentObservation,
        tag_names: dict[int, str]
    ):
        """Store observable landmarks for next step's verification.

        Args:
            state: Agent state
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        landmarks = []

        # Store up to 5 diverse landmarks (walls, stations, extractors)
        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()

            # Good landmarks: walls, stations, extractors (stable objects)
            if any(keyword in tag_name for keyword in [
                "wall", "charger", "assembler", "chest",
                "carbon_extractor", "oxygen_extractor",
                "germanium_extractor", "silicon_extractor"
            ]):
                obs_r, obs_c = tok.location
                landmarks.append(((obs_r, obs_c), tok.value))

                if len(landmarks) >= 5:
                    break

        state.prev_landmarks = landmarks

    def update_position_history(self, state: HarvestState):
        """Update position history for stuck detection.

        Maintains a sliding window of recent positions to detect
        oscillation and stuck patterns.

        Args:
            state: Agent state
        """
        current_pos = (state.row, state.col)
        state.position_history.append(current_pos)

        # Keep only last 10 positions
        if len(state.position_history) > 10:
            state.position_history.pop(0)

    def check_if_moved(self, state: HarvestState) -> bool:
        """Check if agent has moved since last step.

        Args:
            state: Agent state

        Returns:
            True if position changed, False if still at same location
        """
        if len(state.position_history) < 2:
            return True  # Can't tell yet

        prev_pos = state.position_history[-2]
        curr_pos = state.position_history[-1]

        return prev_pos != curr_pos
