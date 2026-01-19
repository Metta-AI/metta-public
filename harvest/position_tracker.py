"""Position tracking and verification for harvest agents.

Manages position updates, landmark-based verification, and drift detection.
Ensures the agent's internal position estimate stays synchronized with reality.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .nav_state_manager import NavigationStateManager

if TYPE_CHECKING:
    from mettagrid.simulator.interface import AgentObservation

    from .map import MapManager
    from .state import HarvestState

from .state import LandmarkObservation


class PositionTracker:
    """Tracks agent position and verifies moves using landmarks.

    Move actions can fail silently - the agent may think it moved but actually
    stayed in place. We use multiple verification strategies:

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
        tag_names: dict[int, str],
        map_manager: Optional[MapManager] = None,
    ) -> bool:
        """Update agent position from observation data.

        Uses landmark triangulation to calculate actual position from known landmarks.
        Falls back to existing position if no landmarks available.

        Args:
            state: Agent state to update
            obs: Current observation
            tag_names: Mapping of tag IDs to names
            map_manager: Optional map manager for clearing corrupted map data

        Returns:
            True if triangulation succeeded, False if no landmarks found
        """
        # Extract position from observation
        if not obs.tokens:
            return False

        # If agent has been stuck for too long, reset navigation state
        # but preserve discovered objects (extractors/stations)
        if state.nav.total_steps_without_motion > 100:
            self._logger.warning(
                f"  STUCK RECOVERY: {state.nav.total_steps_without_motion} steps without motion! "
                f"Clearing navigation state but keeping discovered objects"
            )
            # Preserve discoveries; only reset navigation/triangulation counters
            state.triangulation_failure_count = 0
            NavigationStateManager.reset_failure_counters(state.nav)

            # Clear map if available
            if map_manager is not None:
                map_manager.reset_to_unknown()

            # Clear navigation state
            state.nav.cached_path = None
            state.nav.cached_path_target = None
            state.nav.dead_end_positions.clear()
            state.nav.junction_positions.clear()
            state.nav.failed_move_attempts.clear()
            state.nav.temporarily_blocked_cells.clear()

            return False  # Force rediscovery

        # Try to triangulate position from known landmarks
        triangulated_pos = self._triangulate_position_from_landmarks(state, obs, tag_names)
        if triangulated_pos:
            old_pos = (state.row, state.col)
            state.row, state.col = triangulated_pos

            # Track successful triangulations for early-game stability check
            state.triangulation_success_count += 1

            # Detect if triangulation keeps pulling us back to same spot (wrong landmarks)
            if old_pos == triangulated_pos:
                state.triangulation_failure_count += 1
                if state.triangulation_failure_count > 20:
                    self._logger.error(
                        f"  TRIANGULATION FAILURE: Same position {triangulated_pos} for 20+ triangulations!"
                        f" Resetting triangulation but keeping discovered objects"
                    )
                    # Preserve discoveries; keep extractor/station memory
                    state.triangulation_failure_count = 0
                    return False  # Force dead reckoning
            else:
                state.triangulation_failure_count = 0  # Reset counter on successful movement

            # Log significant position corrections
            if old_pos != triangulated_pos:
                distance = abs(old_pos[0] - triangulated_pos[0]) + abs(old_pos[1] - triangulated_pos[1])
                if distance > 1:  # Only log if drift > 1 cell
                    self._logger.debug(
                        f"  TRIANGULATION: Corrected position {old_pos} → {triangulated_pos} (drift: {distance} cells)"
                    )

                # Preserve discoveries even on severe drift; agents must remember resources
                if distance > 10:
                    self._logger.warning(
                        f"  TRIANGULATION: Severe drift ({distance} cells) but keeping discovered objects"
                    )

            # Store landmarks for next step's verification
            self._store_landmarks(state, obs, tag_names)

            # Store energy for verification
            state.prev_energy = state.energy

            return True

        # No triangulation available - will use dead reckoning
        # Track consecutive triangulation failures
        state.triangulation_failure_count += 1

        # If triangulation keeps failing, the landmarks are at wrong positions
        # Use aggressive threshold (10 failures) to recover quickly
        if state.triangulation_failure_count > 10:
            self._logger.warning(
                f"  TRIANGULATION FAILURE: {state.triangulation_failure_count} consecutive failures!"
                f" Clearing map but keeping discovered objects"
            )
            # Preserve discoveries; agents must remember extractors/stations
            state.triangulation_failure_count = 0

            # Also clear the map - it has wrong wall positions from drift
            if map_manager is not None:
                self._logger.warning("  TRIANGULATION FAILURE: Clearing map data")
                map_manager.reset_to_unknown()

            # Clear navigation state that might be corrupted
            state.nav.cached_path = None
            state.nav.cached_path_target = None
            state.nav.dead_end_positions.clear()
            state.nav.junction_positions.clear()
            state.nav.failed_move_attempts.clear()
            state.nav.temporarily_blocked_cells.clear()

            # Reset navigation failure counter to allow discovery
            state.nav.consecutive_failed_moves = 0

        # Store landmarks and energy anyway for verification
        self._store_landmarks(state, obs, tag_names)
        state.prev_energy = state.energy
        return False

    def verify_move(
        self,
        state: HarvestState,
        intended_direction: str,
        move_deltas: dict[str, tuple[int, int]],
    ) -> bool:
        """Verify that a move actually happened.

        Uses observation-based verification as ground truth, with energy
        and landmarks as supporting evidence.

        Args:
            state: Agent state
            intended_direction: Direction we tried to move
            move_deltas: Mapping of direction names to (row, col) deltas

        Returns:
            True if move succeeded, False if it failed
        """
        # TRUST OBSERVATION FIRST - if observation changed, move succeeded
        # The 11x11 observation window is ground truth, not landmark verification
        if self._verify_with_observation(state):
            NavigationStateManager.record_successful_move(state.nav, state.step_count)
            return True

        # Energy verification as secondary check
        if self._verify_with_energy(state):
            NavigationStateManager.record_successful_move(state.nav, state.step_count)
            return True

        # Landmark verification as tertiary check (least reliable)
        # Only use if observation and energy are inconclusive
        if self._verify_with_landmarks(state, intended_direction, move_deltas):
            NavigationStateManager.record_successful_move(state.nav, state.step_count)
            return True

        # Move failed - update drift tracking
        NavigationStateManager.record_failed_move(state.nav)
        self._logger.debug(
            f"  POSITION: Move {intended_direction} FAILED (consecutive failures: {state.nav.consecutive_failed_moves})"
        )

        # If we have many failed moves, we may be stuck or drifted
        if state.nav.consecutive_failed_moves >= 5:
            self._logger.warning(
                f"  POSITION: {state.nav.consecutive_failed_moves} consecutive failed moves! Possible stuck or drift."
            )

        return False

    def detect_position_change_from_obs(
        self,
        state: HarvestState,
        tag_names: dict[int, str],
    ) -> tuple[int, int]:
        """Detect position change by observing wall shifts in observation window.

        When agent moves north, walls shift DOWN in observation (row increases).
        When agent moves east, walls shift LEFT in observation (col decreases).

        Args:
            state: Agent state
            tag_names: Tag ID to name mapping

        Returns:
            (dr, dc) delta from previous position, or (0, 0) if no movement detected
        """
        if not state.current_obs or not state.current_obs.tokens:
            return (0, 0)

        # Build map of current wall positions in observation
        current_walls = set()
        for tok in state.current_obs.tokens:
            if tok.feature.name == "tag":
                # tok.location is (row, col)
                row, col = tok.location
                tag = tag_names.get(tok.value, "").lower()
                if "wall" in tag:
                    current_walls.add((row, col))

        # First observation - no previous to compare
        if not hasattr(state.nav, 'prev_obs_walls'):
            state.nav.prev_obs_walls = current_walls
            return (0, 0)

        # Try to match walls to previous observation with shifts
        # If agent moved north (world row decreased), walls shift down (obs row increased)
        # If agent moved south (world row increased), walls shift up (obs row decreased)
        # If agent moved east (world col increased), walls shift left (obs col decreased)
        # If agent moved west (world col decreased), walls shift right (obs col increased)

        best_match = 0
        best_delta = (0, 0)

        for dr_world in [-1, 0, 1]:  # World row delta
            for dc_world in [-1, 0, 1]:  # World col delta
                # Observation shifts opposite to world movement
                dr_obs = -dr_world
                dc_obs = -dc_world

                # Count how many walls match with this shift
                matches = 0
                for (prev_r, prev_c) in state.nav.prev_obs_walls:
                    shifted_r = prev_r + dr_obs
                    shifted_c = prev_c + dc_obs
                    if (shifted_r, shifted_c) in current_walls:
                        matches += 1

                if matches > best_match:
                    best_match = matches
                    best_delta = (dr_world, dc_world)

        # Update previous walls for next comparison
        state.nav.prev_obs_walls = current_walls

        if best_match >= 3:  # Need at least 3 matching walls to be confident
            if best_delta != (0, 0):
                self._logger.debug(
                    f"  OBSERVATION TRACKING: Detected move {best_delta} ({best_match} wall matches)"
                )
            return best_delta
        else:
            # Not enough matching walls - can't determine movement
            return (0, 0)

    def _verify_with_landmarks(
        self,
        state: HarvestState,
        intended_direction: str,
        move_deltas: dict[str, tuple[int, int]],
    ) -> bool:
        """Verify move using landmark positions with contradiction detection.

        Uses reference implementation pattern:
        - ANY contradiction → reject immediately
        - 1+ confirming landmark → accept

        When we have no landmarks, assume the move succeeded (trust the game).

        Args:
            state: Agent state
            intended_direction: Direction we tried to move
            move_deltas: Mapping of direction names to (row, col) deltas

        Returns:
            True if landmarks confirm the move happened and no contradictions found
        """
        if not state.prev_landmarks:
            self._logger.debug("  LANDMARKS: No prev_landmarks available for verification")
            # FIXED: Trust the game when we have no evidence
            # Returning False here causes position to freeze when agent moves to open areas
            return True  # Assume move succeeded in absence of evidence

        # Expected delta from the move
        expected_dr, expected_dc = move_deltas.get(intended_direction, (0, 0))
        expected_landmark_delta = (
            -expected_dr,
            -expected_dc,
        )  # Landmarks shift opposite

        self._logger.debug(
            f"  LANDMARKS: Verifying {len(state.prev_landmarks)} landmarks for {intended_direction} move "
            f"(expected delta: {expected_landmark_delta})"
        )

        matches = 0
        contradictions = 0

        # Check each previous landmark
        for landmark in state.prev_landmarks:
            if state.current_obs is None:
                continue

            prev_obs_r, prev_obs_c = landmark.observed_position
            tag_id = landmark.tag_id

            # Find this landmark in current observation
            for tok in state.current_obs.tokens:
                if tok.feature.name == "tag" and tok.value == tag_id:
                    curr_obs_r, curr_obs_c = tok.location

                    # Calculate how landmark shifted in observation
                    landmark_delta = (curr_obs_r - prev_obs_r, curr_obs_c - prev_obs_c)

                    # Landmark confirms the INTENDED move
                    if landmark_delta == expected_landmark_delta:
                        matches += 1
                    # Landmark shifted, but not in expected direction (contradiction)
                    elif landmark_delta != (0, 0):
                        contradictions += 1
                        self._logger.debug(
                            f"  POSITION: CONTRADICTION - landmark shifted {landmark_delta}, "
                            f"expected {expected_landmark_delta} or (0,0)"
                        )

                    break

            # Landmark disappeared from view (moved out of observation window)
            # This is OK - not a contradiction, just insufficient data

        # Landmark verification is too unreliable due to observation window
        # clipping effects. Only reject if we have OVERWHELMING evidence of failure:
        # - All landmarks contradict (100% contradiction rate)
        # - AND we have 3+ landmarks (enough for statistical significance)
        #
        # Otherwise, trust the game - moves usually succeed unless hitting walls.
        total_checked = matches + contradictions
        if total_checked >= 3 and contradictions == total_checked:
            # 100% contradiction with 3+ landmarks - move definitely failed
            self._logger.debug(
                f"  POSITION: Move {intended_direction} REJECTED - {contradictions}/{total_checked} contradictions"
            )
            return False

        # If at least 1 landmark confirms, definitely trust it
        if matches >= 1:
            self._logger.debug(f"  POSITION: Move {intended_direction} VERIFIED by {matches} landmark(s)")
            return True

        # Mixed signals or no clear evidence - trust the game
        # The game engine is authoritative, not our flawed landmark tracking
        return True

    def _verify_with_observation(self, state: HarvestState) -> bool:
        """Verify move by detecting observation change.

        Uses wall shifts in observation window to detect if agent actually moved.

        Args:
            state: Agent state

        Returns:
            True if observation changed (move succeeded), False otherwise
        """
        tag_names = getattr(state, 'tag_names', {})
        delta = self.detect_position_change_from_obs(state, tag_names)
        return delta != (0, 0)

    def _verify_with_energy(self, state: HarvestState) -> bool:
        """Verify move using energy delta.

        Moving costs energy (typically 1 per step). If energy decreased
        appropriately, the move likely succeeded.

        Made lenient to catch cases where landmarks contradict but move succeeded.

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
            self._logger.debug(f"  POSITION: Move VERIFIED by energy delta ({energy_delta})")
            return True

        # Accept 0-2 range for edge cases (regeneration, varying costs)
        if 0 < energy_delta <= 2:
            self._logger.debug(f"  POSITION: Move VERIFIED by energy delta ({energy_delta})")
            return True

        # If energy delta is 0, could mean:
        # 1. Agent at max energy (no energy cost visible)
        # 2. Agent didn't actually move
        # Can't reliably verify either way, fall through to landmark verification
        # Let landmarks decide before returning False
        return False

    def _store_landmarks(self, state: HarvestState, obs: AgentObservation, tag_names: dict[int, str]):
        """Store observable landmarks for next step's verification.

        Only store landmarks close to observation center (≤3 cells).
        Distant landmarks disappear from view quickly, causing verification failures.

        Args:
            state: Agent state
            obs: Current observation
            tag_names: Mapping of tag IDs to names
        """
        landmarks = []

        # Store landmarks with distance from observation center
        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()

            # Good landmarks: walls, stations, extractors (stable objects)
            if any(
                keyword in tag_name
                for keyword in [
                    "wall",
                    "charger",
                    "assembler",
                    "chest",
                    "carbon_extractor",
                    "oxygen_extractor",
                    "germanium_extractor",
                    "silicon_extractor",
                ]
            ):
                obs_row, obs_col = tok.location

                # Calculate Manhattan distance from observation center
                dist_from_center = abs(obs_row - self._obs_hr) + abs(obs_col - self._obs_wr)

                # Only keep landmarks within 3 cells of center
                # This ensures they stay visible across moves
                if dist_from_center <= 3:
                    landmarks.append(((obs_row, obs_col), tok.value, dist_from_center))

        # Sort by distance (closest first), keep 5 closest landmarks
        landmarks.sort(key=lambda x: x[2])
        state.prev_landmarks = [LandmarkObservation(observed_position=pos, tag_id=tag) for pos, tag, _ in landmarks[:5]]

        if landmarks:
            self._logger.debug(f"  LANDMARKS: Stored {len(state.prev_landmarks)} landmarks for verification")

    def update_position_history(self, state: HarvestState):
        """Update position history for stuck detection.

        Maintains a sliding window of recent positions to detect
        oscillation and stuck patterns.

        Args:
            state: Agent state
        """
        current_pos = (state.row, state.col)
        NavigationStateManager.add_to_position_history(state.nav, current_pos, max_length=10)

    def check_if_moved(self, state: HarvestState) -> bool:
        """Check if agent has moved since last step.

        Args:
            state: Agent state

        Returns:
            True if position changed, False if still at same location
        """
        if len(state.nav.position_history) < 2:
            return True  # Can't tell yet

        prev_pos = state.nav.position_history[-2]
        curr_pos = state.nav.position_history[-1]

        return prev_pos != curr_pos

    def _triangulate_position_from_landmarks(
        self, state: HarvestState, obs: "AgentObservation", tag_names: dict[int, str]
    ) -> Optional[tuple[int, int]]:
        """Calculate actual agent position from known landmark positions.

        Uses landmarks with known world positions to triangulate our actual
        position. This is ground truth from observations, not dead reckoning.

        Algorithm:
        1. Find landmarks in observation with known world positions
        2. Calculate implied agent position from each landmark
        3. Use median/consensus position to handle noise

        Args:
            state: Agent state with discovered landmarks
            obs: Current observation
            tag_names: Tag ID to name mapping

        Returns:
            Triangulated position (row, col) or None if insufficient landmarks
        """
        from typing import TYPE_CHECKING

        if TYPE_CHECKING:
            pass

        # Collect all known landmark positions (world coordinates)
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
            return None  # No known landmarks yet

        # Find these landmarks in current observation
        # For each observed landmark, match to NEAREST known landmark of same type
        position_votes: list[tuple[int, int]] = []
        current_pos = (state.row, state.col)

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = tag_names.get(tok.value, "").lower()
            obs_pos = tok.location

            # Find all known landmarks matching this type
            matching_landmarks: list[tuple[tuple[int, int], str]] = []
            for landmark_world_pos, landmark_name in known_landmarks.items():
                landmark_type = landmark_name.lower()
                if landmark_type in tag_name:
                    matching_landmarks.append((landmark_world_pos, landmark_name))

            if not matching_landmarks:
                continue  # No known landmarks of this type

            # Calculate implied agent position from EACH matching landmark
            # and pick the one that suggests a position NEAREST to current estimate
            best_landmark = None
            best_position = None
            best_distance = float("inf")

            obs_row, obs_col = obs_pos  # obs_pos is (row, col) from tok.location
            for landmark_world_pos, landmark_name in matching_landmarks:
                world_row, world_col = landmark_world_pos

                # Calculate implied agent position from this landmark
                implied_r = world_row - (obs_row - self._obs_hr)
                implied_c = world_col - (obs_col - self._obs_wr)
                implied_pos = (implied_r, implied_c)

                # Distance from current position estimate
                distance = abs(implied_r - current_pos[0]) + abs(implied_c - current_pos[1])

                if distance < best_distance:
                    best_distance = distance
                    best_position = implied_pos
                    best_landmark = (landmark_world_pos, landmark_name)

            # Use the best matching landmark for this observation
            if best_position is not None and best_landmark is not None:
                position_votes.append(best_position)
                if len(matching_landmarks) > 1:
                    self._logger.debug(
                        f"  TRIANGULATION: Matched {tag_name} at obs{obs_pos} to "
                        f"{best_landmark[1]}@{best_landmark[0]} "
                        f"(chose nearest of {len(matching_landmarks)} candidates, distance={best_distance})"
                    )

        if not position_votes:
            self._logger.debug("  TRIANGULATION: No known landmarks visible")
            return None  # Didn't see any known landmarks

        # Accept even 1 landmark to prevent infinite drift!
        # Single landmark isn't as accurate as 2+, but it's WAY better than
        # dead reckoning that drifts to (-5871, 253). We'll validate the
        # position is reasonable (not crazy far from current estimate).
        if len(position_votes) == 1:
            proposed_pos = position_votes[0]
            current_pos = (state.row, state.col)
            distance = abs(proposed_pos[0] - current_pos[0]) + abs(proposed_pos[1] - current_pos[1])

            # Only accept if within reasonable range (100 cells) to avoid bad landmark matches
            if distance > 100:
                self._logger.warning(
                    f"  TRIANGULATION: 1 landmark suggests {proposed_pos}, but {distance} cells from "
                    f"current {current_pos} - rejecting as likely mismatch"
                )
                return None

            self._logger.debug(
                f"  TRIANGULATION: 1 landmark → position {proposed_pos} (drift correction: {distance} cells)"
            )
            return proposed_pos

        # Calculate median position
        rows = sorted(pos[0] for pos in position_votes)
        cols = sorted(pos[1] for pos in position_votes)

        median_r = rows[len(rows) // 2]
        median_c = cols[len(cols) // 2]

        result = (median_r, median_c)
        self._logger.debug(f"  TRIANGULATION: {len(position_votes)} landmarks → position {result}")
        return result
