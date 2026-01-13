"""Mission adaptation system for harvest agents.

This module provides mission-aware configuration that adapts agent behavior
based on environment characteristics detected at initialization time.

Key components:
- MissionAdapter: Extracts and adapts to mission configuration
- AdaptiveThresholds: Computes dynamic thresholds based on mission profile

Unlike the existing MissionProfile (created mid-episode from observations),
MissionAdapter extracts configuration directly from PolicyEnvInterface
at initialization, providing immediate access to:
- Heart recipe (from assembler_protocols)
- Team size (num_agents)
- Observation dimensions
- Available resource types

This enables better initial behavior without waiting for exploration.
"""

from .mission_adapter import MissionAdapter
from .thresholds import AdaptiveThresholds

__all__ = [
    "MissionAdapter",
    "AdaptiveThresholds",
]
