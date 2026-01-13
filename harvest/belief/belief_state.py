"""Unified belief state container for harvest agents.

Provides a principled probabilistic representation of the agent's UNCERTAIN
knowledge about the world. Components track confidence and degrade gracefully.

IMPORTANT DISTINCTION - Facts vs Beliefs:
- FACTS (NOT in BeliefState): Inventory, energy, step count, current glyph
  These are directly observable from ego-centric perspective with NO uncertainty.
  We know exactly what's in our inventory and how much energy we have.

- BELIEFS (IN BeliefState): Position relative to world, object locations
  These require inference from observations and have inherent uncertainty.
  Our position is inferred by matching observed landmarks to known positions.
  Object positions are discovered at uncertain agent positions.

This module ONLY tracks beliefs (uncertain state), not facts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    pass

from .position_belief import PositionBelief


class ConfidenceLevel(Enum):
    """Categorical confidence levels for decision making."""

    HIGH = "high"  # confidence >= 0.8
    MEDIUM = "medium"  # 0.5 <= confidence < 0.8
    LOW = "low"  # 0.2 <= confidence < 0.5
    NONE = "none"  # confidence < 0.2

    @classmethod
    def from_value(cls, confidence: float) -> ConfidenceLevel:
        """Convert numeric confidence to categorical level."""
        if confidence >= 0.8:
            return cls.HIGH
        elif confidence >= 0.5:
            return cls.MEDIUM
        elif confidence >= 0.2:
            return cls.LOW
        else:
            return cls.NONE


@dataclass
class ObjectBelief:
    """Belief about a single object's position and existence.

    Attributes:
        position: Believed position (row, col)
        confidence: How confident we are it's at this position (0-1)
        last_observed_step: Step when we last observed this object
        observation_count: How many times we've observed it at this position
    """

    position: tuple[int, int]
    confidence: float = 0.0
    last_observed_step: int = 0
    observation_count: int = 0

    def observe(self, step: int, position_matches: bool = True) -> None:
        """Update belief after observing (or not observing) object.

        Args:
            step: Current step number
            position_matches: True if object seen at expected position
        """
        self.last_observed_step = step

        if position_matches:
            self.observation_count += 1
            # Confidence increases with observations, asymptotes to 1.0
            self.confidence = min(1.0, self.confidence + 0.2 * (1 - self.confidence))
        else:
            # Object not where expected - confidence decreases
            self.confidence *= 0.7

    def decay(self, steps_since_observation: int) -> None:
        """Decay confidence over time when object not observed.

        Args:
            steps_since_observation: Steps since last observation
        """
        # Slow decay - objects don't move
        decay_rate = 0.001 * steps_since_observation
        self.confidence = max(0.0, self.confidence - decay_rate)


@dataclass
class StationBeliefs:
    """Beliefs about station positions.

    Each station (assembler, chest, charger) has its own ObjectBelief
    tracking position confidence.
    """

    assembler: Optional[ObjectBelief] = None
    chest: Optional[ObjectBelief] = None
    charger: Optional[ObjectBelief] = None

    def get(self, station_type: str) -> Optional[ObjectBelief]:
        """Get belief for a station type."""
        if station_type == "assembler":
            return self.assembler
        elif station_type == "chest":
            return self.chest
        elif station_type == "charger":
            return self.charger
        return None

    def set(self, station_type: str, belief: ObjectBelief) -> None:
        """Set belief for a station type."""
        if station_type == "assembler":
            self.assembler = belief
        elif station_type == "chest":
            self.chest = belief
        elif station_type == "charger":
            self.charger = belief


@dataclass
class BeliefState:
    """Unified belief state for the harvest agent.

    This is the primary interface for probabilistic state management.
    Instead of directly modifying HarvestState fields, components should
    update BeliefState and let the belief system decide when confidence
    is high enough to commit changes.

    Attributes:
        position: Probabilistic position belief
        stations: Beliefs about station positions
        step_count: Current step number (for decay calculations)
        last_map_update_step: Step when map was last safely updated
    """

    # Core position belief
    position: PositionBelief = field(default_factory=PositionBelief)

    # Station beliefs
    stations: StationBeliefs = field(default_factory=StationBeliefs)

    # Extractor beliefs: resource_type -> list of ObjectBelief
    extractors: dict[str, list[ObjectBelief]] = field(
        default_factory=lambda: {
            "carbon": [],
            "oxygen": [],
            "germanium": [],
            "silicon": [],
        }
    )

    # Timing
    step_count: int = 0
    last_map_update_step: int = 0

    # Navigation state tracking (derived from position belief)
    consecutive_position_stable_steps: int = 0
    position_stable_threshold: int = 3

    def update_step(self, step: int) -> None:
        """Update step count and perform time-based updates.

        Args:
            step: Current step number
        """
        self.step_count = step

        # Track position stability
        if self.position.should_trust():
            self.consecutive_position_stable_steps += 1
        else:
            self.consecutive_position_stable_steps = 0

    def can_update_map(self) -> bool:
        """Check if it's safe to update the map.

        Uses conservative criteria to prevent map corruption
        from uncertain position updates.

        Returns:
            True if map can be safely updated
        """
        # Must have stable position belief
        if not self.position.should_update_map():
            return False

        # Must have been stable for multiple steps
        if self.consecutive_position_stable_steps < self.position_stable_threshold:
            return False

        return True

    def get_position_confidence_level(self) -> ConfidenceLevel:
        """Get categorical position confidence level."""
        return ConfidenceLevel.from_value(self.position.confidence)

    def add_extractor_belief(
        self,
        resource_type: str,
        position: tuple[int, int],
        step: int,
    ) -> None:
        """Add or update extractor belief.

        If an extractor at similar position exists, update it.
        Otherwise add new belief.

        Args:
            resource_type: Type of resource (carbon, oxygen, etc.)
            position: Observed position
            step: Current step number
        """
        if resource_type not in self.extractors:
            return

        # Check for existing belief at same position (within 2 cells)
        for belief in self.extractors[resource_type]:
            dist = abs(belief.position[0] - position[0]) + abs(belief.position[1] - position[1])
            if dist <= 2:
                # Update existing belief
                belief.observe(step, position_matches=(dist == 0))
                return

        # Add new belief
        new_belief = ObjectBelief(
            position=position,
            confidence=0.3,  # Start with some confidence
            last_observed_step=step,
            observation_count=1,
        )
        self.extractors[resource_type].append(new_belief)

    def update_station_belief(
        self,
        station_type: str,
        position: tuple[int, int],
        step: int,
    ) -> None:
        """Update belief about a station's position.

        Args:
            station_type: Type of station (assembler, chest, charger)
            position: Observed position
            step: Current step number
        """
        existing = self.stations.get(station_type)

        if existing is None:
            # First observation
            self.stations.set(
                station_type,
                ObjectBelief(
                    position=position,
                    confidence=0.4,
                    last_observed_step=step,
                    observation_count=1,
                ),
            )
        else:
            # Check if position matches
            dist = abs(existing.position[0] - position[0]) + abs(existing.position[1] - position[1])
            if dist <= 1:
                existing.observe(step, position_matches=True)
            elif dist > 5:
                # Significant position change - might be drift
                # Only update if our position confidence is high
                if self.position.confidence > 0.8:
                    # Trust new observation
                    self.stations.set(
                        station_type,
                        ObjectBelief(
                            position=position,
                            confidence=0.4,
                            last_observed_step=step,
                            observation_count=1,
                        ),
                    )
                else:
                    # Don't trust - our position might be wrong
                    existing.confidence *= 0.9

    def get_high_confidence_station(self, station_type: str) -> Optional[tuple[int, int]]:
        """Get station position only if confidence is high.

        Args:
            station_type: Type of station

        Returns:
            Position if confidence is high, None otherwise
        """
        belief = self.stations.get(station_type)
        if belief and belief.confidence >= 0.7:
            return belief.position
        return None

    def get_high_confidence_extractors(
        self,
        resource_type: str,
        min_confidence: float = 0.5,
    ) -> list[tuple[int, int]]:
        """Get extractor positions above confidence threshold.

        Args:
            resource_type: Type of resource
            min_confidence: Minimum confidence threshold

        Returns:
            List of (row, col) positions
        """
        if resource_type not in self.extractors:
            return []

        return [
            belief.position
            for belief in self.extractors[resource_type]
            if belief.confidence >= min_confidence
        ]

    def reset_on_drift(self) -> None:
        """Reset beliefs when severe drift is detected.

        Called when position tracking detects the agent's position
        estimate has become unreliable.
        """
        # Reset position confidence but keep mean
        self.position.confidence = 0.0
        self.position.variance_row = 25.0
        self.position.variance_col = 25.0
        self.position.triangulation_count = 0

        # Reduce confidence in all object beliefs
        for belief in [self.stations.assembler, self.stations.chest, self.stations.charger]:
            if belief:
                belief.confidence *= 0.3

        for resource_beliefs in self.extractors.values():
            for belief in resource_beliefs:
                belief.confidence *= 0.3

        self.consecutive_position_stable_steps = 0

    def __repr__(self) -> str:
        return (
            f"BeliefState(pos={self.position}, "
            f"step={self.step_count}, "
            f"can_update_map={self.can_update_map()})"
        )
