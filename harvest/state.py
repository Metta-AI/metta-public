"""State definitions for harvest policy.

This module contains HarvestState and related data classes to avoid circular imports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Iterator, Optional

from .pathfinding_fast import PathCache

if TYPE_CHECKING:
    from mettagrid.simulator import Action
    from mettagrid.simulator.interface import AgentObservation

    from .belief import BeliefState
    from .types import ParsedTokens

from .team_coordinator import (
    CraftQueueEntry,
    ResourceClaim,
    TeammateState,
    TeamRole,
    TeamState,
)

# Type aliases for common position-based types
Position = tuple[int, int]  # (row, col) position on the map


class HarvestPhase(Enum):
    """Phases for the harvest mission."""

    GATHER = "gather"  # Collect resources from extractors
    ASSEMBLE = "assemble"  # Craft hearts at the assembler
    DELIVER = "deliver"  # Deposit hearts in the chest
    RECHARGE = "recharge"  # Restore energy at the charger


class StationType(Enum):
    """Types of stations in the harvest mission.

    Provides type-safe station identification instead of string keys.
    """

    ASSEMBLER = "assembler"
    CHEST = "chest"
    CHARGER = "charger"


@dataclass
class StationLocations:
    """Type-safe storage for station positions.

    Replaces the stringly-typed dict[str, Position | None] with a proper
    dataclass that provides compile-time type checking and IDE autocomplete.

    Provides iteration methods for backward compatibility with code that
    iterates over stations.

    Uncertainty tracking: When position drift is detected, stations are marked
    as "uncertain" rather than cleared. This allows the agent to:
    1. Keep the approximate position for navigation
    2. Prioritize re-discovering uncertain landmarks visually
    3. Restore certainty when re-found through observation
    """

    assembler: Position | None = None
    chest: Position | None = None
    charger: Position | None = None

    # Uncertainty flags - True means position is uncertain due to drift
    assembler_uncertain: bool = False
    chest_uncertain: bool = False
    charger_uncertain: bool = False

    def items(self) -> Iterator[tuple[str, Position | None]]:
        """Iterate over station types and positions.

        Yields:
            Tuples of (station_type_str, position_or_none)
        """
        yield ("assembler", self.assembler)
        yield ("chest", self.chest)
        yield ("charger", self.charger)

    def values(self) -> Iterator[Position | None]:
        """Iterate over station positions.

        Yields:
            Position or None for each station type
        """
        yield self.assembler
        yield self.chest
        yield self.charger

    def count_discovered(self) -> int:
        """Count how many stations have been discovered.

        Returns:
            Number of stations with non-None positions
        """
        return sum(1 for pos in self.values() if pos is not None)

    def get(self, station_type: StationType) -> Position | None:
        """Get station position by type.

        Args:
            station_type: The station type to look up

        Returns:
            Position or None
        """
        if station_type == StationType.ASSEMBLER:
            return self.assembler
        elif station_type == StationType.CHEST:
            return self.chest
        elif station_type == StationType.CHARGER:
            return self.charger
        return None

    def set(self, station_type: StationType, position: Position | None) -> None:
        """Set station position by type.

        Args:
            station_type: The station type to set
            position: The position, or None to clear
        """
        if station_type == StationType.ASSEMBLER:
            self.assembler = position
        elif station_type == StationType.CHEST:
            self.chest = position
        elif station_type == StationType.CHARGER:
            self.charger = position


@dataclass
class LandmarkObservation:
    """A landmark observation for position tracking and verification."""

    observed_position: Position  # Position in observation window
    tag_id: int  # Unique identifier for this landmark


@dataclass
class ExtractorRevisit:
    """Schedule for revisiting an extractor after cooldown."""

    position: Position
    resource_type: str  # e.g., "carbon", "oxygen", "germanium", "silicon"
    revisit_after_step: int  # Step number when extractor should be ready


@dataclass
class ChargerInfo:
    """Track quality/reliability of a charger."""

    position: Position
    times_approached: int = 0
    times_successfully_used: int = 0
    last_attempt_step: int = 0
    navigation_failures: int = 0

    @property
    def success_rate(self) -> float:
        """Success rate for this charger (0.0 to 1.0)."""
        if self.times_approached == 0:
            return 1.0  # Optimistic for new chargers
        return self.times_successfully_used / self.times_approached

    @property
    def is_reliable(self) -> bool:
        """True if this charger has proven reliable."""
        if self.navigation_failures >= 5:
            return False
        return self.success_rate > 0.5 or self.times_approached < 3


@dataclass
class MissionProfile:
    """Detected mission characteristics for adaptive thresholds.

    This dataclass stores mission-specific configuration that adapts the agent's
    behavior based on detected map characteristics. It's created early in the
    episode and used throughout to scale timeouts, energy thresholds, and recovery
    strategies appropriately for the mission type.
    """

    map_size: str  # "small", "medium", "large"
    has_caves: bool = False  # Caves detected (complex navigation)
    has_distant_resources: bool = False  # Resources far from spawn

    # Computed metrics (set during profile creation)
    estimated_total_cells: int = 0  # Estimated map size in cells
    station_density: float = 1.0  # Stations per 100 cells (1.0 = normal density)
    max_station_distance: int = 0  # Max Manhattan distance between known stations

    def get_adaptive_threshold(self, name: str) -> int:
        """Get a threshold value scaled for this mission's characteristics.

        Centralizes threshold lookup and provides consistent scaling based on
        map size and other mission characteristics.

        Args:
            name: Threshold name (e.g., "recharge_low", "nav_failure_timeout")

        Returns:
            Scaled threshold value
        """
        from .constants import EnergyThresholds, PhaseTimeouts, RecoveryThresholds

        # Energy thresholds
        if name == "recharge_critical":
            return EnergyThresholds.CRITICAL
        elif name == "recharge_low":
            if self.map_size == "large":
                return EnergyThresholds.LARGE_LOW
            elif self.map_size == "medium":
                return EnergyThresholds.MEDIUM_LOW
            return EnergyThresholds.SMALL_LOW
        elif name == "recharge_high":
            if self.map_size == "large":
                return EnergyThresholds.LARGE_HIGH
            elif self.map_size == "medium":
                return EnergyThresholds.MEDIUM_HIGH
            return EnergyThresholds.SMALL_HIGH

        # Navigation failure thresholds
        elif name == "nav_failure_threshold":
            base = RecoveryThresholds.LEVEL_1_STEPS
            if self.map_size == "large":
                return base  # Full threshold for large maps
            elif self.map_size == "medium":
                return int(base * 0.8)  # 80% for medium
            return int(base * 0.6)  # 60% for small

        # Phase timeouts
        elif name == "assemble_timeout":
            base = PhaseTimeouts.ASSEMBLE_TIMEOUT
            if self.map_size == "large":
                return int(base * 1.5)  # 50% longer for large maps
            return base
        elif name == "recharge_timeout":
            base = PhaseTimeouts.RECHARGE_TIMEOUT
            if self.map_size == "large":
                return int(base * 1.5)
            return base

        # Exploration thresholds
        elif name == "exploration_search_radius":
            if self.map_size == "large":
                return 300
            elif self.map_size == "medium":
                return 200
            return 100

        # Default: return a reasonable default
        return 50

    @property
    def recharge_critical(self) -> int:
        """Critical energy threshold - MUST recharge immediately."""
        return self.get_adaptive_threshold("recharge_critical")

    @property
    def recharge_low(self) -> int:
        """Low energy threshold - enter RECHARGE phase."""
        return self.get_adaptive_threshold("recharge_low")

    @property
    def recharge_high(self) -> int:
        """High energy threshold - stay in RECHARGE until this level."""
        return self.get_adaptive_threshold("recharge_high")

    @property
    def nav_failure_threshold(self) -> int:
        """Steps of navigation failure before triggering recovery."""
        return self.get_adaptive_threshold("nav_failure_threshold")


@dataclass
class DiscoveryState:
    """Discovery-related state for world knowledge.

    Groups all fields related to:
    - Extractor discovery and tracking
    - Station discovery (assembler, chest, charger)
    - Resource scarcity and availability
    - Charger quality tracking
    """

    # Discovered extractors by resource type (list of ExtractorInfo)
    extractors: dict[str, list] = field(
        default_factory=lambda: {
            "carbon": [],
            "oxygen": [],
            "germanium": [],
            "silicon": [],
        }
    )

    # Proactive revisiting: extractors to check back on
    extractors_to_revisit: dict[Position, ExtractorRevisit] = field(default_factory=dict)

    # Single-use tracking - extractors we've exhausted
    used_extractors: set[Position] = field(default_factory=set)

    # Blocked extractor tracking - extractors with path failures
    blocked_extractors: dict[Position, int] = field(default_factory=dict)

    # Track how many times each extractor has been blocked for navigation failures
    # After 3+ blocks, permanently mark as inaccessible
    extractor_block_count: dict[Position, int] = field(default_factory=dict)

    # Temporarily blacklisted extractors (short blacklist to try alternatives)
    blacklisted_extractors: dict[Position, int] = field(default_factory=dict)

    # Discovered stations (typed dataclass instead of stringly-typed dict)
    stations: StationLocations = field(default_factory=StationLocations)
    discovered_assemblers: set[Position] = field(default_factory=set)
    discovered_chests: set[Position] = field(default_factory=set)

    # Charger tracking: charger_info is the single source of truth
    # Contains both positions AND reliability data
    charger_info: dict[Position, ChargerInfo] = field(default_factory=dict)

    @property
    def discovered_chargers(self) -> list[Position]:
        """Get list of all discovered charger positions (derived from charger_info)."""
        return list(self.charger_info.keys())

    @property
    def found_initial_charger(self) -> bool:
        """Check if any charger has been discovered (derived from charger_info)."""
        return len(self.charger_info) > 0

    # Resource tracking
    scarce_resources: set[str] = field(default_factory=set)
    found_resource_types: set[str] = field(default_factory=set)
    heart_recipe: Optional[dict[str, int]] = None

    # Extraction attempt tracking: position -> consecutive failed attempts
    # Tracks how many times we tried to extract but got no resources
    extraction_attempts: dict[Position, int] = field(default_factory=dict)

    # Last inventory snapshot for detecting successful extraction
    # Maps resource_type -> quantity from previous step
    last_inventory_snapshot: dict[str, int] = field(default_factory=dict)

    # Station position correction tracking
    # When drift is detected, track how many times we see the "alternate" position
    # If we see it repeatedly, update to the new position (original was likely wrong)
    # Format: {station_type: {position: consecutive_observation_count}}
    station_alternate_observations: dict[str, dict[Position, int]] = field(
        default_factory=lambda: {"assembler": {}, "chest": {}, "charger": {}}
    )


@dataclass
class NavigationState:
    """Navigation-related state for pathfinding and movement.

    Groups all fields related to:
    - Path caching and following
    - Navigation failure detection and recovery
    - Position history and breadcrumb navigation
    - Dead-end escape and junction tracking
    """

    # Path caching for efficient navigation
    cached_path: Optional[list[Position]] = None
    cached_path_target: Optional[Position] = None
    cached_path_reach_adjacent: bool = False

    # Navigation failure recovery - cycle through directions when nav is failing
    nav_escape_direction_idx: int = 0
    nav_failure_recovery_active: bool = False
    nav_failure_recovery_start_step: int = 0

    # Drift detection - track consecutive failed moves
    consecutive_failed_moves: int = 0
    last_successful_move_step: int = 0
    total_steps_without_motion: int = 0
    last_motion_step: int = 0

    # Observation-based nav failure detection
    prev_obs_hash: int = 0
    same_observation_count: int = 0
    prev_obs_walls: set[tuple[int, int]] = field(default_factory=set)

    # Position history for loop detection
    position_history: list[Position] = field(default_factory=list)
    forced_exploration_direction: Optional[str] = None

    # Breadcrumb navigation - track path from base for return navigation
    breadcrumbs: list[Position] = field(default_factory=list)
    last_breadcrumb_step: int = 0

    # Smarter obstacle detection - track failed move attempts per cell
    failed_move_attempts: dict[Position, int] = field(default_factory=dict)
    temporarily_blocked_cells: dict[Position, int] = field(default_factory=dict)

    # Delivery and claim navigation failures
    delivery_path_failures: int = 0
    current_claim_nav_failures: int = 0
    last_claim_position: Optional[Position] = None
    assembler_path_failures: int = 0

    # Dead-end escape - junction-based backtracking
    dead_end_positions: set[Position] = field(default_factory=set)
    junction_positions: dict[Position, int] = field(default_factory=dict)
    tried_directions_from_junction: dict[Position, set[str]] = field(default_factory=dict)

    # Dead-end escape - backtracking support
    backtrack_target_junction: Optional[Position] = None
    backtrack_path: Optional[list[Position]] = None
    in_dead_end_corridor: bool = False

    # Systematic search pattern - expanding square spiral for finding assembler when lost
    # Used when belief_conf is low and we need to methodically search the area
    search_pattern_active: bool = False
    search_pattern_start_pos: Optional[Position] = None
    search_pattern_steps: int = 0  # Steps taken in current leg
    search_pattern_direction_idx: int = 0  # Current direction (0=N, 1=E, 2=S, 3=W)
    search_pattern_leg_length: int = 1  # Current leg length (1, 1, 2, 2, 3, 3, ...)
    search_pattern_legs_completed: int = 0  # Number of legs completed


def _make_belief_state() -> "BeliefState":
    """Factory function to create BeliefState, avoiding circular imports."""
    from .belief.belief_state import BeliefState

    return BeliefState()


@dataclass
class HarvestState:
    """State for a harvest agent."""

    agent_id: int

    # Current phase
    phase: HarvestPhase = HarvestPhase.GATHER
    step_count: int = 0

    # Navigation state (grouped in separate dataclass)
    nav: NavigationState = field(default_factory=NavigationState)

    # Discovery state (world knowledge - grouped in separate dataclass)
    discovery: DiscoveryState = field(default_factory=DiscoveryState)

    # Belief state (probabilistic world model)
    # The belief system tracks UNCERTAIN state (position, object locations)
    # - NOT facts like inventory or energy.
    belief: "BeliefState" = field(default_factory=_make_belief_state)

    # Position (relative to starting position)
    row: int = 0
    col: int = 0
    energy: int = 100

    # Inventory
    carbon: int = 0
    oxygen: int = 0
    germanium: int = 0
    silicon: int = 0
    hearts: int = 0
    decoder: int = 0
    modulator: int = 0
    resonator: int = 0
    scrambler: int = 0

    # Resource targets
    target_hearts: int = 1
    inventory: dict[str, int] = field(default_factory=dict)
    previous_heart_inventory: int = 0  # Track previous step's hearts for delivery detection

    # Map state
    map_height: int = 0
    map_width: int = 0
    occupancy: list[list[int]] = field(default_factory=list)
    agent_occupancy: set[tuple[int, int]] = field(default_factory=set)

    # Navigation
    last_action: "Action" = field(default_factory=lambda: Action(name="noop"))
    current_glyph: str = "default"
    using_object_this_step: bool = False
    intended_target: Optional[Position] = None  # For failed move detection

    # Exploration state
    exploration_direction: Optional[str] = None
    exploration_step: int = 0
    explored_cells: set[Position] = field(default_factory=set)
    exploration_resume_position: Optional[Position] = None

    # OSCILLATION PREVENTION: Track committed direction and target
    committed_exploration_direction: Optional[str] = None
    committed_direction_steps: int = 0
    committed_frontier_target: Optional[Position] = None
    frontier_target_commitment_steps: int = 0
    last_exploration_direction: Optional[str] = None  # For direction reversal penalty

    # OBSERVATION-BASED NAVIGATION PERSISTENCE: Prevent oscillation between visible targets
    committed_obs_target_resource: Optional[str] = None  # Resource type we're committed to (e.g., "oxygen")
    committed_obs_target_steps: int = 0  # Steps pursuing current target
    committed_obs_target_last_seen_step: int = 0  # Last step target was visible
    obs_target_commitment_duration: int = 30  # Commit for 30 steps before reconsidering

    # Current observation
    current_obs: Optional["AgentObservation"] = None
    parsed_tokens: Optional["ParsedTokens"] = None

    # Pathfinding cache (initialized after map_size is known)
    path_cache: Optional[PathCache] = None

    # Move verification - store multiple landmarks for robust verification
    prev_landmarks: list[LandmarkObservation] = field(default_factory=list)
    prev_energy: Optional[int] = None

    # Exploration progress tracking
    last_exploration_progress_step: int = 0
    last_explored_count: int = 0

    # Quadrant-based exploration - ensure we cover all areas
    exploration_quadrant: int = 0  # 0=NE, 1=SE, 2=SW, 3=NW
    quadrant_start_step: int = 0
    steps_per_quadrant: int = 50
    observed_map_extent: int = 0

    # MISSION-AWARE ARCHITECTURE: Adapt strategy based on mission characteristics
    mission_profile: Optional[MissionProfile] = None

    # Current recharge target (set during RECHARGE phase)
    current_recharge_target: Optional[Position] = None

    # RECHARGE PHASE TIMEOUT TRACKING
    recharge_phase_start_step: int = 0
    recharge_failed_attempts: int = 0

    # ASSEMBLE/GATHER PHASE TIMEOUT TRACKING
    assemble_phase_start_step: int = 0
    gather_phase_start_step: int = 0
    assembler_blocked_until_step: int = 0  # Temporarily blacklist assembler after timeout
    assemble_phase_entry_count: int = 0  # Total times entered ASSEMBLE (to detect infinite loops)
    partial_resources_since_step: int = 0  # Track when agent first reached 3/4 resources (for stuck detection)
    last_hearts_at_assemble_entry: int = 0  # Hearts when last entered ASSEMBLE (to detect if craft succeeded)

    # WAITING STATE: Track how long agent has been waiting for extractors
    waiting_for_extractors_since: Optional[int] = None  # Step when agent started waiting (None if not waiting)
    exploration_forced_until_step: int = 0  # Cooldown after forcing exploration (prevent immediate re-wait)

    # EXTREME STUCK RECOVERY: Track inventory for stuck detection
    _last_total_inventory: int = 0  # Total inventory at last check (for stuck detection)

    # TEAM COORDINATION: Multi-agent gameplay support
    team_state: TeamState = TeamState.SOLO
    teammates: dict[int, TeammateState] = field(default_factory=dict)
    my_role: Optional[TeamRole] = None
    resource_claims: dict[Position, ResourceClaim] = field(default_factory=dict)
    craft_queue: list[CraftQueueEntry] = field(default_factory=list)
    last_broadcast_vibe: Optional[str] = None

    # TRIANGULATION TRACKING: Count steps since last successful triangulation
    steps_since_last_triangulation: int = 0
    triangulation_failure_count: int = 0
    triangulation_success_count: int = 0  # Total successful triangulations (for early-game stability check)

    # RECHARGE PHASE TIMEOUT: Prevent infinite oscillation in recharge phase
    recharge_blocked_until_step: int = 0

    # TERMINATION LOGGING: Ensure we only log termination once
    termination_logged: bool = False

    # VIBE COORDINATION: Track how long we've been waiting for teammates with matching vibes
    vibe_coordination_wait_start: int = 0  # Step when we started waiting (0 = not waiting)

    # ASSEMBLER TETHERING: Track when assembler was last visible to prevent wandering too far
    # During GATHER, if we haven't seen the assembler in a while, return toward it
    last_assembler_seen_step: int = 0  # Step when assembler was last in observation
    assembler_area_position: Optional[Position] = None  # Position when assembler was last seen


# Needed to avoid circular import with Action
from mettagrid.simulator import Action  # noqa: E402
