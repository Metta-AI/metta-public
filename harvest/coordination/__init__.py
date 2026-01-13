"""Vibe-based coordination protocol for harvest agents.

This module provides structured coordination using the mettagrid vibe system.
Agents broadcast intentions via vibes and react to teammate vibes for
emergent coordination without explicit message passing.

Key concepts:
- Vibe: A glyph/symbol an agent displays (visible to nearby agents)
- Intent: What the vibe communicates (e.g., "gathering carbon")
- Protocol: Rules for when to broadcast and how to react

Vibe Protocol for Harvest:
    carbon_a, oxygen_a, etc. → "I'm gathering this resource"
    heart_a → "I'm heading to craft"
    default → "I'm exploring/available"
    charger → "I need to recharge"

Response Rules:
    See teammate with carbon_a → Avoid carbon extractors they're near
    See teammate with heart_a at assembler → Wait my turn in craft queue
    See multiple teammates with same vibe → Spread out to different resources

This enables emergent load balancing without explicit negotiation.
"""

from .vibe_protocol import VibeIntent, VibeProtocol, VibeResponse

__all__ = [
    "VibeProtocol",
    "VibeIntent",
    "VibeResponse",
]
