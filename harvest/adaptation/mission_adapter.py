"""Mission adapter for harvest agents.

Extracts mission configuration from PolicyEnvInterface and provides
adaptive parameters for agent behavior.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mettagrid.policy.policy_env_interface import PolicyEnvInterface


@dataclass
class RecipeInfo:
    """Extracted recipe information from assembler protocols.

    Contains both the recipe requirements and metadata about
    what the recipe produces.
    """

    # Resource requirements (excluding energy)
    requirements: dict[str, int] = field(default_factory=dict)

    # What the recipe produces
    output_resource: str = "heart"
    output_amount: int = 1

    # Energy cost (if any)
    energy_cost: int = 0

    @property
    def required_resources(self) -> set[str]:
        """Set of resource types needed for this recipe."""
        return set(self.requirements.keys())

    @property
    def total_resources_needed(self) -> int:
        """Total number of resources to gather."""
        return sum(self.requirements.values())

    def is_satisfied(self, inventory: dict[str, int]) -> bool:
        """Check if inventory satisfies this recipe.

        Args:
            inventory: Current resource counts

        Returns:
            True if all requirements are met
        """
        for resource, amount in self.requirements.items():
            if inventory.get(resource, 0) < amount:
                return False
        return True

    def missing_resources(self, inventory: dict[str, int]) -> dict[str, int]:
        """Get resources still needed.

        Args:
            inventory: Current resource counts

        Returns:
            Dict of resource -> amount still needed
        """
        missing = {}
        for resource, amount in self.requirements.items():
            current = inventory.get(resource, 0)
            if current < amount:
                missing[resource] = amount - current
        return missing


@dataclass
class TeamConfig:
    """Team configuration extracted from environment.

    Provides information about team composition for coordination.
    """

    num_agents: int = 1

    @property
    def is_solo(self) -> bool:
        """True if this is a single-agent mission."""
        return self.num_agents == 1

    @property
    def is_small_team(self) -> bool:
        """True if team has 2-4 agents."""
        return 2 <= self.num_agents <= 4

    @property
    def is_large_team(self) -> bool:
        """True if team has 5+ agents."""
        return self.num_agents >= 5

    @property
    def coordination_overhead(self) -> float:
        """Estimated overhead from coordination (0.0 to 1.0).

        Larger teams need more coordination, reducing effective throughput.
        """
        if self.is_solo:
            return 0.0
        elif self.is_small_team:
            return 0.1 + (self.num_agents - 2) * 0.05
        else:
            return 0.3 + min(0.2, (self.num_agents - 5) * 0.02)


@dataclass
class ObservationConfig:
    """Observation configuration from environment.

    Defines the observation window dimensions available to agents.
    """

    width: int = 11
    height: int = 11

    @property
    def half_width(self) -> int:
        """Half-width for centering calculations."""
        return self.width // 2

    @property
    def half_height(self) -> int:
        """Half-height for centering calculations."""
        return self.height // 2

    @property
    def view_radius(self) -> int:
        """Approximate radius agent can observe."""
        return min(self.half_width, self.half_height)

    @property
    def observation_area(self) -> int:
        """Total cells in observation window."""
        return self.width * self.height


class MissionAdapter:
    """Adapts agent behavior based on mission configuration.

    Extracts configuration from PolicyEnvInterface at initialization
    and provides adaptive parameters throughout the episode.

    Unlike MissionProfile (created mid-episode from observations),
    MissionAdapter has immediate access to environment configuration.
    """

    def __init__(self, env_info: PolicyEnvInterface, logger: logging.Logger | None = None):
        """Initialize mission adapter from environment interface.

        Args:
            env_info: Environment interface with mission configuration
            logger: Optional logger for debug output
        """
        self._logger = logger or logging.getLogger(__name__)

        # Extract configuration
        self.recipe = self._extract_recipe(env_info)
        self.team = TeamConfig(num_agents=env_info.num_agents)
        self.observation = ObservationConfig(
            width=env_info.obs_width,
            height=env_info.obs_height,
        )

        # Available tags for vibe coordination
        self.available_tags = set(env_info.tags)

        # Log extracted configuration
        self._logger.info(
            f"  ADAPTER: Initialized - recipe={self.recipe.requirements}, "
            f"team={self.team.num_agents} agents, "
            f"obs={self.observation.width}x{self.observation.height}"
        )

    def _extract_recipe(self, env_info: PolicyEnvInterface) -> RecipeInfo:
        """Extract heart recipe from assembler protocols.

        Args:
            env_info: Environment interface

        Returns:
            RecipeInfo with extracted requirements
        """
        for protocol in env_info.assembler_protocols:
            # Handle both dict and object access patterns
            output = self._get_resources(protocol, "output_resources")
            input_res = self._get_resources(protocol, "input_resources")

            if output.get("heart", 0) > 0:
                # Found heart recipe
                requirements = dict(input_res)
                energy = requirements.pop("energy", 0)

                # Validate: must require at least one gatherable resource
                gatherable = {"carbon", "oxygen", "germanium", "silicon"}
                if any(requirements.get(r, 0) > 0 for r in gatherable):
                    return RecipeInfo(
                        requirements=requirements,
                        output_resource="heart",
                        output_amount=output.get("heart", 1),
                        energy_cost=energy,
                    )

        # No valid recipe found - return empty
        self._logger.warning("  ADAPTER: No valid heart recipe found in assembler protocols!")
        return RecipeInfo()

    def _get_resources(self, protocol: Any, attr_name: str) -> dict[str, int]:
        """Extract resources dict from protocol (handles dict and object).

        Args:
            protocol: Protocol object or dict
            attr_name: Attribute name to extract

        Returns:
            Resources dict
        """
        if hasattr(protocol, attr_name):
            return getattr(protocol, attr_name, {}) or {}
        elif isinstance(protocol, dict):
            return protocol.get(attr_name, {}) or {}
        return {}

    def get_exploration_budget(self, map_size: str) -> int:
        """Get exploration budget based on map size.

        Larger maps need more exploration before giving up on finding resources.

        Args:
            map_size: "small", "medium", or "large"

        Returns:
            Number of steps to allocate for exploration
        """
        base_budget = 500

        # Scale by map size
        if map_size == "large":
            budget = base_budget * 3
        elif map_size == "medium":
            budget = base_budget * 2
        else:
            budget = base_budget

        # Scale by team size (more agents = faster exploration)
        if self.team.num_agents > 1:
            # Each additional agent provides ~20% more coverage
            coverage_bonus = 1 + (self.team.num_agents - 1) * 0.2
            budget = int(budget / coverage_bonus)

        return budget

    def get_resource_priority(self, inventory: dict[str, int]) -> list[str]:
        """Get prioritized list of resources to gather.

        Resources are prioritized by:
        1. How much is needed (descending)
        2. Natural gathering order (for consistent behavior)

        Args:
            inventory: Current resource counts

        Returns:
            List of resource types, most needed first
        """
        if not self.recipe.requirements:
            # No recipe - default order
            return ["carbon", "oxygen", "germanium", "silicon"]

        # Calculate deficits
        deficits = []
        for resource, needed in self.recipe.requirements.items():
            current = inventory.get(resource, 0)
            if current < needed:
                deficit = needed - current
                deficits.append((resource, deficit))

        # Sort by deficit (highest first)
        deficits.sort(key=lambda x: -x[1])

        return [r for r, _ in deficits]

    def should_craft(self, inventory: dict[str, int], energy: int) -> bool:
        """Check if agent should attempt crafting.

        Args:
            inventory: Current resource counts
            energy: Current energy

        Returns:
            True if ready to craft
        """
        if not self.recipe.requirements:
            return False

        # Need enough energy
        if energy <= self.recipe.energy_cost:
            return False

        return self.recipe.is_satisfied(inventory)

    def get_vibe_for_resource(self, resource: str) -> str | None:
        """Get the vibe tag for a resource type.

        Args:
            resource: Resource type (e.g., "carbon")

        Returns:
            Vibe tag if available, else None
        """
        vibe = f"{resource}_a"
        if vibe in self.available_tags:
            return vibe
        return None

    def estimate_completion_time(self, inventory: dict[str, int], extraction_rate: float = 0.1) -> int:
        """Estimate steps to complete recipe from current state.

        Args:
            inventory: Current resource counts
            extraction_rate: Resources gathered per step (average)

        Returns:
            Estimated steps to completion
        """
        if not self.recipe.requirements:
            return 0

        missing = self.recipe.missing_resources(inventory)
        total_missing = sum(missing.values())

        if total_missing == 0:
            return 0

        # Account for travel time between extractors
        travel_overhead = 10 * len(missing)  # ~10 steps per resource type

        # Account for team coordination
        coordination_factor = 1 + self.team.coordination_overhead

        return int((total_missing / extraction_rate + travel_overhead) * coordination_factor)
