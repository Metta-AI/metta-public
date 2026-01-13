"""Navigation failure detection for harvest agents.

Detects when navigation/pathfinding is failing, causing agents to:
- Oscillate between positions (navigation choosing same failing route)
- Stay in small areas (pathfinding unable to find paths to farther targets)
- Make no exploration progress (exploration strategy ineffective)

Note: Agents CANNOT get physically stuck in cogames - moves into obstacles
simply fail. What appears as "stuck" is actually repeated navigation failures."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .constants import NavFailureThresholds, RecoveryThresholds
from .map import MapCellType

if TYPE_CHECKING:
    from .state import HarvestState


class OscillationDetector:
    """Detects and handles navigation failures and oscillation.

    Three main navigation failure patterns:
    1. Position loop: Agent revisits same positions (navigation oscillating)
    2. Small area: Agent stays within a tiny region (pathfinding unable to escape)
    3. No progress: Agent isn't discovering new cells (exploration strategy ineffective)

    Recovery strategies:
    - Force exploration in a fixed direction
    - Navigate to known safe location (assembler)
    - Cycle through alternative directions
    """

    def __init__(self, logger):
        """Initialize oscillation detector.

        Args:
            logger: Logger instance
        """
        self._logger = logger

    def detect_nav_failure_loop(self, state: HarvestState) -> bool:
        """Detect if navigation is failing due to position oscillation.

        Checks if agent is revisiting the same small set of positions
        repeatedly, indicating navigation is choosing the same failing
        routes repeatedly.

        Args:
            state: Agent state

        Returns:
            True if oscillating between positions
        """
        # Need sufficient history for accurate detection
        if len(state.nav.position_history) < NavFailureThresholds.HISTORY_MIN_LENGTH:
            return False

        # Check multiple window sizes to catch different oscillation patterns

        # True oscillation: 2 positions in window (strict - clearly stuck)
        window = NavFailureThresholds.TRUE_OSCILLATION_WINDOW
        max_unique = NavFailureThresholds.TRUE_OSCILLATION_MAX_UNIQUE
        recent = state.nav.position_history[-window:]
        unique = set(recent)
        if len(unique) <= max_unique:
            self._logger.info(
                f"  NAV FAILURE: True oscillation detected! Only {len(unique)} unique positions "
                f"in last {window} steps: {unique}"
            )
            return True

        # Moderate oscillation: 3 positions in window
        window = NavFailureThresholds.MODERATE_OSCILLATION_WINDOW
        max_unique = NavFailureThresholds.MODERATE_OSCILLATION_MAX_UNIQUE
        recent = state.nav.position_history[-window:]
        unique = set(recent)
        if len(unique) <= max_unique:
            self._logger.info(
                f"  NAV FAILURE: Moderate oscillation detected! Only {len(unique)} unique positions "
                f"in last {window} steps: {unique}"
            )
            return True

        # Light oscillation: 5 positions in window (relaxed to allow corridor navigation)
        window = NavFailureThresholds.LIGHT_OSCILLATION_WINDOW
        max_unique = NavFailureThresholds.LIGHT_OSCILLATION_MAX_UNIQUE
        recent = state.nav.position_history[-window:]
        unique = set(recent)
        if len(unique) <= max_unique:
            self._logger.info(
                f"  NAV FAILURE: Light oscillation detected! Only {len(unique)} unique positions "
                f"in last {window} steps: {unique}"
            )
            return True

        return False

    def detect_nav_failure_small_area(
        self,
        state: HarvestState,
        check_window: int = NavFailureThresholds.SMALL_AREA_CHECK_WINDOW,
    ) -> bool:
        """Detect if navigation is failing due to small area constraint.

        Checks if agent's recent positions span a very small region,
        suggesting pathfinding is unable to find paths to farther targets.

        Args:
            state: Agent state
            check_window: Number of recent steps to check

        Returns:
            True if confined to small area
        """
        if len(state.nav.position_history) < check_window:
            return False

        recent_positions = state.nav.position_history[-check_window:]

        # Calculate bounding box of recent positions
        if not recent_positions:
            return False

        rows = [pos[0] for pos in recent_positions]
        cols = [pos[1] for pos in recent_positions]

        min_row, max_row = min(rows), max(rows)
        min_col, max_col = min(cols), max(cols)

        area_height = max_row - min_row + 1
        area_width = max_col - min_col + 1

        # Small area threshold - corridors and slow navigation shouldn't trigger stuck detection
        max_size = NavFailureThresholds.SMALL_AREA_MAX_SIZE
        if area_height <= max_size and area_width <= max_size:
            self._logger.info(
                f"  NAV FAILURE: Small area detected! "
                f"Confined to {area_height}x{area_width} region for {check_window} steps"
            )
            return True

        return False

    def detect_no_exploration_progress(
        self, state: HarvestState, map_manager, steps_threshold: int = NavFailureThresholds.EXPLORATION_PROGRESS_WINDOW
    ) -> bool:
        """Detect if navigation is failing to make exploration progress.

        Checks if agent hasn't discovered new cells for a long time,
        indicating navigation/exploration strategy is ineffective.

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
                self._logger.info(f"  NAV FAILURE: No exploration progress for {steps_since_progress} steps!")
                return True

        # Update tracking
        if current_explored > state.last_explored_count:
            state.last_exploration_progress_step = state.step_count
            state.last_explored_count = current_explored

        return False

    def detect_nav_failure_stationary(
        self, state: HarvestState, steps_threshold: int = NavFailureThresholds.STATIONARY_THRESHOLD
    ) -> bool:
        """Detect if navigation is failing to produce any movement.

        Checks if agent hasn't moved for several consecutive steps,
        indicating navigation is repeatedly choosing failing actions.

        Args:
            state: Agent state
            steps_threshold: Steps without movement to trigger

        Returns:
            True if stationary
        """
        if len(state.nav.position_history) < steps_threshold:
            return False

        # Check if all recent positions are the same
        recent_positions = state.nav.position_history[-steps_threshold:]
        unique_positions = set(recent_positions)

        if len(unique_positions) == 1:
            self._logger.info(f"  NAV FAILURE: Stationary for {steps_threshold} steps at {recent_positions[0]}")
            return True

        return False

    def detect_observation_loop(self, state: HarvestState) -> bool:
        """Detect if navigation is failing by observing repeated observations.

        More reliable than position-based detection because observations
        capture the full state including nearby objects and agents.

        Args:
            state: Agent state

        Returns:
            True if in observation loop
        """
        if state.current_obs is None:
            return False

        # Compute hash of current observation (simple: token count and first few tokens)
        obs_hash = self._compute_observation_hash(state.current_obs)

        if obs_hash == state.nav.prev_obs_hash:
            state.nav.same_observation_count += 1

            if state.nav.same_observation_count >= 5:
                self._logger.info(f"  NAV FAILURE: Same observation for {state.nav.same_observation_count} steps!")
                return True
        else:
            state.nav.same_observation_count = 0

        state.nav.prev_obs_hash = obs_hash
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

    def choose_escape_direction(self, state: HarvestState) -> str:
        """Choose a direction to escape from navigation failure.

        Uses cyclic direction selection to systematically try all directions.

        Args:
            state: Agent state

        Returns:
            Escape direction ("north", "south", "east", "west")
        """
        directions = ["north", "east", "south", "west"]

        # If we have a forced direction and navigation is failing, try next direction
        if state.nav.forced_exploration_direction:
            try:
                current_idx = directions.index(state.nav.forced_exploration_direction)
                next_idx = (current_idx + 1) % 4
                escape_direction = directions[next_idx]
            except ValueError:
                escape_direction = directions[state.nav.nav_escape_direction_idx % 4]
        else:
            # Use nav escape direction index to cycle through directions
            escape_direction = directions[state.nav.nav_escape_direction_idx % 4]

        state.nav.nav_escape_direction_idx = (state.nav.nav_escape_direction_idx + 1) % 4

        self._logger.info(f"  ESCAPE: Chose direction {escape_direction} to escape navigation failure")
        return escape_direction

    def reset_nav_failure_detection(self, state: HarvestState):
        """Reset navigation failure detection counters.

        Call this when agent successfully completes navigation or reaches a goal.

        Args:
            state: Agent state
        """
        state.nav.consecutive_failed_moves = 0
        state.nav.same_observation_count = 0
        state.nav.nav_failure_recovery_active = False
        state.nav.forced_exploration_direction = None

    def mark_dead_end(self, state: HarvestState, position: tuple[int, int], map_manager):
        """Mark a position as a dead end to avoid returning.

        Don't mark positions with extractors or stations as dead-ends,
        even if navigation is failing there. The agent might need to return later.

        Args:
            state: Agent state
            position: Position to mark as dead end
            map_manager: Map manager to update
        """
        if position not in state.nav.dead_end_positions:
            # Check if position has important objects
            if self._has_important_object(position, map_manager):
                self._logger.info(f"  DEAD-END: NOT marking {position} as dead-end (has important object)")
                return

            state.nav.dead_end_positions.add(position)
            map_manager.mark_dead_end(position[0], position[1])
            self._logger.info(f"  DEAD-END: Marked {position} as dead end")

    def is_making_progress(
        self, state: HarvestState, steps_threshold: int = NavFailureThresholds.PROGRESS_CHECK_WINDOW
    ) -> bool:
        """Check if agent has moved recently.

        Args:
            state: Agent state
            steps_threshold: Steps to check

        Returns:
            True if agent moved in recent steps
        """
        steps_since_motion = state.step_count - state.nav.last_motion_step
        return steps_since_motion < steps_threshold

    def update_motion_tracking(self, state: HarvestState, moved: bool):
        """Update motion tracking counters.

        Args:
            state: Agent state
            moved: Whether agent moved this step
        """
        if moved:
            state.nav.last_motion_step = state.step_count
            state.nav.total_steps_without_motion = 0
        else:
            state.nav.total_steps_without_motion += 1

        # Early termination check - if navigation failing for too long, give up
        if state.nav.total_steps_without_motion > RecoveryThresholds.LEVEL_2_STEPS:
            self._logger.warning(
                f"  NAV FAILURE: No motion for {state.nav.total_steps_without_motion} steps! "
                "Navigation may be permanently failing."
            )

    def _has_important_object(self, position: tuple[int, int], map_manager) -> bool:
        """Check if position contains an important object (extractor, station).

        Args:
            position: Position to check
            map_manager: Map manager

        Returns:
            True if position has extractor or station
        """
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
