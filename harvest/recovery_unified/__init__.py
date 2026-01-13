"""Unified recovery system for harvest agents (Phase 2 of refactoring).

This module consolidates multiple fragmented recovery systems into a single
coherent controller with explicit state machine and evidence-based decisions.

NOTE: This is the NEW recovery system (recovery_unified). The old system
(recovery.py with NavigationRecoveryManager) is still in use. During the
transition period, both systems coexist. The unified system will eventually
replace the old system completely.

Previous systems (to be replaced):
- OscillationDetector: Loop, small area, stationary detection
- DeadEndEscapeManager: Junction tracking, backtracking
- NavigationRecoveryManager: Escalating recovery levels
- Phase-level timeouts

New architecture:
- StuckEvidence: Accumulates evidence from multiple sources
- RecoveryController: Single state machine with clear escalation
- RecoveryAction: Explicit recovery behaviors
"""

from .recovery_controller import RecoveryController, RecoveryState
from .stuck_evidence import StuckEvidence, StuckPattern

__all__ = [
    "RecoveryController",
    "RecoveryState",
    "StuckEvidence",
    "StuckPattern",
]
