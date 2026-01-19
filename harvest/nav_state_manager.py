"""Navigation state manager for harvest agents.

Centralizes all mutations to NavigationState to ensure consistent state
transitions and make the navigation lifecycle explicit.

Categories of state managed:
1. Path caching - cached_path, cached_path_target, cached_path_reach_adjacent
2. Recovery state - nav_failure_recovery_active, nav_failure_recovery_start_step
3. Move tracking - consecutive_failed_moves, last_successful_move_step
4. Dead-end state - backtrack_target_junction, backtrack_path, in_dead_end_corridor
5. Position history - position_history, breadcrumbs
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .constants import PositionTrackingThresholds

if TYPE_CHECKING:
    from .state import HarvestState, NavigationState, Position


class NavigationStateManager:
    """Centralizes navigation state mutations.

    Instead of directly mutating state.nav fields from multiple files,
    this manager provides explicit methods for each state transition.
    This makes the navigation lifecycle clearer and prevents inconsistent
    state combinations.
    """

    # =========================================================================
    # PATH CACHING
    # =========================================================================

    @staticmethod
    def clear_cached_path(nav: NavigationState) -> None:
        """Clear the cached path.

        Called when:
        - Path becomes invalid (position changed, obstacle detected)
        - Target reached
        - Navigation failure recovery starts
        """
        nav.cached_path = None
        nav.cached_path_target = None
        nav.cached_path_reach_adjacent = False

    @staticmethod
    def set_cached_path(
        nav: NavigationState,
        path: list[Position],
        target: Position,
        reach_adjacent: bool = False,
    ) -> None:
        """Set a new cached path.

        Args:
            nav: Navigation state
            path: The computed path
            target: Target position
            reach_adjacent: Whether to stop adjacent to target
        """
        nav.cached_path = path
        nav.cached_path_target = target
        nav.cached_path_reach_adjacent = reach_adjacent

    @staticmethod
    def consume_path_step(nav: NavigationState) -> Optional[Position]:
        """Consume and return the next step from the cached path.

        Returns:
            Next position, or None if path is empty/exhausted
        """
        if not nav.cached_path:
            return None

        next_pos = nav.cached_path.pop(0)

        # Clear path if exhausted
        if not nav.cached_path:
            nav.cached_path = None
            nav.cached_path_target = None
            nav.cached_path_reach_adjacent = False

        return next_pos

    # =========================================================================
    # MOVE TRACKING
    # =========================================================================

    @staticmethod
    def record_successful_move(nav: NavigationState, step_count: int) -> None:
        """Record that a move succeeded.

        Resets failure counters and updates success timestamp.

        Args:
            nav: Navigation state
            step_count: Current step number
        """
        nav.consecutive_failed_moves = 0
        nav.last_successful_move_step = step_count
        nav.total_steps_without_motion = 0
        nav.last_motion_step = step_count

    @staticmethod
    def record_failed_move(nav: NavigationState, count: int = 1) -> None:
        """Record that a move failed.

        Increments failure counter.

        Args:
            nav: Navigation state
            count: Number of failures to record (default 1)
        """
        nav.consecutive_failed_moves += count

    @staticmethod
    def record_same_position(nav: NavigationState, same_position_count: int) -> None:
        """Record that agent is at the same position as before.

        Used for navigation failure detection.

        Args:
            nav: Navigation state
            same_position_count: How many times we've been at this position
        """
        # Increment counter instead of using max() to avoid getting stuck at history limit
        # The same_position_count is limited by position_history max_length (10), so using max()
        # causes the counter to get stuck at 10 and never trigger emergency recovery
        nav.consecutive_failed_moves += 1
        nav.total_steps_without_motion += 1

    @staticmethod
    def record_motion(nav: NavigationState, step_count: int) -> None:
        """Record that the agent moved (position changed).

        Args:
            nav: Navigation state
            step_count: Current step number
        """
        nav.last_motion_step = step_count
        nav.total_steps_without_motion = 0

    @staticmethod
    def reset_failure_counters(nav: NavigationState) -> None:
        """Reset all failure-related counters.

        Called when agent is intentionally stationary (e.g., recharging)
        or when starting fresh navigation.
        """
        nav.consecutive_failed_moves = 0
        nav.total_steps_without_motion = 0
        nav.same_observation_count = 0

    # =========================================================================
    # RECOVERY STATE
    # =========================================================================

    @staticmethod
    def start_recovery(nav: NavigationState, step_count: int) -> None:
        """Start navigation failure recovery mode.

        Args:
            nav: Navigation state
            step_count: Current step number
        """
        if nav.nav_failure_recovery_active:
            return  # Already in recovery

        nav.nav_failure_recovery_active = True
        nav.nav_failure_recovery_start_step = step_count

        # Clear cached path to force fresh navigation
        NavigationStateManager.clear_cached_path(nav)

    @staticmethod
    def end_recovery(nav: NavigationState) -> None:
        """End navigation failure recovery mode."""
        nav.nav_failure_recovery_active = False
        nav.forced_exploration_direction = None

    @staticmethod
    def reset_recovery_state(nav: NavigationState) -> None:
        """Fully reset recovery-related state.

        Called when agent makes good progress and should exit recovery.
        """
        nav.consecutive_failed_moves = 0
        nav.same_observation_count = 0
        nav.nav_failure_recovery_active = False
        nav.forced_exploration_direction = None

    @staticmethod
    def advance_escape_direction(nav: NavigationState) -> int:
        """Advance to the next escape direction for oscillation recovery.

        Returns:
            The new direction index (0-3)
        """
        nav.nav_escape_direction_idx = (nav.nav_escape_direction_idx + 1) % 4
        return nav.nav_escape_direction_idx

    # =========================================================================
    # DEAD-END STATE
    # =========================================================================

    @staticmethod
    def clear_dead_end_state(nav: NavigationState) -> None:
        """Clear all dead-end tracking state.

        Called when exiting dead-end corridor or after successful backtrack.
        """
        nav.backtrack_target_junction = None
        nav.backtrack_path = None
        nav.in_dead_end_corridor = False

    @staticmethod
    def enter_dead_end_corridor(nav: NavigationState) -> None:
        """Mark that agent has entered a dead-end corridor."""
        nav.in_dead_end_corridor = True

    @staticmethod
    def set_backtrack_target(
        nav: NavigationState,
        junction: Position,
        path: Optional[list[Position]] = None,
    ) -> None:
        """Set the backtrack target junction and optional path.

        Args:
            nav: Navigation state
            junction: Junction to backtrack to
            path: Optional pre-computed path to junction
        """
        nav.backtrack_target_junction = junction
        nav.backtrack_path = path

    # =========================================================================
    # OBSERVATION TRACKING
    # =========================================================================

    @staticmethod
    def update_observation_hash(nav: NavigationState, obs_hash: int) -> bool:
        """Update the observation hash and check for repeated observations.

        Args:
            nav: Navigation state
            obs_hash: Hash of current observation

        Returns:
            True if observation is the same as previous
        """
        if obs_hash == nav.prev_obs_hash:
            nav.same_observation_count += 1
            return True
        else:
            nav.same_observation_count = 0
            nav.prev_obs_hash = obs_hash
            return False

    # =========================================================================
    # POSITION HISTORY
    # =========================================================================

    @staticmethod
    def add_to_position_history(
        nav: NavigationState,
        position: Position,
        max_length: int = PositionTrackingThresholds.POSITION_HISTORY_LENGTH,
    ) -> None:
        """Add a position to the position history.

        Maintains a fixed-size history by removing oldest entries.

        Args:
            nav: Navigation state
            position: Position to add
            max_length: Maximum history length
        """
        nav.position_history.append(position)
        if len(nav.position_history) > max_length:
            nav.position_history.pop(0)

    @staticmethod
    def clear_position_history(nav: NavigationState) -> None:
        """Clear the position history."""
        nav.position_history.clear()

    # =========================================================================
    # BREADCRUMBS
    # =========================================================================

    @staticmethod
    def add_breadcrumb(
        nav: NavigationState,
        position: Position,
        step_count: int,
        max_breadcrumbs: int = PositionTrackingThresholds.MAX_BREADCRUMBS,
    ) -> None:
        """Add a breadcrumb position.

        Maintains a fixed-size list by removing oldest entries.

        Args:
            nav: Navigation state
            position: Position to add
            step_count: Current step number
            max_breadcrumbs: Maximum number of breadcrumbs
        """
        nav.breadcrumbs.append(position)
        nav.last_breadcrumb_step = step_count

        if len(nav.breadcrumbs) > max_breadcrumbs:
            nav.breadcrumbs.pop(0)

    @staticmethod
    def clear_breadcrumbs(nav: NavigationState) -> None:
        """Clear all breadcrumbs."""
        nav.breadcrumbs.clear()

    # =========================================================================
    # COMPOUND OPERATIONS
    # =========================================================================

    @staticmethod
    def reset_for_new_episode(nav: NavigationState) -> None:
        """Reset all navigation state for a new episode.

        Called at episode start or after severe drift correction.
        """
        NavigationStateManager.clear_cached_path(nav)
        NavigationStateManager.clear_dead_end_state(nav)
        NavigationStateManager.reset_failure_counters(nav)
        NavigationStateManager.reset_recovery_state(nav)
        NavigationStateManager.clear_position_history(nav)
        NavigationStateManager.clear_breadcrumbs(nav)

        # Reset blocked cells tracking
        nav.failed_move_attempts.clear()
        nav.temporarily_blocked_cells.clear()
        nav.dead_end_positions.clear()
        nav.junction_positions.clear()
        nav.tried_directions_from_junction.clear()

    @staticmethod
    def handle_position_drift_correction(state: HarvestState) -> None:
        """Handle state updates after position drift correction.

        When position tracking detects and corrects drift, navigation
        state needs to be partially reset.

        Args:
            state: Full harvest state (needs position info)
        """
        nav = state.nav

        # Clear cached path - it was computed for wrong position
        NavigationStateManager.clear_cached_path(nav)

        # Reset failure counters - position was wrong, not truly stuck
        nav.consecutive_failed_moves = 0
