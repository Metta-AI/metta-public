"""Recovery system for harvest agents.

This module provides a unified recovery controller with explicit state machine
and evidence-based decisions for handling stuck states.

Architecture:
- StuckEvidence: Accumulates evidence from multiple sources
- RecoveryController: Single state machine with clear escalation
- RecoveryAction: Explicit recovery behaviors

Previous fragmented systems consolidated:
- OscillationDetector: Loop, small area, stationary detection
- DeadEndEscapeManager: Junction tracking, backtracking
- NavigationRecoveryManager: Escalating recovery levels
- Phase-level timeouts
"""

from .recovery_controller import RecoveryController, RecoveryState
from .stuck_evidence import StuckEvidence, StuckPattern

__all__ = [
    "RecoveryController",
    "RecoveryState",
    "StuckEvidence",
    "StuckPattern",
]
