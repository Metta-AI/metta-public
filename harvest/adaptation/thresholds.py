"""Adaptive thresholds for harvest agents.

Computes dynamic thresholds based on mission profile and team configuration.
Centralizes all threshold logic for consistent scaling across the agent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .mission_adapter import MissionAdapter, TeamConfig


@dataclass
class EnergyThresholds:
    """Computed energy thresholds for a mission.

    These thresholds determine when agents enter/exit RECHARGE phase.
    """

    critical: int = 5  # MUST recharge immediately (survival)
    low: int = 15  # Should enter RECHARGE
    high: int = 50  # Stay in RECHARGE until this level


@dataclass
class NavigationThresholds:
    """Computed navigation thresholds for a mission.

    These thresholds determine recovery behavior.
    """

    failure_steps: int = 25  # Steps without progress before light recovery
    severe_steps: int = 50  # Steps before aggressive recovery
    random_walk_steps: int = 100  # Steps before random walk


@dataclass
class ExplorationThresholds:
    """Computed exploration thresholds for a mission.

    These control how much the agent explores before giving up.
    """

    search_radius: int = 100  # Max distance to search for targets
    budget: int = 500  # Steps to spend on exploration
    frontier_size: int = 20  # Frontier positions to track


@dataclass
class PhaseThresholds:
    """Computed phase timeouts for a mission.

    These prevent agents from getting stuck in phases.
    """

    assemble_timeout: int = 100
    recharge_timeout: int = 50
    deliver_timeout: int = 100
    blacklist_duration: int = 200


class AdaptiveThresholds:
    """Computes dynamic thresholds based on mission configuration.

    Thresholds scale based on:
    - Map size (larger maps need longer timeouts)
    - Team size (more agents = different coordination needs)
    - Observation radius (affects exploration efficiency)

    Usage:
        adapter = MissionAdapter(env_info)
        thresholds = AdaptiveThresholds(adapter, map_size="large")
        if energy <= thresholds.energy.low:
            # enter recharge
    """

    def __init__(
        self,
        adapter: MissionAdapter | None = None,
        map_size: str = "medium",
        team: TeamConfig | None = None,
    ):
        """Initialize adaptive thresholds.

        Args:
            adapter: Mission adapter (provides team config and obs dims)
            map_size: Map size classification ("small", "medium", "large")
            team: Team config override (uses adapter.team if not provided)
        """
        self._map_size = map_size
        self._team = team or (adapter.team if adapter else None)
        self._adapter = adapter

        # Compute all threshold categories
        self.energy = self._compute_energy_thresholds()
        self.navigation = self._compute_navigation_thresholds()
        self.exploration = self._compute_exploration_thresholds()
        self.phase = self._compute_phase_thresholds()

    def _map_scale_factor(self) -> float:
        """Get scaling factor based on map size."""
        if self._map_size == "large":
            return 1.5
        elif self._map_size == "medium":
            return 1.0
        else:
            return 0.7

    def _team_scale_factor(self) -> float:
        """Get scaling factor based on team size.

        Larger teams can afford shorter individual timeouts
        because other agents provide coverage.
        """
        if self._team is None:
            return 1.0

        if self._team.is_solo:
            return 1.0  # Solo: standard timeouts
        elif self._team.is_small_team:
            return 0.9  # Small team: slightly shorter
        else:
            return 0.8  # Large team: can afford shorter timeouts

    def _compute_energy_thresholds(self) -> EnergyThresholds:
        """Compute energy thresholds for this mission."""
        # Critical is fixed - survival threshold
        critical = 5

        # Low scales with map size (need more buffer on large maps)
        if self._map_size == "large":
            low = 25
            high = 80
        elif self._map_size == "medium":
            low = 15
            high = 50
        else:
            low = 10
            high = 30

        return EnergyThresholds(critical=critical, low=low, high=high)

    def _compute_navigation_thresholds(self) -> NavigationThresholds:
        """Compute navigation thresholds for this mission."""
        map_scale = self._map_scale_factor()
        team_scale = self._team_scale_factor()

        # Base values
        failure = 25
        severe = 50
        random = 100

        # Scale by map (larger maps = more patience)
        failure = int(failure * map_scale)
        severe = int(severe * map_scale)
        random = int(random * map_scale)

        # Scale by team (larger teams = less patience per agent)
        failure = int(failure * team_scale)
        severe = int(severe * team_scale)
        random = int(random * team_scale)

        return NavigationThresholds(
            failure_steps=failure,
            severe_steps=severe,
            random_walk_steps=random,
        )

    def _compute_exploration_thresholds(self) -> ExplorationThresholds:
        """Compute exploration thresholds for this mission."""
        # Search radius scales strongly with map size
        if self._map_size == "large":
            radius = 300
            budget = 1500
        elif self._map_size == "medium":
            radius = 200
            budget = 1000
        else:
            radius = 100
            budget = 500

        # Adjust budget for team size (more agents = faster coverage)
        if self._team and self._team.num_agents > 1:
            coverage_bonus = 1 + (self._team.num_agents - 1) * 0.2
            budget = int(budget / coverage_bonus)

        # Frontier size scales with observation radius
        frontier = 20
        if self._adapter:
            frontier = max(10, self._adapter.observation.view_radius * 2)

        return ExplorationThresholds(
            search_radius=radius,
            budget=budget,
            frontier_size=frontier,
        )

    def _compute_phase_thresholds(self) -> PhaseThresholds:
        """Compute phase timeout thresholds for this mission."""
        map_scale = self._map_scale_factor()

        # Base timeouts
        assemble = 100
        recharge = 50
        deliver = 100
        blacklist = 200

        # Scale by map
        assemble = int(assemble * map_scale)
        recharge = int(recharge * map_scale)
        deliver = int(deliver * map_scale)
        blacklist = int(blacklist * map_scale)

        return PhaseThresholds(
            assemble_timeout=assemble,
            recharge_timeout=recharge,
            deliver_timeout=deliver,
            blacklist_duration=blacklist,
        )

    def get_threshold(self, category: str, name: str) -> int:
        """Get a specific threshold value by category and name.

        Args:
            category: "energy", "navigation", "exploration", or "phase"
            name: Specific threshold name

        Returns:
            Threshold value

        Raises:
            KeyError: If category or name not found
        """
        thresholds = {
            "energy": self.energy,
            "navigation": self.navigation,
            "exploration": self.exploration,
            "phase": self.phase,
        }

        if category not in thresholds:
            raise KeyError(f"Unknown threshold category: {category}")

        obj = thresholds[category]
        if hasattr(obj, name):
            return getattr(obj, name)
        raise KeyError(f"Unknown threshold {name} in category {category}")
