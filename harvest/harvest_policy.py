"""
Harvest Policy - A focused scripted agent for the harvest mission.

This policy autonomously performs the harvest mission:
1. Gather resources from corner extractors
2. Craft hearts at the assembler
3. Deposit hearts in the chest
4. Recharge energy at the charger

Designed as a readable reference implementation for competing against neural network policies.

Architecture: This is a thin orchestration layer that delegates to specialized managers.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from mettagrid.policy.policy import MultiAgentPolicy, StatefulAgentPolicy, StatefulPolicyImpl
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action
from mettagrid.simulator.interface import AgentObservation

from .pathfinding_fast import PathCache
from .types import CellType, ParsedObservation

# Import all refactored managers
from .exploration import ExplorationManager
from .energy import EnergyManager
from .resources import ResourceManager
from .navigation import NavigationManager
from .state_tracker import StateTracker
from .map import MapManager
from .maze_navigation import MazeNavigator
from .team_coordinator import (
    TeamCoordinator,
    TeammateState,
    TeamRole,
    TeamState,
    ResourceClaim,
    CraftQueueEntry,
)

# Import newly refactored managers
from .position_tracker import PositionTracker
from .oscillation_detector import OscillationDetector
from .object_discovery import ObjectDiscovery
from .phase_manager import PhaseManager
from .station_finder import StationFinder
from .pathfinding_manager import PathfindingManager
from .phase_executor import PhaseExecutor

from .utils import (
    change_vibe_action,
    parse_observation,
    read_inventory_from_obs,
)


class HarvestPhase(Enum):
    """Phases for the harvest mission."""

    GATHER = "gather"  # Collect resources from extractors
    ASSEMBLE = "assemble"  # Craft hearts at the assembler
    DELIVER = "deliver"  # Deposit hearts in the chest
    RECHARGE = "recharge"  # Restore energy at the charger


@dataclass
class ChargerInfo:
    """Track quality/reliability of a charger."""
    position: tuple[int, int]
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
    """Detected mission characteristics for adaptive thresholds."""

    map_size: str  # "small", "medium", "large"
    has_caves: bool = False  # Caves detected (complex navigation)
    has_distant_resources: bool = False  # Resources far from spawn

    @property
    def recharge_critical(self) -> int:
        """Critical energy threshold - MUST recharge immediately."""
        return 10  # Always critical at very low energy

    @property
    def recharge_low(self) -> int:
        """Low energy threshold - enter RECHARGE phase."""
        # Large maps need higher threshold (more energy to reach charger)
        if self.map_size == "large":
            return 50
        elif self.map_size == "medium":
            return 40
        else:
            return 35

    @property
    def recharge_high(self) -> int:
        """High energy threshold - stay in RECHARGE until this level."""
        return 95  # Always charge to nearly full

    @property
    def stuck_threshold(self) -> int:
        """Steps stuck before triggering recovery."""
        # Larger maps tolerate longer stuck periods (pathfinding takes longer)
        if self.map_size == "large":
            return 50
        return 30


@dataclass
class HarvestState:
    """State for a harvest agent."""

    agent_id: int

    # Current phase
    phase: HarvestPhase = HarvestPhase.GATHER
    step_count: int = 0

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

    # Discovered objects
    extractors: dict[str, list] = field(
        default_factory=lambda: {"carbon": [], "oxygen": [], "germanium": [], "silicon": []}
    )
    stations: dict[str, tuple[int, int] | None] = field(
        default_factory=lambda: {"assembler": None, "chest": None, "charger": None}
    )

    # CRITICAL: Track ALL discovered chargers for intelligent energy management
    discovered_chargers: list[tuple[int, int]] = field(default_factory=list)
    found_initial_charger: bool = False

    # Heart crafting recipe (discovered from assembler)
    heart_recipe: Optional[dict[str, int]] = None

    # Map state
    map_height: int = 0
    map_width: int = 0
    occupancy: list[list[int]] = field(default_factory=list)
    agent_occupancy: set[tuple[int, int]] = field(default_factory=set)

    # Navigation
    last_action: Action = field(default_factory=lambda: Action(name="noop"))
    current_glyph: str = "default"
    using_object_this_step: bool = False

    # Path caching
    cached_path: Optional[list[tuple[int, int]]] = None
    cached_path_target: Optional[tuple[int, int]] = None
    cached_path_reach_adjacent: bool = False

    # Exploration state
    exploration_direction: Optional[str] = None
    exploration_step: int = 0
    explored_cells: set[tuple[int, int]] = field(default_factory=set)
    exploration_resume_position: Optional[tuple[int, int]] = None

    # OSCILLATION PREVENTION: Track committed direction and target
    committed_exploration_direction: Optional[str] = None
    committed_direction_steps: int = 0
    committed_frontier_target: Optional[tuple[int, int]] = None
    frontier_target_commitment_steps: int = 0

    # Current observation
    current_obs: Optional[AgentObservation] = None

    # Pathfinding cache (initialized after map_size is known)
    path_cache: Optional[PathCache] = None

    # Move verification - store multiple landmarks for robust verification
    prev_landmarks: list[tuple[tuple[int, int], int]] = field(default_factory=list)
    prev_energy: Optional[int] = None

    # Drift detection - track consecutive failed moves
    consecutive_failed_moves: int = 0
    last_successful_move_step: int = 0

    # Single-use tracking - remember which extractors we've exhausted
    used_extractors: set[tuple[int, int]] = field(default_factory=set)

    # Stuck recovery - cycle through directions when stuck
    stuck_direction_idx: int = 0
    stuck_recovery_active: bool = False
    total_steps_without_motion: int = 0
    last_motion_step: int = 0

    # Observation-based stuck detection
    prev_obs_hash: int = 0
    same_observation_count: int = 0

    # Exploration progress tracking
    last_exploration_progress_step: int = 0
    last_explored_count: int = 0

    # Quadrant-based exploration - ensure we cover all areas
    exploration_quadrant: int = 0  # 0=NE, 1=SE, 2=SW, 3=NW
    quadrant_start_step: int = 0
    steps_per_quadrant: int = 50
    observed_map_extent: int = 0

    # Track which resource types have been found
    found_resource_types: set[str] = field(default_factory=set)

    # MISSION-AWARE ARCHITECTURE: Adapt strategy based on mission characteristics
    mission_profile: Optional[MissionProfile] = None

    # CHARGER QUALITY TRACKING: Remember which chargers work
    charger_info: dict[tuple[int, int], ChargerInfo] = field(default_factory=dict)
    current_recharge_target: Optional[tuple[int, int]] = None

    # DEAD-END AVOIDANCE: Remember empty positions
    dead_end_positions: set[tuple[int, int]] = field(default_factory=set)

    # POSITION-BASED STUCK DETECTION: Track recent positions
    position_history: list[tuple[int, int]] = field(default_factory=list)
    forced_exploration_direction: Optional[str] = None

    # RECHARGE PHASE STUCK TRACKING
    recharge_phase_start_step: int = 0
    recharge_failed_attempts: int = 0

    # TEAM COORDINATION: Multi-agent gameplay support
    team_state: TeamState = TeamState.SOLO
    teammates: dict[int, TeammateState] = field(default_factory=dict)
    my_role: Optional[TeamRole] = None
    resource_claims: dict[tuple[int, int], ResourceClaim] = field(default_factory=dict)
    craft_queue: list[CraftQueueEntry] = field(default_factory=list)
    last_broadcast_vibe: Optional[str] = None


class HarvestAgentPolicy(StatefulPolicyImpl[HarvestState]):
    """Single-agent policy implementation for the harvest mission.

    This is a thin orchestration layer that delegates to specialized managers.
    """

    def __init__(self, policy_env_info: PolicyEnvInterface, agent_id: int):
        self._agent_id = agent_id
        self._policy_env_info = policy_env_info

        # Observation grid dimensions
        self._obs_hr = policy_env_info.obs_height // 2
        self._obs_wr = policy_env_info.obs_width // 2

        # Action lookup
        self._actions = policy_env_info.actions
        self._move_deltas = {
            "north": (-1, 0),
            "south": (1, 0),
            "east": (0, 1),
            "west": (0, -1),
        }

        # Feature parsing config
        self._spatial_feature_names = {"tag", "cooldown_remaining", "clipped", "remaining_uses"}
        self._agent_feature_key_by_name = {"agent:group": "agent_group", "agent:frozen": "agent_frozen"}
        self._protocol_input_prefix = "protocol_input:"
        self._protocol_output_prefix = "protocol_output:"

        # Logging control
        self._verbose = False
        self._log_every_n_steps = 500

        # Set up logging
        self._logger = logging.getLogger(f"HarvestPolicy.Agent{agent_id}")
        self._logger.setLevel(logging.WARNING if not self._verbose else logging.DEBUG)
        self._logger.handlers.clear()

        if self._verbose:
            fh = logging.FileHandler("harvest_detailed.log", mode='w')
            fh.setLevel(logging.DEBUG)
            formatter = logging.Formatter('%(asctime)s [%(levelname)s] %(message)s')
            fh.setFormatter(formatter)
            self._logger.addHandler(fh)

        self._logger.info(f"=== HarvestPolicy Agent {agent_id} initialized ===")

        # Initialize managers (existing architecture)
        self._tag_names = policy_env_info.tags
        self.exploration = ExplorationManager(self._obs_hr, self._obs_wr, self._tag_names)
        self.energy = EnergyManager()
        self.resources = ResourceManager(self._logger)
        self.navigation = NavigationManager(self._logger)
        self.state_tracker = StateTracker(self._obs_hr, self._obs_wr, self._tag_names, self._logger)
        self.map_manager: Optional[MapManager] = None  # Initialized on first step
        self.maze_navigator: Optional[MazeNavigator] = None  # Initialized in initial_agent_state
        self.team_coordinator = TeamCoordinator(agent_id, self._logger)

        # Initialize new refactored managers
        self.position_tracker: Optional[PositionTracker] = None  # Needs tag_names from initial_agent_state
        self.oscillation_detector: Optional[OscillationDetector] = None
        self.object_discovery: Optional[ObjectDiscovery] = None
        self.phase_manager: Optional[PhaseManager] = None
        self.station_finder: Optional[StationFinder] = None
        self.pathfinding_manager: Optional[PathfindingManager] = None
        self.phase_executor: Optional[PhaseExecutor] = None

    def initial_agent_state(self) -> HarvestState:
        """Initialize state for the agent."""
        self._tag_names = self._policy_env_info.tag_id_to_name

        # Initialize MazeNavigator now that we have the correct tag_id_to_name dict
        self.maze_navigator = MazeNavigator(self._logger, self._obs_hr, self._obs_wr, self._tag_names)

        # Initialize newly refactored managers now that tag_names is available
        self.position_tracker = PositionTracker(self._obs_hr, self._obs_wr, self._logger)
        self.oscillation_detector = OscillationDetector(self._logger)
        self.object_discovery = ObjectDiscovery(self._obs_hr, self._obs_wr, self._logger)
        self.phase_manager = PhaseManager(self._logger)
        self.station_finder = StationFinder(self._obs_hr, self._obs_wr, self._logger)

        # Convert ActionsConfig to dict for PathfindingManager
        action_dict = {}
        for direction in ["north", "south", "east", "west"]:
            action_dict[direction] = getattr(self._actions.move, direction.capitalize(), None)
        if not all(action_dict.values()):
            # Fallback: create action dict from move actions
            action_dict = {
                "north": self._actions.move.Move("north"),
                "south": self._actions.move.Move("south"),
                "east": self._actions.move.Move("east"),
                "west": self._actions.move.Move("west"),
            }

        self.pathfinding_manager = PathfindingManager(
            self._logger, action_dict, self._move_deltas
        )

        # Initialize heart recipe from assembler protocols
        heart_recipe = None
        if self._verbose:
            self._logger.debug(f"Found {len(self._policy_env_info.assembler_protocols)} assembler protocols")
        for protocol in self._policy_env_info.assembler_protocols:
            if protocol.output_resources.get("heart", 0) > 0:
                recipe = dict(protocol.input_resources)
                recipe.pop("energy", None)  # Energy is not a gatherable resource

                # Validate recipe: must require at least one extractable resource
                has_valid_resources = any(
                    recipe.get(resource, 0) > 0
                    for resource in ["carbon", "oxygen", "germanium", "silicon"]
                )

                if has_valid_resources:
                    heart_recipe = recipe
                    if self._verbose:
                        self._logger.info(f"Selected heart recipe: {heart_recipe}")
                    break

        # Use larger map size to handle big maps
        map_size = 500
        center = map_size // 2

        return HarvestState(
            agent_id=self._agent_id,
            map_height=map_size,
            map_width=map_size,
            occupancy=[[CellType.FREE.value] * map_size for _ in range(map_size)],
            row=center,
            col=center,
            heart_recipe=heart_recipe,
            path_cache=PathCache(map_size, map_size),
        )

    def _should_log_this_step(self, state: HarvestState) -> bool:
        """Rate limit logging - only log every N steps to reduce spam."""
        return self._verbose or (state.step_count % self._log_every_n_steps == 0)

    def step_with_state(self, obs: AgentObservation, state: HarvestState) -> tuple[Action, HarvestState]:
        """Main step function - delegates to specialized managers."""
        state.step_count += 1
        state.current_obs = obs
        state.agent_occupancy.clear()

        # Ensure managers are initialized (should be done in initial_agent_state)
        assert self.position_tracker is not None, "position_tracker not initialized"
        assert self.oscillation_detector is not None, "oscillation_detector not initialized"
        assert self.object_discovery is not None, "object_discovery not initialized"
        assert self.phase_manager is not None, "phase_manager not initialized"
        assert self.station_finder is not None, "station_finder not initialized"
        assert self.pathfinding_manager is not None, "pathfinding_manager not initialized"

        # Initialize MapManager on first step
        if self.map_manager is None:
            self.map_manager = MapManager(
                state.map_height,
                state.map_width,
                self._obs_hr,
                self._obs_wr,
                self._tag_names,
                self._logger
            )
            # Initialize phase_executor now that we have map_manager
            self.phase_executor = PhaseExecutor(
                self.station_finder,
                self.pathfinding_manager,
                self.team_coordinator,
                self._tag_names,
                self.map_manager,
                self.exploration,
            )
            self._logger.info(f"  MAP: Initialized {state.map_height}x{state.map_width} map")

        # Update inventory from observation
        read_inventory_from_obs(state, obs, obs_hr=self._obs_hr, obs_wr=self._obs_wr)

        # Update map from current observation
        self.map_manager.update_from_observation(state)

        # Detect mission profile early (step 3) for better initial thresholds
        if state.mission_profile is None and state.step_count >= 3:
            state.mission_profile = self.phase_manager.create_mission_profile(state)
            if state.mission_profile:
                self._logger.info(f"  ★ DETECTED MISSION: map_size={state.mission_profile.map_size}, "
                                f"extent={state.observed_map_extent}, "
                                f"recharge_thresholds=({state.mission_profile.recharge_low},"
                                f"{state.mission_profile.recharge_high})")

        # Log current state (rate limited)
        if self._should_log_this_step(state):
            self._logger.debug(f"Step {state.step_count}: pos=({state.row},{state.col}) energy={state.energy} "
                              f"phase={state.phase.value} inv=(C:{state.carbon} O:{state.oxygen} "
                              f"G:{state.germanium} Si:{state.silicon} H:{state.hearts})")

        # Update position from observation using position tracker
        self.position_tracker.update_position_from_observation(state, obs)

        # Track position history for stuck detection
        current_pos = (state.row, state.col)
        self.position_tracker.update_position_history(state)

        # Detect and handle stuck/oscillation using oscillation detector
        is_stuck = (
            self.oscillation_detector.detect_stuck_in_loop(state) or
            self.oscillation_detector.detect_stuck_in_small_area(state) or
            self.oscillation_detector.detect_stuck_at_position(state)
        )
        if is_stuck:
            self._logger.warning(f"  ⚠️ STUCK/OSCILLATION DETECTED at step {state.step_count}")
            state.stuck_recovery_active = True

        # Position-based stuck detection
        same_position_count = sum(1 for pos in state.position_history if pos == current_pos)
        if same_position_count >= 5:
            if state.using_object_this_step:
                # Intentionally stationary - reset counters
                state.consecutive_failed_moves = 0
                state.total_steps_without_motion = 0
            else:
                # Stuck - increment failure counter
                state.consecutive_failed_moves = max(state.consecutive_failed_moves, same_position_count)
                state.total_steps_without_motion += 1
                if self._should_log_this_step(state):
                    self._logger.debug(f"  STUCK: same position for {same_position_count} steps")
        else:
            # Moving successfully
            state.consecutive_failed_moves = 0
            state.total_steps_without_motion = 0
            state.last_motion_step = state.step_count

        # Early termination if stuck too long
        if state.total_steps_without_motion > 1000:
            self._logger.warning(f"  🛑 EARLY TERMINATION: Stuck for {state.total_steps_without_motion} steps")
            return self._actions.noop.Noop(), state

        # Aggressive stuck recovery after 100 steps
        if state.total_steps_without_motion > 100 and state.total_steps_without_motion % 50 == 0:
            self._logger.warning(f"  ⚠️ SEVERE STUCK: {state.total_steps_without_motion} steps")
            state.stuck_recovery_active = True
            state.cached_path = None
            state.cached_path_target = None

        # Parse observation and discover objects using object discovery manager
        parsed = self._parse_observation(state, obs)
        self.object_discovery.discover_objects(state, parsed)

        # Note: Station position verification is handled by object_discovery

        # Update phase using phase manager
        new_phase = self.phase_manager.determine_next_phase(state)
        if new_phase != state.phase:
            self._logger.info(f"  PHASE CHANGE: {state.phase.value} → {new_phase.value}")
            self.phase_manager.transition_phase(state, new_phase)

        # Handle vibe changes
        desired_vibe = self._get_vibe_for_phase(state)
        if state.current_glyph != desired_vibe:
            state.current_glyph = desired_vibe
            self._logger.info(f"  VIBE CHANGE: {state.current_glyph} → {desired_vibe}")
            action = change_vibe_action(desired_vibe, actions=self._actions)
            state.last_action = action
            return action, state

        # Execute current phase using phase executor
        action_name, reason = self.phase_executor.execute_phase(state, obs)

        # Convert action name to Action object
        action = self._convert_action_name_to_action(action_name)
        state.last_action = action

        if self._should_log_this_step(state):
            self._logger.debug(f"  ACTION: {action.name} ({reason})")

        return action, state

    def _parse_observation(self, state: HarvestState, obs: AgentObservation) -> ParsedObservation:
        """Parse observation into structured format."""
        return parse_observation(
            state,
            obs,
            obs_hr=self._obs_hr,
            obs_wr=self._obs_wr,
            spatial_feature_names=self._spatial_feature_names,
            agent_feature_key_by_name=self._agent_feature_key_by_name,
            protocol_input_prefix=self._protocol_input_prefix,
            protocol_output_prefix=self._protocol_output_prefix,
            tag_names=self._tag_names,
        )

    def _get_vibe_for_phase(self, state: HarvestState) -> str:
        """Get the vibe to broadcast for the current phase."""
        if state.phase == HarvestPhase.GATHER:
            # Broadcast which resource we're gathering
            if state.heart_recipe:
                for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                    needed = state.heart_recipe.get(resource, 0)
                    current = getattr(state, resource, 0)
                    if current < needed:
                        return f"{resource}_a"
            return "default"
        elif state.phase == HarvestPhase.ASSEMBLE:
            return "heart"
        elif state.phase == HarvestPhase.DELIVER:
            return "chest"
        elif state.phase == HarvestPhase.RECHARGE:
            return "charger"
        return "default"

    def _convert_action_name_to_action(self, action_name: str) -> Action:
        """Convert action name string to Action object."""
        if action_name == "noop":
            return self._actions.noop.Noop()
        elif action_name in ("north", "south", "east", "west") or action_name.startswith("move_"):
            # Handle both "north" and "move_north" formats
            direction = action_name.replace("move_", "")
            if direction in ("north", "south", "east", "west"):
                return self._actions.move.Move(direction)
            return self._actions.noop.Noop()
        elif action_name.startswith("vibe:"):
            vibe_name = action_name[5:]
            return change_vibe_action(vibe_name, actions=self._actions)
        else:
            self._logger.warning(f"Unknown action name: {action_name}")
            return self._actions.noop.Noop()


class HarvestPolicy(MultiAgentPolicy):
    """Multi-agent wrapper for harvest policy."""

    def __init__(self, policy_env_info: PolicyEnvInterface):
        self._policy_env_info = policy_env_info

    def agent_policy(self, agent_id: int) -> StatefulAgentPolicy[HarvestState]:
        """Create a stateful policy for a single agent."""
        return HarvestAgentPolicy(self._policy_env_info, agent_id)
