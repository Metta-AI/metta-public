"""Vibe-based coordination protocol implementation.

Provides structured rules for broadcasting intentions and reacting
to teammate vibes for emergent multi-agent coordination.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harvest.state import HarvestState
    from harvest.team_coordinator import TeammateState


class VibeIntent(Enum):
    """Semantic intent communicated by a vibe."""

    GATHERING_CARBON = auto()
    GATHERING_OXYGEN = auto()
    GATHERING_GERMANIUM = auto()
    GATHERING_SILICON = auto()
    CRAFTING = auto()
    DELIVERING = auto()
    RECHARGING = auto()
    EXPLORING = auto()
    IDLE = auto()


@dataclass
class VibeResponse:
    """Response to observing a teammate's vibe.

    Encapsulates what the agent should do in response to
    seeing a teammate with a particular vibe at a position.
    """

    # What to avoid (positions or resources)
    avoid_positions: list[tuple[int, int]] = field(default_factory=list)
    avoid_resources: list[str] = field(default_factory=list)

    # What to prioritize instead
    prefer_resources: list[str] = field(default_factory=list)
    prefer_positions: list[tuple[int, int]] = field(default_factory=list)

    # Coordination hints
    should_wait: bool = False  # Wait for teammate to finish
    should_help: bool = False  # Assist teammate
    priority_boost: int = 0  # Increase/decrease own priority

    # Reason for this response (for logging)
    reason: str = ""


class VibeProtocol:
    """Vibe-based coordination protocol.

    Provides:
    1. Vibe selection based on current state/intent
    2. Intent interpretation from observed vibes
    3. Response generation for coordination

    The protocol enables emergent load balancing:
    - Agents naturally spread across resources
    - Craft queue ordering emerges from vibe proximity
    - Collision avoidance through intent broadcasting
    """

    # Vibe name → Intent mapping
    VIBE_TO_INTENT = {
        "carbon_a": VibeIntent.GATHERING_CARBON,
        "oxygen_a": VibeIntent.GATHERING_OXYGEN,
        "germanium_a": VibeIntent.GATHERING_GERMANIUM,
        "silicon_a": VibeIntent.GATHERING_SILICON,
        "heart_a": VibeIntent.CRAFTING,
        "chest_a": VibeIntent.DELIVERING,
        "charger": VibeIntent.RECHARGING,
        "default": VibeIntent.EXPLORING,
    }

    # Intent → Vibe mapping (inverse)
    INTENT_TO_VIBE = {v: k for k, v in VIBE_TO_INTENT.items()}

    # Resource type → Gathering intent
    RESOURCE_TO_INTENT = {
        "carbon": VibeIntent.GATHERING_CARBON,
        "oxygen": VibeIntent.GATHERING_OXYGEN,
        "germanium": VibeIntent.GATHERING_GERMANIUM,
        "silicon": VibeIntent.GATHERING_SILICON,
    }

    def __init__(self, agent_id: int, logger: logging.Logger | None = None):
        """Initialize vibe protocol.

        Args:
            agent_id: This agent's ID
            logger: Optional logger
        """
        self._agent_id = agent_id
        self._logger = logger or logging.getLogger(__name__)

        # Track what vibes we've seen recently
        self._recent_teammate_vibes: dict[int, list[str]] = {}  # agent_id -> vibe history

        # Track our own vibe history
        self._my_vibe_history: list[str] = []

    def interpret_vibe(self, vibe: str) -> VibeIntent:
        """Convert vibe string to semantic intent.

        Args:
            vibe: Vibe string (e.g., "carbon_a")

        Returns:
            Interpreted intent
        """
        return self.VIBE_TO_INTENT.get(vibe, VibeIntent.EXPLORING)

    def select_vibe_for_intent(self, intent: VibeIntent) -> str:
        """Select vibe to broadcast for an intent.

        Args:
            intent: What we want to communicate

        Returns:
            Vibe string to broadcast
        """
        return self.INTENT_TO_VIBE.get(intent, "default")

    def select_vibe_for_resource(self, resource_type: str) -> str:
        """Select vibe for gathering a specific resource.

        Args:
            resource_type: "carbon", "oxygen", etc.

        Returns:
            Vibe string
        """
        intent = self.RESOURCE_TO_INTENT.get(resource_type, VibeIntent.EXPLORING)
        return self.select_vibe_for_intent(intent)

    def generate_response(
        self,
        state: HarvestState,
        teammate: TeammateState,
        my_intent: VibeIntent,
    ) -> VibeResponse:
        """Generate coordination response to a teammate's vibe.

        Args:
            state: Current agent state
            teammate: Teammate state with observed vibe
            my_intent: Our current intent

        Returns:
            VibeResponse with coordination hints
        """
        their_intent = self.interpret_vibe(teammate.last_seen_vibe)
        their_pos = teammate.last_seen_position

        response = VibeResponse()

        # Same resource gathering intent - avoid conflict
        if their_intent == my_intent and their_intent in [
            VibeIntent.GATHERING_CARBON,
            VibeIntent.GATHERING_OXYGEN,
            VibeIntent.GATHERING_GERMANIUM,
            VibeIntent.GATHERING_SILICON,
        ]:
            # They're gathering same resource - avoid their area
            response.avoid_positions.append(their_pos)

            # Find which extractors they're near and avoid them
            resource = self._intent_to_resource(their_intent)
            if resource:
                nearby_extractors = self._find_nearby_extractors(state, their_pos, resource)
                response.avoid_positions.extend(nearby_extractors)

            # Suggest other resources instead
            other_resources = self._get_other_needed_resources(state, resource)
            response.prefer_resources = other_resources

            response.reason = f"Teammate {teammate.agent_id} is gathering same resource"
            return response

        # They're crafting - respect craft queue
        if their_intent == VibeIntent.CRAFTING and my_intent == VibeIntent.CRAFTING:
            assembler_pos = state.discovery.stations.assembler
            if assembler_pos:
                their_dist = abs(their_pos[0] - assembler_pos[0]) + abs(their_pos[1] - assembler_pos[1])
                our_dist = abs(state.row - assembler_pos[0]) + abs(state.col - assembler_pos[1])

                # They're closer - wait for them
                if their_dist < our_dist:
                    response.should_wait = True
                    response.priority_boost = -1
                    response.reason = f"Teammate {teammate.agent_id} is closer to assembler"

            return response

        # They're recharging with low energy - give them space
        if their_intent == VibeIntent.RECHARGING:
            if teammate.last_seen_energy and teammate.last_seen_energy < 10:
                # They really need the charger - let them have it
                charger_pos = state.discovery.stations.charger
                if charger_pos:
                    response.avoid_positions.append(charger_pos)
                    response.should_wait = True
                    response.reason = f"Teammate {teammate.agent_id} needs charger urgently"

            return response

        # They need help (nav failing or very low energy)
        if teammate.needs_help:
            response.should_help = True
            response.reason = f"Teammate {teammate.agent_id} needs help"
            return response

        return response

    def _intent_to_resource(self, intent: VibeIntent) -> str | None:
        """Convert gathering intent to resource type."""
        mapping = {
            VibeIntent.GATHERING_CARBON: "carbon",
            VibeIntent.GATHERING_OXYGEN: "oxygen",
            VibeIntent.GATHERING_GERMANIUM: "germanium",
            VibeIntent.GATHERING_SILICON: "silicon",
        }
        return mapping.get(intent)

    def _find_nearby_extractors(
        self, state: HarvestState, pos: tuple[int, int], resource: str, radius: int = 5
    ) -> list[tuple[int, int]]:
        """Find extractors of a type near a position."""
        nearby = []
        extractors = state.discovery.extractors.get(resource, [])

        for extractor in extractors:
            dist = abs(extractor.position[0] - pos[0]) + abs(extractor.position[1] - pos[1])
            if dist <= radius:
                nearby.append(extractor.position)

        return nearby

    def _get_other_needed_resources(self, state: HarvestState, exclude: str | None) -> list[str]:
        """Get list of other needed resources."""
        if state.discovery.heart_recipe is None:
            return []

        needed = []
        for resource, amount in state.discovery.heart_recipe.items():
            if resource == "energy" or resource == exclude:
                continue
            current = getattr(state, resource, 0)
            if current < amount:
                needed.append(resource)

        return needed

    def get_recommended_vibe(self, state: HarvestState) -> str:
        """Get recommended vibe based on current state and teammates.

        Considers:
        - What we're currently doing
        - What resources we need
        - What teammates are doing (avoid overlap)

        Args:
            state: Current agent state

        Returns:
            Recommended vibe string
        """
        from harvest.state import HarvestPhase

        # Phase-based defaults
        if state.phase == HarvestPhase.RECHARGE:
            return "charger"
        elif state.phase == HarvestPhase.ASSEMBLE:
            return "heart_a"
        elif state.phase == HarvestPhase.DELIVER:
            return "default"  # Use default for delivery (deposit action requires it)

        # GATHER phase - select based on resource needs and teammate distribution
        if state.phase == HarvestPhase.GATHER:
            return self._select_gather_vibe(state)

        return "default"

    def _select_gather_vibe(self, state: HarvestState) -> str:
        """Select vibe for GATHER phase based on coordination.

        Tries to select a resource that:
        1. We actually need
        2. Fewer teammates are gathering

        Args:
            state: Current agent state

        Returns:
            Vibe string for gathering
        """
        if state.discovery.heart_recipe is None:
            return "default"

        # Count teammates gathering each resource
        resource_counts: dict[str, int] = {
            "carbon": 0,
            "oxygen": 0,
            "germanium": 0,
            "silicon": 0,
        }

        for teammate in state.teammates.values():
            if teammate.is_frozen:
                continue
            intent = self.interpret_vibe(teammate.last_seen_vibe)
            resource = self._intent_to_resource(intent)
            if resource and resource in resource_counts:
                resource_counts[resource] += 1

        # Find resources we need, sorted by fewest competitors
        needed_resources = []
        for resource, amount in state.discovery.heart_recipe.items():
            if resource == "energy":
                continue
            current = getattr(state, resource, 0)
            if current < amount:
                competitors = resource_counts.get(resource, 0)
                needed_resources.append((resource, competitors))

        if not needed_resources:
            return "default"

        # Sort by fewest competitors, then by resource name for consistency
        needed_resources.sort(key=lambda x: (x[1], x[0]))

        best_resource = needed_resources[0][0]
        return self.select_vibe_for_resource(best_resource)

    def count_teammates_with_intent(self, state: HarvestState, intent: VibeIntent) -> int:
        """Count active teammates with a specific intent.

        Args:
            state: Current agent state
            intent: Intent to count

        Returns:
            Number of teammates with this intent
        """
        count = 0
        for teammate in state.teammates.values():
            if teammate.is_frozen:
                continue
            if state.step_count - teammate.last_seen_step > 10:
                continue

            their_intent = self.interpret_vibe(teammate.last_seen_vibe)
            if their_intent == intent:
                count += 1

        return count

    def should_change_vibe(self, state: HarvestState, current_vibe: str) -> tuple[bool, str]:
        """Check if we should change our vibe.

        Args:
            state: Current agent state
            current_vibe: Our current vibe

        Returns:
            (should_change, new_vibe)
        """
        recommended = self.get_recommended_vibe(state)

        if recommended != current_vibe:
            return True, recommended

        return False, current_vibe
