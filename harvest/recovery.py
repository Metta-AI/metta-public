"""Navigation recovery protocol for harvest agents.

This module formalizes the escalating recovery system when agents
detect navigation failures (oscillation, stuck in small area, etc.).

Recovery proceeds through defined levels:
1. EXPLORATION - Try exploration-based movement
2. RANDOM - Try random valid directions
3. RETURN_TO_BASE - Navigate back to assembler/charger

This is NOT for physical stuck states (agents cannot get physically stuck
in cogames - moves into obstacles simply fail). Recovery addresses
ineffective navigation strategies.
"""

from __future__ import annotations

import random
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional

from .constants import RecoveryThresholds
from .nav_state_manager import NavigationStateManager

if TYPE_CHECKING:
    from logging import Logger

    from .deadend_escape import DeadEndEscapeManager
    from .map import MapManager
    from .pathfinding_manager import PathfindingManager
    from .state import HarvestState


class RecoveryLevel(Enum):
    """Escalating recovery levels.

    Each level represents a more aggressive recovery strategy.
    """

    NONE = auto()  # No recovery active
    EXPLORATION = auto()  # Level 1: Try exploration directions
    RANDOM = auto()  # Level 2: Try random valid moves
    RETURN_TO_BASE = auto()  # Level 3: Navigate back to safe zone


class NavigationRecoveryManager:
    """Manages escalating navigation failure recovery.

    When navigation failures are detected (oscillation, stuck in small area),
    this manager provides recovery actions through escalating levels:

    Level 1 (EXPLORATION): Use map manager's exploration system with
    dead-end escape to find a valid direction.

    Level 2 (RANDOM): Try random valid moves when exploration fails.

    Level 3 (RETURN_TO_BASE): Navigate back to assembler or charger
    as a last resort.

    The recovery state is stored in HarvestState.nav and the level is
    determined by how long recovery has been active.
    """

    def __init__(
        self,
        logger: Logger,
        pathfinding_manager: PathfindingManager,
        map_manager: MapManager,
        deadend_manager: DeadEndEscapeManager,
        rng,  # random.Random instance
    ):
        """Initialize recovery manager.

        Args:
            logger: Logger instance
            pathfinding_manager: For exploration and navigation
            map_manager: For map queries
            deadend_manager: For dead-end escape logic
            rng: Random number generator for determinism
        """
        self._logger = logger
        self._pathfinding_manager = pathfinding_manager
        self._map_manager = map_manager
        self._deadend_manager = deadend_manager
        self._rng = rng

    def get_current_level(self, state: HarvestState) -> RecoveryLevel:
        """Determine current recovery level based on duration.

        Args:
            state: Agent state

        Returns:
            Current recovery level
        """
        if not state.nav.nav_failure_recovery_active:
            return RecoveryLevel.NONE

        duration = state.step_count - state.nav.nav_failure_recovery_start_step

        if duration <= RecoveryThresholds.LEVEL_1_STEPS:
            return RecoveryLevel.EXPLORATION
        elif duration <= RecoveryThresholds.LEVEL_2_STEPS:
            return RecoveryLevel.RANDOM
        elif duration <= RecoveryThresholds.LEVEL_3_STEPS:
            return RecoveryLevel.RETURN_TO_BASE
        else:
            # Beyond level 3 - still in return to base, just for longer
            return RecoveryLevel.RETURN_TO_BASE

    def start_recovery(self, state: HarvestState) -> None:
        """Start navigation failure recovery.

        Args:
            state: Agent state
        """
        if state.nav.nav_failure_recovery_active:
            return  # Already in recovery

        self._logger.warning(f"  NAV RECOVERY: Starting recovery at step {state.step_count}")
        NavigationStateManager.start_recovery(state.nav, state.step_count)

    def end_recovery(self, state: HarvestState) -> None:
        """End navigation failure recovery.

        Args:
            state: Agent state
        """
        if not state.nav.nav_failure_recovery_active:
            return  # Not in recovery

        duration = state.step_count - state.nav.nav_failure_recovery_start_step
        self._logger.info(f"  NAV RECOVERY: Ended after {duration} steps")
        NavigationStateManager.end_recovery(state.nav)

    def try_recovery_action(self, state: HarvestState) -> Optional[tuple[str, str]]:
        """Try to get a recovery action for the current level.

        Args:
            state: Agent state

        Returns:
            Tuple of (action_name, reason) or None if no action found
        """
        if not state.nav.nav_failure_recovery_active:
            return None

        level = self.get_current_level(state)
        duration = state.step_count - state.nav.nav_failure_recovery_start_step

        # Clear cached path at start of recovery
        state.nav.cached_path = None
        state.nav.cached_path_target = None

        # CRITICAL: When position tracking is lost (belief_conf very low),
        # ALL world-coordinate-based recovery fails. Use observation-based movement instead.
        if state.belief.position.confidence < 0.3:
            self._logger.warning(
                f"  🚨 RECOVERY: Position tracking lost (conf={state.belief.position.confidence:.2f}), "
                "using observation-based movement"
            )
            return self._try_observation_based_recovery(state, duration)

        if level == RecoveryLevel.EXPLORATION:
            return self._try_level_1_exploration(state, duration)
        elif level == RecoveryLevel.RANDOM:
            return self._try_level_2_random(state, duration)
        elif level == RecoveryLevel.RETURN_TO_BASE:
            return self._try_level_3_return_to_base(state, duration)

        return None

    def _try_observation_based_recovery(self, state: HarvestState, duration: int) -> Optional[tuple[str, str]]:
        """Level 0 recovery: Observation-based movement when position tracking is lost.

        When belief_conf is very low, world coordinates are meaningless. Instead of using
        the corrupted map, just try moving in ANY direction and let the environment reject
        invalid moves. The agent can always ATTEMPT to move.

        Args:
            state: Agent state
            duration: Steps in recovery

        Returns:
            Tuple of (action_name, reason) - ALWAYS returns a direction, never None
        """
        directions = ["north", "south", "east", "west"]
        self._rng.shuffle(directions)

        # Just try moving in a random direction
        # Don't check state.occupancy - it's based on wrong position
        # Don't check the map - it's corrupted
        # Just TRY to move and let the environment handle it
        direction = directions[0]

        self._logger.info(
            f"  🎲 OBSERVATION RECOVERY: Trying {direction} (position lost, duration={duration})"
        )

        return (direction, f"obs_recovery_position_lost_{duration}")

    def _try_level_1_exploration(self, state: HarvestState, duration: int) -> Optional[tuple[str, str]]:
        """Level 1 recovery: Try exploration-based movement.

        Args:
            state: Agent state
            duration: Steps in recovery

        Returns:
            Tuple of (action_name, reason) or None
        """
        direction = self._pathfinding_manager.choose_exploration_direction(
            state, self._map_manager, self._deadend_manager
        )

        if direction is not None:
            return (direction, f"nav_failure_recovery_L1_exploring_{duration}s")

        return None

    def _try_level_2_random(self, state: HarvestState, duration: int) -> Optional[tuple[str, str]]:
        """Level 2 recovery: Try random valid moves.

        Args:
            state: Agent state
            duration: Steps in recovery

        Returns:
            Tuple of (action_name, reason) or None
        """
        directions = ["north", "south", "east", "west"]
        self._rng.shuffle(directions)

        for direction in directions:
            dr = -1 if direction == "north" else (1 if direction == "south" else 0)
            dc = -1 if direction == "west" else (1 if direction == "east" else 0)
            test_r, test_c = state.row + dr, state.col + dc

            # Check if direction is valid and not blocked
            if 0 <= test_r < state.map_height and 0 <= test_c < state.map_width:
                cell = state.occupancy[test_r][test_c] if state.occupancy else 0
                # Use value comparison since cell_type is passed as a type
                if cell != 2:  # OBSTACLE.value
                    self._logger.warning(f"  NAV RECOVERY L2: Random move {direction} (nav failing {duration} steps)")
                    return (direction, f"nav_failure_recovery_random_{duration}")

        return None

    def _try_level_3_return_to_base(self, state: HarvestState, duration: int) -> Optional[tuple[str, str]]:
        """Level 3 recovery: Navigate back to assembler/charger.

        Args:
            state: Agent state
            duration: Steps in recovery

        Returns:
            Tuple of (action_name, reason) or None
        """
        assembler_pos = state.discovery.stations.assembler
        charger_pos = state.discovery.stations.charger
        target = assembler_pos if assembler_pos else charger_pos

        if target:
            self._logger.error(f"  NAV RECOVERY L3: Navigating to safe zone (nav failing {duration} steps)")
            action = self._pathfinding_manager.navigate_to_position(state, target, reach_adjacent=True)
            if action:
                return (action.name, f"nav_failure_recovery_return_to_base_{duration}")

        return None

    def check_and_log_long_recovery(self, state: HarvestState) -> None:
        """Log warning if recovery has been active for a long time.

        Args:
            state: Agent state
        """
        if not state.nav.nav_failure_recovery_active:
            return

        duration = state.step_count - state.nav.nav_failure_recovery_start_step

        if duration > RecoveryThresholds.LONG_RECOVERY_WARNING:
            if not getattr(state, "termination_logged", False):
                self._logger.warning(f"  NAV RECOVERY: Long recovery - stuck for {duration} steps, still trying...")
                state.termination_logged = True
