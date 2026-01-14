"""Unified recovery controller with explicit state machine.

Consolidates multiple recovery systems into a single coherent controller
with explicit state transitions and escalating recovery strategies.

State Machine:
    NOMINAL → DETECTING → LIGHT → REPLAN → EXPLORE → RANDOM → HEALING
                ↑__________________________|

Each state has:
- Entry conditions (when to transition to this state)
- Actions (what to do in this state)
- Exit conditions (when recovery succeeded)
"""

from __future__ import annotations

import logging
import random
from dataclasses import dataclass
from enum import Enum, auto
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from harvest.belief import BeliefState
    from harvest.state import HarvestState

from .stuck_evidence import StuckEvidence, StuckPattern


class RecoveryState(Enum):
    """States in the recovery state machine."""

    NOMINAL = auto()  # Normal operation, no recovery needed
    DETECTING = auto()  # Accumulating evidence, not yet triggered
    LIGHT = auto()  # Light recovery: clear cache, try alternate path
    REPLAN = auto()  # Medium recovery: recompute path, try different target
    EXPLORE = auto()  # Exploration recovery: systematic direction exploration
    RANDOM = auto()  # Random walk recovery: desperate random moves
    HEALING = auto()  # Map healing: clear local map, reset landmarks


@dataclass
class RecoveryAction:
    """Action to take during recovery.

    Attributes:
        action_type: What kind of action to perform
        direction: Direction for move actions
        target: Target position for navigation actions
        clear_cache: Whether to clear path cache
        clear_map_radius: Radius of local map to clear (0 = don't clear)
        message: Log message describing the action
    """

    action_type: str  # "move", "noop", "explore", "navigate", "heal"
    direction: Optional[str] = None
    target: Optional[tuple[int, int]] = None
    clear_cache: bool = False
    clear_map_radius: int = 0
    message: str = ""


class RecoveryController:
    """Unified recovery controller with explicit state machine.

    Consolidates:
    - OscillationDetector detection logic
    - DeadEndEscapeManager backtracking
    - NavigationStateManager recovery flags
    - Phase timeout recovery

    Usage:
        controller = RecoveryController(logger)
        controller.update(state, belief, moved, obs_hash, in_dead_end)
        if controller.should_intervene():
            action = controller.get_recovery_action(state)
    """

    # Confidence thresholds for state transitions
    CONFIDENCE_DETECT = 0.3  # Start paying attention
    CONFIDENCE_LIGHT = 0.5  # Light recovery
    CONFIDENCE_REPLAN = 0.65  # Replan paths
    CONFIDENCE_EXPLORE = 0.75  # Systematic exploration
    CONFIDENCE_RANDOM = 0.85  # Random walk
    CONFIDENCE_HEALING = 0.95  # Map healing

    # Steps in each state before escalation
    LIGHT_MAX_STEPS = 30
    REPLAN_MAX_STEPS = 40
    EXPLORE_MAX_STEPS = 50
    RANDOM_MAX_STEPS = 60

    # Recovery exit threshold
    RECOVERY_EXIT_CONFIDENCE = 0.2

    def __init__(self, logger: Optional[logging.Logger] = None, rng=None):
        """Initialize recovery controller.

        Args:
            logger: Optional logger for debugging
            rng: Random number generator for deterministic behavior
        """
        self._logger = logger or logging.getLogger("RecoveryController")
        self._rng = rng if rng is not None else random.Random()

        # State machine
        self.state = RecoveryState.NOMINAL
        self._state_entry_step = 0
        self._steps_in_state = 0

        # Evidence accumulator
        self.evidence = StuckEvidence()

        # Recovery tracking
        self._exploration_direction_idx = 0
        self._exploration_directions = ["north", "east", "south", "west"]
        self._last_recovery_step = 0
        self._recovery_attempts = 0

    def update(
        self,
        state: HarvestState,
        belief: Optional[BeliefState] = None,
        moved: bool = True,
        obs_hash: Optional[int] = None,
        in_dead_end: bool = False,
    ) -> None:
        """Update recovery state from current observations.

        Call this every step to keep evidence and state up to date.

        Args:
            state: Current harvest state
            belief: Optional belief state
            moved: Whether agent moved since last step
            obs_hash: Hash of current observation
            in_dead_end: Whether in dead-end corridor
        """
        # Update evidence
        self.evidence.update(state, belief, moved, obs_hash, in_dead_end)
        self._steps_in_state += 1

        # Log periodically
        if state.step_count % 25 == 0:
            self._logger.debug(
                f"  RECOVERY: state={self.state.name}, "
                f"evidence={self.evidence.confidence:.2f}, "
                f"pattern={self.evidence.dominant_pattern.name}"
            )

        # State transitions
        self._update_state_machine(state)

    def _update_state_machine(self, state: HarvestState) -> None:
        """Update state machine based on evidence and time in state."""
        confidence = self.evidence.confidence

        # Check for recovery success (confidence dropped)
        if self.state != RecoveryState.NOMINAL and confidence < self.RECOVERY_EXIT_CONFIDENCE:
            self._exit_recovery(state, "confidence dropped")
            return

        # State-specific transitions
        if self.state == RecoveryState.NOMINAL:
            if confidence >= self.CONFIDENCE_DETECT:
                self._transition_to(RecoveryState.DETECTING, state)

        elif self.state == RecoveryState.DETECTING:
            if confidence >= self.CONFIDENCE_LIGHT:
                self._transition_to(RecoveryState.LIGHT, state)
            elif confidence < self.CONFIDENCE_DETECT:
                self._transition_to(RecoveryState.NOMINAL, state)

        elif self.state == RecoveryState.LIGHT:
            if confidence >= self.CONFIDENCE_REPLAN or self._steps_in_state > self.LIGHT_MAX_STEPS:
                self._transition_to(RecoveryState.REPLAN, state)
            elif confidence < self.CONFIDENCE_DETECT:
                self._exit_recovery(state, "light recovery succeeded")

        elif self.state == RecoveryState.REPLAN:
            if confidence >= self.CONFIDENCE_EXPLORE or self._steps_in_state > self.REPLAN_MAX_STEPS:
                self._transition_to(RecoveryState.EXPLORE, state)
            elif confidence < self.CONFIDENCE_LIGHT:
                self._transition_to(RecoveryState.LIGHT, state)

        elif self.state == RecoveryState.EXPLORE:
            if confidence >= self.CONFIDENCE_RANDOM or self._steps_in_state > self.EXPLORE_MAX_STEPS:
                self._transition_to(RecoveryState.RANDOM, state)
            elif confidence < self.CONFIDENCE_REPLAN:
                self._transition_to(RecoveryState.REPLAN, state)

        elif self.state == RecoveryState.RANDOM:
            if confidence >= self.CONFIDENCE_HEALING or self._steps_in_state > self.RANDOM_MAX_STEPS:
                self._transition_to(RecoveryState.HEALING, state)
            elif confidence < self.CONFIDENCE_EXPLORE:
                self._transition_to(RecoveryState.EXPLORE, state)

        elif self.state == RecoveryState.HEALING:
            # Healing is the last resort - stay until confidence drops
            if confidence < self.CONFIDENCE_RANDOM:
                self._transition_to(RecoveryState.RANDOM, state)
            # After healing, do partial reset of evidence
            if self._steps_in_state > 20:
                self.evidence.partial_reset()
                self._steps_in_state = 0

    def _transition_to(self, new_state: RecoveryState, state: HarvestState) -> None:
        """Transition to a new recovery state."""
        old_state = self.state
        self.state = new_state
        self._state_entry_step = state.step_count
        self._steps_in_state = 0

        if new_state != RecoveryState.NOMINAL:
            self._recovery_attempts += 1
            self._last_recovery_step = state.step_count

        self._logger.info(
            f"  RECOVERY: {old_state.name} → {new_state.name} "
            f"(confidence={self.evidence.confidence:.2f}, "
            f"pattern={self.evidence.dominant_pattern.name})"
        )

    def _exit_recovery(self, state: HarvestState, reason: str) -> None:
        """Exit recovery mode and return to nominal."""
        self._logger.info(
            f"  RECOVERY: Exiting recovery ({reason}), "
            f"returning to NOMINAL after {self._recovery_attempts} attempts"
        )
        self.state = RecoveryState.NOMINAL
        self._steps_in_state = 0
        self._recovery_attempts = 0
        self.evidence.partial_reset()

    def should_intervene(self) -> bool:
        """Check if recovery should take over decision making.

        Returns:
            True if recovery should intervene
        """
        # Intervene when in active recovery states
        return self.state in {
            RecoveryState.LIGHT,
            RecoveryState.REPLAN,
            RecoveryState.EXPLORE,
            RecoveryState.RANDOM,
            RecoveryState.HEALING,
        }

    def get_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Get the recovery action for current state.

        Args:
            state: Current harvest state

        Returns:
            RecoveryAction describing what to do
        """
        if self.state == RecoveryState.LIGHT:
            return self._light_recovery_action(state)
        elif self.state == RecoveryState.REPLAN:
            return self._replan_recovery_action(state)
        elif self.state == RecoveryState.EXPLORE:
            return self._explore_recovery_action(state)
        elif self.state == RecoveryState.RANDOM:
            return self._random_recovery_action(state)
        elif self.state == RecoveryState.HEALING:
            return self._healing_recovery_action(state)
        else:
            # Should not be called in NOMINAL or DETECTING
            return RecoveryAction(
                action_type="noop",
                message="Recovery not needed",
            )

    def _light_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Light recovery: clear cache, try continuing."""
        return RecoveryAction(
            action_type="continue",
            clear_cache=True,
            message="Light recovery: clearing path cache",
        )

    def _replan_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Replan recovery: suggest alternate target."""
        # Get dominant stuck pattern to inform recovery
        pattern = self.evidence.dominant_pattern

        if pattern == StuckPattern.DEAD_END:
            # Try backtracking
            return RecoveryAction(
                action_type="backtrack",
                clear_cache=True,
                message="Replan recovery: backtracking from dead end",
            )
        elif pattern == StuckPattern.OSCILLATION:
            # Try breaking the oscillation with alternate direction
            return RecoveryAction(
                action_type="explore",
                direction=self._get_next_exploration_direction(),
                clear_cache=True,
                message="Replan recovery: breaking oscillation",
            )
        else:
            return RecoveryAction(
                action_type="replan",
                clear_cache=True,
                message="Replan recovery: trying alternate path",
            )

    def _explore_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Exploration recovery: systematic direction exploration."""
        direction = self._get_next_exploration_direction()
        return RecoveryAction(
            action_type="move",
            direction=direction,
            clear_cache=True,
            message=f"Explore recovery: moving {direction}",
        )

    def _random_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Random recovery: desperate random moves."""
        direction = self._rng.choice(self._exploration_directions)
        return RecoveryAction(
            action_type="move",
            direction=direction,
            clear_cache=True,
            message=f"Random recovery: moving {direction}",
        )

    def _healing_recovery_action(self, state: HarvestState) -> RecoveryAction:
        """Healing recovery: clear local map, reset landmarks."""
        return RecoveryAction(
            action_type="heal",
            clear_cache=True,
            clear_map_radius=10,  # Clear 10-cell radius around agent
            message="Healing recovery: clearing local map",
        )

    def _get_next_exploration_direction(self) -> str:
        """Get next direction for systematic exploration."""
        direction = self._exploration_directions[self._exploration_direction_idx]
        self._exploration_direction_idx = (self._exploration_direction_idx + 1) % 4
        return direction

    def reset(self) -> None:
        """Reset controller to initial state."""
        self.state = RecoveryState.NOMINAL
        self._state_entry_step = 0
        self._steps_in_state = 0
        self.evidence.reset()
        self._exploration_direction_idx = 0
        self._recovery_attempts = 0

    def on_successful_action(self) -> None:
        """Called when agent successfully completes an action.

        Reduces evidence to allow recovery to exit faster.
        """
        if self.state != RecoveryState.NOMINAL:
            self.evidence.partial_reset()

    def __repr__(self) -> str:
        return (
            f"RecoveryController(state={self.state.name}, "
            f"evidence={self.evidence.confidence:.2f}, "
            f"steps={self._steps_in_state})"
        )
