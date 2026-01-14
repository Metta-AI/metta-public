"""Evidence accumulator for stuck detection.

Rather than using hard thresholds to trigger recovery, we accumulate
evidence from multiple sources and trigger when confidence crosses
a threshold. This provides more robust detection that's less sensitive
to transient conditions.

Inspired by evidence accumulator models from cognitive science.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harvest.belief import BeliefState
    from harvest.state import HarvestState, Position


class StuckPattern(Enum):
    """Types of stuck patterns we can detect."""

    NONE = auto()  # Not stuck
    OSCILLATION = auto()  # Bouncing between 2-5 positions
    SMALL_AREA = auto()  # Confined to small bounding box
    STATIONARY = auto()  # Not moving at all
    DEAD_END = auto()  # In dead-end corridor
    OBSERVATION_LOOP = auto()  # Same observations repeatedly
    POSITION_DRIFT = auto()  # Position tracking has failed


@dataclass
class EvidenceSource:
    """Evidence from a single detection source.

    Attributes:
        name: Source identifier
        weight: How much this source contributes to total confidence
        value: Current evidence value (0.0 to 1.0)
        decay_rate: How fast evidence decays when not triggered
        accumulation_rate: How fast evidence accumulates when triggered
    """

    name: str
    weight: float = 1.0
    value: float = 0.0
    decay_rate: float = 0.02
    accumulation_rate: float = 0.1

    def trigger(self, strength: float = 1.0) -> None:
        """Accumulate evidence when pattern detected.

        Args:
            strength: How strong the trigger is (0.0 to 1.0)
        """
        delta = self.accumulation_rate * strength
        self.value = min(1.0, self.value + delta)

    def decay(self) -> None:
        """Decay evidence when pattern not detected."""
        self.value = max(0.0, self.value - self.decay_rate)

    def reset(self) -> None:
        """Reset evidence to zero."""
        self.value = 0.0


@dataclass
class StuckEvidence:
    """Accumulates evidence of being stuck from multiple sources.

    Instead of triggering recovery on a single threshold crossing,
    we accumulate evidence over time. This provides:
    - Robustness to transient conditions
    - Smooth escalation rather than hard switches
    - Integration of multiple detection methods

    Usage:
        evidence = StuckEvidence()
        evidence.update(state, belief)
        if evidence.confidence > 0.8:
            # Trigger recovery
    """

    # Evidence sources
    oscillation: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="oscillation", weight=1.5, accumulation_rate=0.15
        )
    )
    small_area: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="small_area", weight=1.2, accumulation_rate=0.08
        )
    )
    stationary: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="stationary", weight=2.0, accumulation_rate=0.2
        )
    )
    dead_end: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="dead_end", weight=1.0, accumulation_rate=0.12
        )
    )
    observation_loop: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="observation_loop", weight=1.3, accumulation_rate=0.1
        )
    )
    position_drift: EvidenceSource = field(
        default_factory=lambda: EvidenceSource(
            name="position_drift", weight=1.8, accumulation_rate=0.15
        )
    )

    # Position history for pattern detection
    _position_history: list[Position] = field(default_factory=list)
    _max_history: int = 60

    # Observation hash for loop detection
    _prev_obs_hash: int = 0
    _same_obs_count: int = 0

    # Tracking
    _last_update_step: int = 0

    @property
    def sources(self) -> list[EvidenceSource]:
        """Get all evidence sources."""
        return [
            self.oscillation,
            self.small_area,
            self.stationary,
            self.dead_end,
            self.observation_loop,
            self.position_drift,
        ]

    @property
    def confidence(self) -> float:
        """Overall stuck confidence (0.0 to 1.0).

        Weighted combination of all evidence sources.
        """
        total_weight = sum(s.weight for s in self.sources)
        if total_weight == 0:
            return 0.0

        weighted_sum = sum(s.value * s.weight for s in self.sources)
        return weighted_sum / total_weight

    @property
    def dominant_pattern(self) -> StuckPattern:
        """Get the pattern with highest evidence."""
        pattern_map = {
            "oscillation": StuckPattern.OSCILLATION,
            "small_area": StuckPattern.SMALL_AREA,
            "stationary": StuckPattern.STATIONARY,
            "dead_end": StuckPattern.DEAD_END,
            "observation_loop": StuckPattern.OBSERVATION_LOOP,
            "position_drift": StuckPattern.POSITION_DRIFT,
        }

        max_source = max(self.sources, key=lambda s: s.value)
        if max_source.value < 0.3:
            return StuckPattern.NONE

        return pattern_map.get(max_source.name, StuckPattern.NONE)

    def update(
        self,
        state: HarvestState,
        belief: BeliefState | None = None,
        moved: bool = True,
        obs_hash: int | None = None,
        in_dead_end: bool = False,
    ) -> None:
        """Update evidence from current state.

        Args:
            state: Current harvest state
            belief: Optional belief state for position confidence
            moved: Whether agent moved since last step
            obs_hash: Hash of current observation for loop detection
            in_dead_end: Whether agent is in dead-end corridor
        """
        self._last_update_step = state.step_count

        # Update position history
        current_pos = (state.row, state.col)
        self._position_history.append(current_pos)
        if len(self._position_history) > self._max_history:
            self._position_history.pop(0)

        # Check each pattern and update evidence
        self._check_oscillation()
        self._check_small_area()
        self._check_stationary(moved)
        self._check_dead_end(in_dead_end)
        self._check_observation_loop(obs_hash)
        self._check_position_drift(belief)

    def _check_oscillation(self) -> None:
        """Check for oscillation patterns in position history."""
        if len(self._position_history) < 20:
            self.oscillation.decay()
            return

        # Check different oscillation patterns
        # True oscillation: 2 positions in 24 steps
        window = min(24, len(self._position_history))
        recent = self._position_history[-window:]
        unique = len(set(recent))

        if unique <= 2:
            self.oscillation.trigger(1.0)  # Strong trigger
            return

        # Moderate oscillation: 3 positions in 30 steps
        window = min(30, len(self._position_history))
        recent = self._position_history[-window:]
        unique = len(set(recent))

        if unique <= 3:
            self.oscillation.trigger(0.7)
            return

        # Light oscillation: 5 positions in 40 steps
        window = min(40, len(self._position_history))
        recent = self._position_history[-window:]
        unique = len(set(recent))

        if unique <= 5:
            self.oscillation.trigger(0.4)
            return

        # No oscillation detected
        self.oscillation.decay()

    def _check_small_area(self) -> None:
        """Check if confined to small bounding box."""
        if len(self._position_history) < 50:
            self.small_area.decay()
            return

        recent = self._position_history[-50:]
        rows = [pos[0] for pos in recent]
        cols = [pos[1] for pos in recent]

        height = max(rows) - min(rows) + 1
        width = max(cols) - min(cols) + 1

        # Small area: confined to 10x10 or smaller
        if height <= 10 and width <= 10:
            # Strength based on how small the area is
            area = height * width
            strength = 1.0 - (area / 100.0)  # Smaller = stronger
            self.small_area.trigger(max(0.3, strength))
        else:
            self.small_area.decay()

    def _check_stationary(self, moved: bool) -> None:
        """Check if agent is stationary."""
        if not moved:
            self.stationary.trigger(1.0)
        else:
            # Check if all recent positions are same
            if len(self._position_history) >= 10:
                recent = self._position_history[-10:]
                if len(set(recent)) == 1:
                    self.stationary.trigger(0.8)
                else:
                    self.stationary.decay()
            else:
                self.stationary.decay()

    def _check_dead_end(self, in_dead_end: bool) -> None:
        """Check for dead-end corridor."""
        if in_dead_end:
            self.dead_end.trigger(0.8)
        else:
            self.dead_end.decay()

    def _check_observation_loop(self, obs_hash: int | None) -> None:
        """Check for observation loop (same observations repeatedly)."""
        if obs_hash is None:
            self.observation_loop.decay()
            return

        if obs_hash == self._prev_obs_hash:
            self._same_obs_count += 1
            if self._same_obs_count >= 5:
                strength = min(1.0, self._same_obs_count / 10.0)
                self.observation_loop.trigger(strength)
        else:
            self._same_obs_count = 0
            self.observation_loop.decay()

        self._prev_obs_hash = obs_hash

    def _check_position_drift(self, belief: BeliefState | None) -> None:
        """Check for position tracking failure."""
        if belief is None:
            self.position_drift.decay()
            return

        # Low position confidence suggests drift
        if belief.position.confidence < 0.3:
            self.position_drift.trigger(0.6)
        elif belief.position.confidence < 0.5:
            self.position_drift.trigger(0.3)
        else:
            self.position_drift.decay()

        # High uncertainty also suggests drift
        if belief.position.uncertainty > 5.0:
            self.position_drift.trigger(0.5)

    def reset(self) -> None:
        """Reset all evidence to zero."""
        for source in self.sources:
            source.reset()
        self._position_history.clear()
        self._same_obs_count = 0

    def partial_reset(self) -> None:
        """Partial reset - reduce evidence but don't clear completely.

        Called when recovery makes some progress but isn't fully resolved.
        """
        for source in self.sources:
            source.value *= 0.5

    def __repr__(self) -> str:
        return (
            f"StuckEvidence(conf={self.confidence:.2f}, "
            f"pattern={self.dominant_pattern.name}, "
            f"osc={self.oscillation.value:.2f}, "
            f"stat={self.stationary.value:.2f})"
        )
