"""Oscillation and stuck detection for harvest agents.

Detects when agents get stuck in loops, small areas, or fail to make progress.
Provides recovery strategies to escape stuck states.
"""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

from .map import MapCellType

if TYPE_CHECKING:
    from .state import HarvestState


class OscillationDetector:
    """Detects and handles agent getting stuck or oscillating.

    Three main stuck patterns:
    1. Position loop: Agent revisits same positions (oscillating)
    2. Small area: Agent stays within a tiny region
    3. No progress: Agent isn't discovering new cells

    Recovery strategies:
    - Force exploration in a fixed direction
    - Navigate to known safe location (assembler)
    - Randomized escape maneuver
    """

    def __init__(self, logger):
        """Initialize oscillation detector.

        Args:
            logger: Logger instance
        """
        self._logger = logger

    def detect_stuck_in_loop(self, state: HarvestState) -> bool:
        """Detect if agent is stuck in a position loop.

        Checks if agent is revisiting the same small set of positions
        repeatedly (oscillation pattern).

        Args:
            state: Agent state

        Returns:
            True if stuck in loop
        """
        if len(state.position_history) < 20:  # Increased from 12 to 20 for slower loops
            return False

        # Check multiple window sizes to catch different oscillation patterns
        # Fast oscillation: 2 positions in 12 steps (A→B→A→B→A→B)
        recent_12 = state.position_history[-12:]
        unique_12 = set(recent_12)
        if len(unique_12) <= 2:
            self._logger.info(
                f"  STUCK: Fast loop detected! Only {len(unique_12)} unique positions "
                f"in last 12 steps: {unique_12}"
            )
            return True

        # Medium oscillation: 3 positions in 18 steps (A→B→C→A→B→C)
        recent_18 = state.position_history[-18:]
        unique_18 = set(recent_18)
        if len(unique_18) <= 3:
            self._logger.info(
                f"  STUCK: Medium loop detected! Only {len(unique_18)} unique positions "
                f"in last 18 steps: {unique_18}"
            )
            return True

        # Slow oscillation: 4 positions in 20 steps
        recent_20 = state.position_history[-20:]
        unique_20 = set(recent_20)
        if len(unique_20) <= 4:
            self._logger.info(
                f"  STUCK: Slow loop detected! Only {len(unique_20)} unique positions "
                f"in last 20 steps: {unique_20}"
            )
            return True

        return False

    def detect_stuck_in_small_area(
        self,
        state: HarvestState,
        check_window: int = 30
    ) -> bool:
        """Detect if agent is stuck in a small area.

        Checks if agent's recent positions span a very small region,
        suggesting it's trapped or oscillating within a small zone.

        Args:
            state: Agent state
            check_window: Number of recent steps to check

        Returns:
            True if stuck in small area
        """
        if len(state.position_history) < check_window:
            return False

        recent_positions = state.position_history[-check_window:]

        # Calculate bounding box of recent positions
        if not recent_positions:
            return False

        rows = [pos[0] for pos in recent_positions]
        cols = [pos[1] for pos in recent_positions]

        min_row, max_row = min(rows), max(rows)
        min_col, max_col = min(cols), max(cols)

        area_height = max_row - min_row + 1
        area_width = max_col - min_col + 1

        # If we've been moving within a 7x7 area for 30 steps, we're stuck
        if area_height <= 7 and area_width <= 7:
            self._logger.info(
                f"  STUCK: Small area detected! "
                f"Confined to {area_height}x{area_width} region for {check_window} steps"
            )
            return True

        return False

    def detect_no_exploration_progress(
        self,
        state: HarvestState,
        map_manager,
        steps_threshold: int = 50
    ) -> bool:
        """Detect if agent has stopped making exploration progress.

        Checks if agent hasn't discovered new cells for a long time,
        indicating it's stuck or oscillating in known territory.

        Args:
            state: Agent state
            map_manager: Map manager to check exploration progress
            steps_threshold: Steps without progress to trigger

        Returns:
            True if no progress being made
        """
        if state.step_count < steps_threshold:
            return False

        current_explored = map_manager.get_explored_cell_count()

        # Check if we've discovered new cells recently
        steps_since_progress = state.step_count - state.last_exploration_progress_step

        if steps_since_progress > steps_threshold:
            # Have we actually discovered anything new?
            cells_discovered = current_explored - state.last_explored_count

            if cells_discovered == 0:
                self._logger.info(
                    f"  STUCK: No exploration progress for {steps_since_progress} steps!"
                )
                return True

        # Update tracking
        if current_explored > state.last_explored_count:
            state.last_exploration_progress_step = state.step_count
            state.last_explored_count = current_explored

        return False

    def detect_stuck_at_position(
        self,
        state: HarvestState,
        steps_threshold: int = 10
    ) -> bool:
        """Detect if agent is stuck at the same position.

        Checks if agent hasn't moved for several consecutive steps.

        Args:
            state: Agent state
            steps_threshold: Steps without movement to trigger

        Returns:
            True if stuck at position
        """
        if len(state.position_history) < steps_threshold:
            return False

        # Check if all recent positions are the same
        recent_positions = state.position_history[-steps_threshold:]
        unique_positions = set(recent_positions)

        if len(unique_positions) == 1:
            self._logger.info(
                f"  STUCK: Stationary for {steps_threshold} steps at {recent_positions[0]}"
            )
            return True

        return False

    def detect_observation_loop(self, state: HarvestState) -> bool:
        """Detect if agent sees the same observation repeatedly.

        More reliable than position-based stuck detection because
        observations capture the full state.

        Args:
            state: Agent state

        Returns:
            True if stuck in observation loop
        """
        if state.current_obs is None:
            return False

        # Compute hash of current observation (simple: token count and first few tokens)
        obs_hash = self._compute_observation_hash(state.current_obs)

        if obs_hash == state.prev_obs_hash:
            state.same_observation_count += 1

            if state.same_observation_count >= 5:
                self._logger.info(
                    f"  STUCK: Same observation for {state.same_observation_count} steps!"
                )
                return True
        else:
            state.same_observation_count = 0

        state.prev_obs_hash = obs_hash
        return False

    def _compute_observation_hash(self, obs) -> int:
        """Compute a simple hash of observation for loop detection.

        Args:
            obs: Agent observation

        Returns:
            Hash value
        """
        # Simple hash: number of tokens + first 5 token values
        token_count = len(obs.tokens)
        token_values = tuple(tok.value for tok in obs.tokens[:5])

        return hash((token_count, token_values))

    def choose_escape_direction(
        self,
        state: HarvestState,
        current_direction: Optional[str] = None
    ) -> str:
        """Choose a direction to escape from stuck state.

        Uses cyclic direction selection to systematically try all directions.

        Args:
            state: Agent state
            current_direction: Current exploration direction (if any)

        Returns:
            Escape direction ("north", "south", "east", "west")
        """
        directions = ["north", "east", "south", "west"]

        # If we have a forced direction and we're already stuck, try next direction
        if state.forced_exploration_direction:
            try:
                current_idx = directions.index(state.forced_exploration_direction)
                next_idx = (current_idx + 1) % 4
                escape_direction = directions[next_idx]
            except ValueError:
                escape_direction = directions[state.stuck_direction_idx % 4]
        else:
            # Use stuck direction index to cycle through directions
            escape_direction = directions[state.stuck_direction_idx % 4]

        state.stuck_direction_idx = (state.stuck_direction_idx + 1) % 4

        self._logger.info(f"  ESCAPE: Chose direction {escape_direction} to escape stuck state")
        return escape_direction

    def reset_stuck_detection(self, state: HarvestState):
        """Reset stuck detection counters.

        Call this when agent successfully escapes or reaches a goal.

        Args:
            state: Agent state
        """
        state.consecutive_failed_moves = 0
        state.same_observation_count = 0
        state.stuck_recovery_active = False
        state.forced_exploration_direction = None

    def mark_dead_end(
        self,
        state: HarvestState,
        position: tuple[int, int],
        map_manager
    ):
        """Mark a position as a dead end to avoid returning.

        CRITICAL: Don't mark positions with extractors or stations as dead-ends,
        even if agent is stuck there. The agent might need to return later.

        Args:
            state: Agent state
            position: Position to mark as dead end
            map_manager: Map manager to update
        """
        if position not in state.dead_end_positions:
            # Check if position has important objects
            if self._has_important_object(position, map_manager):
                self._logger.info(f"  STUCK: NOT marking {position} as dead-end (has important object)")
                return

            state.dead_end_positions.add(position)
            map_manager.mark_dead_end(position[0], position[1])
            self._logger.info(f"  STUCK: Marked {position} as dead end")

    def is_making_progress(
        self,
        state: HarvestState,
        steps_threshold: int = 20
    ) -> bool:
        """Check if agent has moved recently.

        Args:
            state: Agent state
            steps_threshold: Steps to check

        Returns:
            True if agent moved in recent steps
        """
        steps_since_motion = state.step_count - state.last_motion_step
        return steps_since_motion < steps_threshold

    def update_motion_tracking(self, state: HarvestState, moved: bool):
        """Update motion tracking counters.

        Args:
            state: Agent state
            moved: Whether agent moved this step
        """
        if moved:
            state.last_motion_step = state.step_count
            state.total_steps_without_motion = 0
        else:
            state.total_steps_without_motion += 1

        # Early termination check - if stuck for too long, give up
        if state.total_steps_without_motion > 100:
            self._logger.warning(
                f"  STUCK: No motion for {state.total_steps_without_motion} steps! "
                "Agent may be permanently stuck."
            )

    def _has_important_object(self, position: tuple[int, int], map_manager) -> bool:
        """Check if position contains an important object (extractor, station).

        Args:
            position: Position to check
            map_manager: Map manager

        Returns:
            True if position has extractor or station
        """
        from .map import MapCellType

        # Check if out of bounds
        row, col = position
        if not (0 <= row < map_manager.map_height and 0 <= col < map_manager.map_width):
            return False

        cell_type = map_manager.grid[row][col]

        # These cell types are important and should not be marked as dead-ends
        important_types = {
            MapCellType.CHARGER,
            MapCellType.ASSEMBLER,
            MapCellType.CHEST,
            MapCellType.CARBON_EXTRACTOR,
            MapCellType.OXYGEN_EXTRACTOR,
            MapCellType.GERMANIUM_EXTRACTOR,
            MapCellType.SILICON_EXTRACTOR,
        }

        return cell_type in important_types
