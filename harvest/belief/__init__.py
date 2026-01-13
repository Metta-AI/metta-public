"""Belief state management for harvest agents.

This module provides probabilistic state representation for robust decision-making
under uncertainty. Instead of point estimates, we maintain probability distributions
that track confidence and gracefully handle observation noise.

Key components:
- PositionBelief: Gaussian representation of agent position with uncertainty
- MapBelief: Cell-level confidence for occupancy information
- BeliefState: Unified belief container
- BeliefUpdater: Observation processing and belief updates
"""

from .belief_state import BeliefState
from .belief_updater import BeliefUpdater
from .position_belief import PositionBelief

__all__ = [
    "BeliefState",
    "BeliefUpdater",
    "PositionBelief",
]
