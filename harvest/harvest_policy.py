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
import random
from typing import Literal, Optional

from mettagrid.policy.policy import (
    MultiAgentPolicy,
    StatefulAgentPolicy,
    StatefulPolicyImpl,
)
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action
from mettagrid.simulator.interface import AgentObservation
from mettagrid.simulator.simulator import Simulation

from .adaptation import AdaptiveThresholds, MissionAdapter
from .belief import BeliefUpdater
from .constants import (
    DIRECTION_DELTAS,
    DeadEndThresholds,
    ParticleFilterParams,
    PhaseTimeouts,
    PositionTrackingThresholds,
    RecoveryThresholds,
)
from .coordination import VibeProtocol
from .deadend_escape import DeadEndEscapeManager
from .discovery_state_manager import DiscoveryStateManager
from .energy import EnergyManager

# Import all refactored managers
from .exploration import ExplorationManager
from .map import MapCellType, MapManager
from .maze_navigation import MazeNavigator
from .nav_state_manager import NavigationStateManager
from .navigation import NavigationManager
from .object_discovery import ObjectDiscovery
from .oscillation_detector import OscillationDetector
from .particle_filter import LandmarkObservation, ParticleFilterLocalizer, Position
from .pathfinding_fast import PathCache
from .pathfinding_manager import PathfindingManager
from .phase_executor import PhaseExecutor
from .phase_manager import PhaseManager
from .planning import HTNPlanner

# Import newly refactored managers
from .position_tracker import PositionTracker
from .recovery_unified import RecoveryController
from .resources import ResourceManager

# Import state definitions (separate module to avoid circular imports)
from .state import HarvestPhase, HarvestState
from .state_tracker import StateTracker
from .station_finder import StationFinder
from .team_coordinator import (
    TeamCoordinator,
)
from .types import CellType, ParsedObservation, ParsedTokens, TokenInfo
from .utils import (
    change_vibe_action,
    parse_observation,
    read_inventory_from_obs,
)


class HarvestAgentPolicy(StatefulPolicyImpl[HarvestState]):
    """Single-agent policy implementation for the harvest mission.

    This is a thin orchestration layer that delegates to specialized managers.
    """

    def __init__(self, policy_env_info: PolicyEnvInterface, agent_id: int):
        self._agent_id = agent_id
        self._policy_env_info = policy_env_info

        # DETERMINISM: Create seeded random generator for this agent
        # Use agent_id as seed to ensure different agents have different but deterministic behavior
        self._rng = random.Random(agent_id)

        # Observation grid dimensions
        self._obs_hr = policy_env_info.obs_height // 2
        self._obs_wr = policy_env_info.obs_width // 2

        # Action configuration
        self._action_names = policy_env_info.action_names
        self._move_deltas = DIRECTION_DELTAS

        # Feature parsing config
        self._spatial_feature_names = {
            "tag",
            "cooldown_remaining",
            "clipped",
            "remaining_uses",
        }
        self._agent_feature_key_by_name = {
            "agent:group": "agent_group",
            "agent:frozen": "agent_frozen",
        }
        self._protocol_input_prefix = "protocol_input:"
        self._protocol_output_prefix = "protocol_output:"

        # Logging control
        # PERFORMANCE: Disable verbose logging during evaluation to avoid file I/O overhead
        # Enable it manually (set to True) when debugging specific issues
        self._verbose = True  # TEMP: Re-enable for debugging
        self._log_every_n_steps = 100  # Log every 100 steps

        # Set up logging
        self._logger = logging.getLogger(f"HarvestPolicy.Agent{agent_id}")
        self._logger.setLevel(logging.WARNING if not self._verbose else logging.DEBUG)
        self._logger.handlers.clear()

        if self._verbose:
            fh = logging.FileHandler("harvest_detailed.log", mode="w")
            fh.setLevel(logging.DEBUG)
            formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
            fh.setFormatter(formatter)
            self._logger.addHandler(fh)

        self._logger.info(f"=== HarvestPolicy Agent {agent_id} initialized ===")

        # Initialize managers (existing architecture)
        # Note: _tag_names will be properly initialized in initial_agent_state with tag_id_to_name
        self._tag_names: dict[int, str] = {}
        self.exploration = ExplorationManager(self._obs_hr, self._obs_wr, self._tag_names, self._rng)
        self.energy = EnergyManager()
        self.resources = ResourceManager(self._logger)
        self.navigation = NavigationManager(self._logger, self._rng)
        self.state_tracker = StateTracker(self._obs_hr, self._obs_wr, self._tag_names, self._logger)
        self.map_manager: MapManager  # Initialized in initial_agent_state
        self.maze_navigator: MazeNavigator  # Initialized in initial_agent_state
        self.team_coordinator = TeamCoordinator(agent_id, self._logger)

        # These are initialized in initial_agent_state() once tag_names is available
        self.position_tracker: PositionTracker
        self.oscillation_detector: OscillationDetector
        self.object_discovery: ObjectDiscovery
        self.phase_manager: PhaseManager
        self.station_finder: StationFinder
        self.pathfinding_manager: PathfindingManager
        self.phase_executor: PhaseExecutor

        # Belief system - probabilistic state for uncertain quantities
        # Tracks position and object locations with confidence levels
        self.belief_updater = BeliefUpdater(self._obs_hr, self._obs_wr, self._logger)

        # Unified recovery controller (Phase 2 refactoring)
        # Runs alongside existing recovery systems for gradual migration
        self.recovery_controller = RecoveryController(self._logger, self._rng)

        # Mission adapter (Phase 3 refactoring)
        # Extracts configuration from environment at initialization
        self.mission_adapter = MissionAdapter(policy_env_info, self._logger)
        self.adaptive_thresholds: AdaptiveThresholds | None = None  # Set when map size known

        # HTN Planner (Phase 4 refactoring)
        # Provides structured task decomposition alongside phase-based logic
        self.htn_planner = HTNPlanner(self._logger)
        self.use_htn_planning = False  # Disabled by default, enable for testing

        # Vibe Protocol (Phase 5 refactoring)
        # Structured vibe-based coordination for multi-agent missions
        self.vibe_protocol = VibeProtocol(agent_id, self._logger)

    def reset(self, simulation: Optional["Simulation"] = None) -> None:
        """Reset policy state for a new episode.

        Args:
            simulation: Optional simulation object containing episode seed
        """
        if simulation is not None:
            # DETERMINISM: Reseed RNG with episode seed + agent_id
            # This makes policy deterministic per episode while different agents vary
            episode_seed = simulation.seed + self._agent_id
            self._rng.seed(episode_seed)
            if self._verbose:
                self._logger.info(
                    f"  RESET: Reseeded RNG with episode_seed={simulation.seed} "
                    f"+ agent_id={self._agent_id} = {episode_seed}"
                )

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

        # Initialize particle filter for robust position tracking
        # Uses landmark observations from known stations/extractors to correct drift
        self.particle_filter = ParticleFilterLocalizer(
            num_particles=ParticleFilterParams.NUM_PARTICLES,
            motion_noise_std=ParticleFilterParams.MOTION_NOISE_STD,
            sensor_noise_std=ParticleFilterParams.SENSOR_NOISE_STD,
            logger=self._logger,
            rng=self._rng,
        )
        self.use_particle_filter = True  # Enable particle filter for position tracking

        # Initialize pathfinding manager
        self.pathfinding_manager = PathfindingManager(self._logger, self._move_deltas)

        # Initialize comprehensive dead-end escape manager
        self.deadend_manager = DeadEndEscapeManager(self._logger, self._move_deltas)

        # Get heart recipe from mission adapter (Phase 3: extracted at init time)
        heart_recipe = None
        if self.mission_adapter.recipe.requirements:
            heart_recipe = dict(self.mission_adapter.recipe.requirements)
            if self._verbose:
                self._logger.info(f"Selected heart recipe from adapter: {heart_recipe}")

        # Use larger map size to handle big maps
        map_size = 500
        center = map_size // 2

        state = HarvestState(
            agent_id=self._agent_id,
            map_height=map_size,
            map_width=map_size,
            occupancy=[[CellType.FREE.value] * map_size for _ in range(map_size)],
            row=center,
            col=center,
            path_cache=PathCache(map_size, map_size),
        )
        # Set heart_recipe on discovery state (moved from HarvestState to DiscoveryState)
        DiscoveryStateManager.set_heart_recipe(state.discovery, heart_recipe)

        # Initialize belief state position for probabilistic position tracking
        # The belief system tracks UNCERTAIN state (position, object locations)
        # It does NOT track facts like inventory or energy (those are directly observable)
        state.belief.position.reset(center, center, variance=25.0, confidence=0.3)

        # Initialize MapManager now that we have map dimensions
        self.map_manager = MapManager(
            map_size,
            map_size,
            self._obs_hr,
            self._obs_wr,
            self._tag_names,
            self._logger,
        )

        # Initialize PhaseExecutor now that we have map_manager
        self.phase_executor = PhaseExecutor(
            self.station_finder,
            self.pathfinding_manager,
            self.team_coordinator,
            self._tag_names,
            self.map_manager,
            self.exploration,
            self.deadend_manager,
            self._move_deltas,
            self._rng,  # Pass deterministic RNG
            self._logger,
        )

        self._logger.info(f"  MAP: Initialized {map_size}x{map_size} map")

        return state

    def _should_log_this_step(self, state: HarvestState) -> bool:
        """Rate limit logging - only log every N steps to reduce spam."""
        return self._verbose or (state.step_count % self._log_every_n_steps == 0)

    def _validate_position_against_observation(
        self, state: HarvestState, obs: "AgentObservation"
    ) -> None:
        """Validate believed position by comparing observation to expected map contents.

        The agent has a perfect 11x11 view of reality. If what it sees doesn't match
        what the map says should be at the believed position, we know position is wrong.

        This catches severe position drift where the agent thinks it's at (499, 0) on
        the map edge but is actually somewhere in the middle of the map.

        Args:
            state: Current harvest state with believed position
            obs: Current observation (ground truth of what's actually around the agent)
        """
        if not state.belief or not obs or not obs.tokens:
            return

        # Only validate after we have some map knowledge (step 50+)
        # Early game has mostly UNKNOWN cells, making validation unreliable
        if state.step_count < 50:
            return

        # Compare observation cells to map cells
        believed_r = state.row
        believed_c = state.col

        # Count matches and mismatches for walls (most reliable indicator)
        matches = 0
        mismatches = 0
        total_walls_checked = 0

        # Check walls in observation against map at believed position
        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = self._tag_names.get(tok.value, "").lower()
            if "wall" not in tag_name:
                continue

            # This is a wall in observation
            obs_r, obs_c = tok.location
            world_r = believed_r + (obs_r - self._obs_hr)
            world_c = believed_c + (obs_c - self._obs_wr)

            # Check if this world position is valid
            if not (0 <= world_r < state.map_height and 0 <= world_c < state.map_width):
                # Believed position would place observation outside map bounds!
                # This is STRONG evidence of wrong position
                mismatches += 10  # Heavy penalty for out-of-bounds
                total_walls_checked += 1
                continue

            # Check what the map says should be at this position
            map_cell = self.map_manager.grid[world_r][world_c]
            total_walls_checked += 1

            if map_cell == MapCellType.WALL:
                matches += 1
            elif map_cell == MapCellType.UNKNOWN:
                # Unknown cells don't count as mismatch (we haven't explored there yet)
                pass
            else:
                # Map says FREE/STATION but observation shows WALL - mismatch!
                mismatches += 1

        # If we checked at least 3 walls and have significant mismatches, position is wrong
        if total_walls_checked >= 3:
            mismatch_ratio = mismatches / total_walls_checked if total_walls_checked > 0 else 0.0

            if mismatch_ratio > 0.5:
                # More than 50% of walls don't match - position is definitely wrong!
                old_conf = state.belief.position.confidence
                state.belief.position.confidence = max(0.0, state.belief.position.confidence * 0.1)
                self._logger.warning(
                    f"  🚨 POSITION VALIDATION FAILED: {mismatches}/{total_walls_checked} walls mismatch "
                    f"at believed pos ({believed_r}, {believed_c}). "
                    f"Confidence {old_conf:.2f} -> {state.belief.position.confidence:.2f}"
                )
            elif mismatch_ratio > 0.25:
                # 25-50% mismatch - position may be slightly off
                old_conf = state.belief.position.confidence
                state.belief.position.confidence = max(0.0, state.belief.position.confidence * 0.5)
                self._logger.debug(
                    f"  ⚠️  Position validation uncertain: {mismatches}/{total_walls_checked} walls mismatch. "
                    f"Confidence {old_conf:.2f} -> {state.belief.position.confidence:.2f}"
                )
            else:
                # Good match - position seems correct, maintain or slightly boost confidence
                if matches >= 3:
                    state.belief.position.confidence = min(1.0, state.belief.position.confidence * 1.05)
                    self._logger.debug(
                        f"  ✅ Position validated: {matches}/{total_walls_checked} walls match, "
                        f"conf={state.belief.position.confidence:.2f}"
                    )

    def _extract_triangulation_landmarks(self, state: HarvestState) -> list[LandmarkObservation]:
        """Extract landmark observations for particle filter update.

        Uses known landmark world positions from state.discovery.stations and state.discovery.extractors,
        combined with current dead-reckoning position to estimate distances.
        """
        observations: list[LandmarkObservation] = []
        current_pos = (state.row, state.col)

        # Add station landmarks (assembler, chest, charger)
        for _station_type, station_pos in state.discovery.stations.items():
            if station_pos:
                distance = abs(current_pos[0] - station_pos[0]) + abs(current_pos[1] - station_pos[1])
                observations.append(
                    LandmarkObservation(
                        landmark_pos=Position(station_pos[0], station_pos[1]),
                        observed_distance=distance,
                    )
                )

        # Add extractor landmarks (top 5 closest by current estimate)
        extractor_positions = []
        for _resource_type, extractor_list in state.discovery.extractors.items():
            for extractor_info in extractor_list:
                pos = extractor_info.position
                dist = abs(current_pos[0] - pos[0]) + abs(current_pos[1] - pos[1])
                extractor_positions.append((pos, dist))

        # Use closest 5 extractors to avoid overwhelming the filter
        extractor_positions.sort(key=lambda x: x[1])
        for pos, dist in extractor_positions[:5]:
            observations.append(LandmarkObservation(landmark_pos=Position(pos[0], pos[1]), observed_distance=dist))

        return observations

    def _parse_tokens(self, state: HarvestState, obs: AgentObservation) -> ParsedTokens:
        """Parse observation tokens ONCE per step for performance.

        PERFORMANCE OPTIMIZATION: Previously tokens were scanned 25+ times per step
        with redundant string operations. This parses once into a structured format
        with O(1) position lookup and pre-categorized tokens.

        Args:
            state: Agent state (for position to compute world coords)
            obs: Raw observation

        Returns:
            ParsedTokens with categorized and indexed token information
        """
        parsed = ParsedTokens()

        if not obs or not obs.tokens:
            return parsed

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            # Get tag name (lowercase once, store for reuse)
            tag_name = self._tag_names.get(tok.value, "").lower()
            obs_r, obs_c = tok.location
            world_r = obs_r - self._obs_hr + state.row
            world_c = obs_c - self._obs_wr + state.col

            # Create token info with all pre-computed values
            token_info = TokenInfo(
                obs_row=obs_r,
                obs_col=obs_c,
                world_row=world_r,
                world_col=world_c,
                tag_name=tag_name,
                raw_value=tok.value,
            )

            # Add to position index for O(1) lookup
            pos_key = (obs_r, obs_c)
            if pos_key not in parsed.position_index:
                parsed.position_index[pos_key] = []
            parsed.position_index[pos_key].append(token_info)

            # Categorize by type
            if "wall" in tag_name:
                parsed.walls.append(token_info)
            elif "agent" in tag_name:
                parsed.agents.append(token_info)
            elif "charger" in tag_name:
                parsed.chargers.append(token_info)
                parsed.has_charger = True
            elif "assembler" in tag_name:
                parsed.assemblers.append(token_info)
                parsed.has_assembler = True
            elif "chest" in tag_name:
                parsed.chests.append(token_info)
                parsed.has_chest = True
            elif "carbon_extractor" in tag_name:
                parsed.carbon_extractors.append(token_info)
            elif "oxygen_extractor" in tag_name:
                parsed.oxygen_extractors.append(token_info)
            elif "germanium_extractor" in tag_name:
                parsed.germanium_extractors.append(token_info)
            elif "silicon_extractor" in tag_name:
                parsed.silicon_extractors.append(token_info)

            # Add to all_tags list
            parsed.all_tags.append(token_info)

        return parsed

    def step_with_state(self, obs: AgentObservation, state: HarvestState) -> tuple[Action, HarvestState]:
        """Main step function - delegates to specialized managers."""
        state.step_count += 1
        state.current_obs = obs
        state.parsed_tokens = self._parse_tokens_fast(state, obs)
        state.agent_occupancy.clear()

        # PERFORMANCE: Parse tokens ONCE per step and share across all systems
        # This eliminates 25+ redundant token iterations per step
        state.parsed_tokens = self._parse_tokens(state, obs)

        # Update position from last move action (triangulation + particle filter + dead reckoning)
        triangulated = self._update_position_from_last_move(state, obs)

        # Update belief state from position tracking results
        # The belief system provides confidence-based gating for map updates
        if state.belief is not None:
            # Sync triangulation results to belief
            if triangulated:
                state.belief.position.update_from_triangulation(
                    state.row, state.col, observation_variance=1.0, step_count=state.step_count
                )
            else:
                # No triangulation - confidence decays
                state.belief.position.confidence *= 0.98
            state.belief.update_step(state.step_count)

        # Manage breadcrumb trail for navigation fallback
        self._manage_breadcrumbs(state, triangulated)

        # Clear using_object_this_step flag for next step
        state.using_object_this_step = False

        # Update inventory from observation
        read_inventory_from_obs(state, obs, obs_hr=self._obs_hr, obs_wr=self._obs_wr)

        # CRITICAL: ALWAYS update map from observation!
        # The 11x11 observation window is GROUND TRUTH - the agent can see exactly what's around it.
        # Even if global position is wrong, we can still mark visible cells as FREE/WALL.
        # This prevents pathfinding from routing through obstacles that are clearly visible.
        # Previous conditional check caused stale map data when position confidence was low,
        # leading to 40%+ move failure rates.
        self.map_manager.update_from_observation(state)

        # PERFORMANCE OPTIMIZATION: Incremental sync - only update cells that changed
        # Instead of syncing all 250,000 cells (500x500), only sync the ~100-200 cells
        # that were updated in the current observation. This reduces sync from O(N²) to O(k)
        # where k is the observation window size (~121 cells for 11x11 observation).
        for r, c in self.map_manager.updated_cells:
            map_cell = self.map_manager.grid[r][c]
            if map_cell == MapCellType.FREE:
                state.occupancy[r][c] = CellType.FREE.value
            elif map_cell in (MapCellType.WALL,):
                state.occupancy[r][c] = CellType.OBSTACLE.value
            elif map_cell == MapCellType.UNKNOWN:
                state.occupancy[r][c] = CellType.FREE.value  # Treat unknown as free for pathfinding
            else:
                # Stations and extractors get special STATION designation
                # Pathfinding can route TO them but not THROUGH them
                # Agents move into station cells to use them
                state.occupancy[r][c] = CellType.STATION.value

        # Clear updated cells set after syncing (ready for next step)
        self.map_manager.updated_cells.clear()

        # CRITICAL: Validate believed position against observation reality
        # If what we see doesn't match what the map says should be here, position is wrong!
        # This catches severe position drift where agent thinks it's at map edge but isn't.
        self._validate_position_against_observation(state, obs)

        # Detect mission profile early (step 3) for better initial thresholds
        if state.mission_profile is None and state.step_count >= 3:
            state.mission_profile = self.phase_manager.create_mission_profile(state, self.map_manager)
            if state.mission_profile:
                # Create adaptive thresholds based on detected map size (Phase 3)
                self.adaptive_thresholds = AdaptiveThresholds(
                    adapter=self.mission_adapter,
                    map_size=state.mission_profile.map_size,
                )
                self._logger.info(
                    f"  ★ DETECTED MISSION: map_size={state.mission_profile.map_size}, "
                    f"extent={state.observed_map_extent}, "
                    f"recharge_thresholds=({state.mission_profile.recharge_low},"
                    f"{state.mission_profile.recharge_high}), "
                    f"team={self.mission_adapter.team.num_agents} agents"
                )

        # Log current state (rate limited)
        if self._should_log_this_step(state):
            belief_info = ""
            if state.belief is not None:
                belief_info = f" belief_conf={state.belief.position.confidence:.2f}"
            recovery_info = f" recovery={self.recovery_controller.state.name}"
            if self.recovery_controller.evidence.confidence > 0.2:
                recovery_info += f"({self.recovery_controller.evidence.confidence:.2f})"
            self._logger.debug(
                f"Step {state.step_count}: pos=({state.row},{state.col}) energy={state.energy} "
                f"phase={state.phase.value} inv=(C:{state.carbon} O:{state.oxygen} "
                f"G:{state.germanium} Si:{state.silicon} H:{state.hearts}){belief_info}{recovery_info}"
            )

        # DISABLED: Triangulation causes catastrophic drift
        # self.position_tracker.update_position_from_observation(state, obs, self._tag_names)

        # Track position history for navigation failure detection
        current_pos = (state.row, state.col)

        # Track failed/successful moves for obstacle detection
        self._process_move_result(state, current_pos)

        assert self.position_tracker is not None
        self.position_tracker.update_position_history(state)

        # Update unified recovery controller (runs alongside existing systems)
        # This accumulates evidence and maintains recovery state machine
        moved = self.position_tracker.check_if_moved(state)
        obs_hash = hash(tuple(tok.value for tok in obs.tokens[:10])) if obs.tokens else 0
        in_dead_end = self.deadend_manager.is_in_dead_end_corridor(state, self.map_manager)
        self.recovery_controller.update(state, state.belief, moved, obs_hash, in_dead_end)

        # Detect and handle navigation failures - may return early with desperate recovery action
        desperate_action = self._detect_and_handle_nav_failures(state, current_pos)
        if desperate_action:
            return desperate_action

        # MAP HEALING: Detect and fix false wall traps
        # If agent is stuck for a long time with energy and hasn't found all resources,
        # clear the local map to allow fresh observations to rebuild accurate map
        self._detect_and_heal_false_wall_traps(state)

        # Only discover when triangulation succeeded to prevent pollution with drifted positions
        # EXCEPTION: If stuck badly (severe failed moves), FORCE discovery to break deadlock
        # Even with uncertain position, fresh landmarks are better than none
        stuck_badly = state.nav.consecutive_failed_moves >= RecoveryThresholds.FAILED_MOVES_SEVERE
        if triangulated or state.nav.consecutive_failed_moves < RecoveryThresholds.FAILED_MOVES_CONCERN or stuck_badly:
            self.object_discovery.discover_objects_from_observation(state, obs, self._tag_names)
            # Also try to learn heart recipe from assembler if we haven't yet
            self.object_discovery.discover_heart_recipe(state, obs, self._tag_names)
            if stuck_badly and not triangulated:
                self._logger.warning(
                    f"  DISCOVERY: Forced discovery despite position uncertainty "
                    f"({state.nav.consecutive_failed_moves} consecutive failed moves) - attempting deadlock recovery"
                )
        else:
            self._logger.debug("  DISCOVERY: Skipped (position uncertain, triangulation failed)")

        # Verify and correct station positions to prevent drift
        self._verify_and_correct_station_positions(state, obs)

        # Check for phase timeouts (stuck in ASSEMBLE or RECHARGE)
        self._check_phase_timeouts(state)

        # DELIVERY DETECTION: Check if hearts were delivered (decreased in inventory)
        # This must happen BEFORE determine_next_phase so the agent knows to stop gathering
        current_hearts = state.inventory.get("heart", 0)
        if current_hearts < state.previous_heart_inventory:
            # Hearts decreased - delivery happened!
            hearts_delivered = state.previous_heart_inventory - current_hearts
            state.hearts += hearts_delivered
            self._logger.info(
                f"  ✅ DELIVERED: {hearts_delivered} heart(s)! Total: {state.hearts}/{state.target_hearts}"
            )
        state.previous_heart_inventory = current_hearts

        # Update phase using phase manager
        new_phase = self.phase_manager.determine_next_phase(state, state.mission_profile)
        if new_phase != state.phase:
            self._logger.info(f"  PHASE CHANGE: {state.phase.value} → {new_phase.value}")
            self.phase_manager.transition_phase(state, new_phase)

        # Handle vibe changes
        desired_vibe = self._get_vibe_for_phase(state)
        if state.current_glyph != desired_vibe:
            state.current_glyph = desired_vibe
            self._logger.info(f"  VIBE CHANGE: {state.current_glyph} → {desired_vibe}")
            action = change_vibe_action(desired_vibe)
            state.last_action = action
            return action, state

        # Execute current phase using phase executor
        action_name, reason = self.phase_executor.execute_phase(state, obs)

        # Convert action name to Action object
        action = self._convert_action_name_to_action(action_name)
        state.last_action = action

        # Store intended target position for failed move detection
        if action_name in ("north", "south", "east", "west") or action_name.startswith("move_"):
            direction = action_name.replace("move_", "")
            if direction in self._move_deltas:
                dr, dc = self._move_deltas[direction]
                state.intended_target = (state.row + dr, state.col + dc)
        else:
            state.intended_target = None

        if self._should_log_this_step(state):
            self._logger.debug(f"  ACTION: {action.name} ({reason})")

        return action, state

    def _check_phase_timeouts(self, state: HarvestState) -> None:
        """Check for phase timeouts and force transitions when stuck.

        Handles:
        - ASSEMBLE timeout: Force transition to GATHER and blacklist assembler
        - RECHARGE timeout: Force transition to GATHER and blacklist recharge

        Args:
            state: Agent state
        """
        # Check ASSEMBLE timeout
        if state.phase == HarvestPhase.ASSEMBLE:
            steps_in_assemble = state.step_count - state.assemble_phase_start_step
            if steps_in_assemble > PhaseTimeouts.ASSEMBLE_TIMEOUT:
                state.assembler_blocked_until_step = state.step_count + PhaseTimeouts.ASSEMBLER_BLACKLIST_DURATION
                self._logger.warning(
                    f"  PHASE TIMEOUT: Navigation failing in ASSEMBLE for {steps_in_assemble} steps! "
                    f"Forcing transition to GATHER. Assembler blacklisted until step "
                    f"{state.assembler_blocked_until_step}."
                )
                NavigationStateManager.clear_cached_path(state.nav)
                self.phase_manager.transition_phase(state, HarvestPhase.GATHER, "assemble_timeout")

        # Check RECHARGE timeout
        if state.phase == HarvestPhase.RECHARGE:
            steps_in_recharge = state.step_count - state.recharge_phase_start_step
            if steps_in_recharge > PhaseTimeouts.RECHARGE_TIMEOUT:
                state.recharge_blocked_until_step = state.step_count + PhaseTimeouts.BLACKLIST_DURATION
                self._logger.warning(
                    f"  PHASE TIMEOUT: Navigation failing in RECHARGE for {steps_in_recharge} steps! "
                    f"Blacklisting RECHARGE until step {state.recharge_blocked_until_step}."
                )
                state.current_recharge_target = None
                NavigationStateManager.clear_cached_path(state.nav)
                state.recharge_phase_start_step = state.step_count

                # Check what phase we should actually go to (might have all resources for ASSEMBLE!)
                next_phase = self.phase_manager.determine_next_phase(state, state.mission_profile)
                if next_phase != HarvestPhase.RECHARGE:  # Don't stay in recharge since we just timed out
                    self.phase_manager.transition_phase(state, next_phase, "recharge_timeout")
                else:
                    # If determine_next_phase wants to stay in recharge, override to GATHER since we timed out
                    self.phase_manager.transition_phase(state, HarvestPhase.GATHER, "recharge_timeout")
        else:
            # Not in RECHARGE - reset the tracking
            state.recharge_phase_start_step = state.step_count

    def _process_move_result(self, state: HarvestState, current_pos: tuple[int, int]) -> None:
        """Track failed/successful moves for obstacle detection.

        SMARTER OBSTACLE DETECTION: Track failed moves but don't mark as permanent walls.
        This prevents temporary blockages (other agents, lag) from permanently blocking
        extractor access.

        Args:
            state: Agent state
            current_pos: Current agent position
        """
        if state.intended_target is None:
            return

        if current_pos != state.intended_target:
            tr, tc = state.intended_target

            # Don't mark stations/extractors as walls - they're navigable objects
            is_station = (
                (tr, tc) in self.map_manager.assemblers
                or (tr, tc) in self.map_manager.chests
                or (tr, tc) in self.map_manager.chargers
            )
            is_extractor = (
                (tr, tc) in self.map_manager.carbon_extractors
                or (tr, tc) in self.map_manager.oxygen_extractors
                or (tr, tc) in self.map_manager.germanium_extractors
                or (tr, tc) in self.map_manager.silicon_extractors
            )

            if not is_station and not is_extractor and 0 <= tr < state.map_width and 0 <= tc < state.map_height:
                # Track failed attempts
                if (tr, tc) not in state.nav.failed_move_attempts:
                    state.nav.failed_move_attempts[(tr, tc)] = 0
                state.nav.failed_move_attempts[(tr, tc)] += 1

                # Just log the failure, don't mark as wall
                # (Agent should trust observations, not failed move attempts)
                self._logger.debug(
                    f"  ⏸️  Failed to reach {state.intended_target} (attempt {state.nav.failed_move_attempts[(tr, tc)]})"
                )

            # Clear cached path since we hit an obstacle (even if temporary)
            NavigationStateManager.clear_cached_path(state.nav)
        else:
            # Move succeeded! Clear failed attempt counter for this cell
            tr, tc = state.intended_target
            if (tr, tc) in state.nav.failed_move_attempts:
                del state.nav.failed_move_attempts[(tr, tc)]
            if (tr, tc) in state.nav.temporarily_blocked_cells:
                del state.nav.temporarily_blocked_cells[(tr, tc)]

        state.intended_target = None  # Clear for next step

    def _parse_tokens_fast(self, state: HarvestState, obs: AgentObservation) -> ParsedTokens:
        """Parse observation tokens once for O(1) lookups by all systems.

        This is the SINGLE-PASS optimization. Instead of 25+ separate iterations
        through obs.tokens (one per system), we parse once here and share the result.

        Args:
            state: Current agent state (for position context)
            obs: Current observation

        Returns:
            ParsedTokens with categorized tokens and position index
        """
        parsed = ParsedTokens()
        if not obs or not obs.tokens:
            return parsed

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = self._tag_names.get(tok.value, "").lower()
            obs_r, obs_c = tok.location
            world_r = obs_r - self._obs_hr + state.row
            world_c = obs_c - self._obs_wr + state.col

            token_info = TokenInfo(
                obs_row=obs_r,
                obs_col=obs_c,
                world_row=world_r,
                world_col=world_c,
                tag_name=tag_name,
                raw_value=tok.value,
            )

            # Build position index for O(1) lookups
            pos_key = (obs_r, obs_c)
            if pos_key not in parsed.position_index:
                parsed.position_index[pos_key] = []
            parsed.position_index[pos_key].append(token_info)

            # Categorize by type for quick access
            parsed.all_tags.append(token_info)

            if "wall" in tag_name:
                parsed.walls.append(token_info)
            elif "charger" in tag_name:
                parsed.chargers.append(token_info)
            elif "assembler" in tag_name:
                parsed.assemblers.append(token_info)
            elif "chest" in tag_name:
                parsed.chests.append(token_info)
            elif "agent" in tag_name:
                parsed.agents.append(token_info)
            elif "carbon_extractor" in tag_name:
                parsed.carbon_extractors.append(token_info)
            elif "oxygen_extractor" in tag_name:
                parsed.oxygen_extractors.append(token_info)
            elif "germanium_extractor" in tag_name:
                parsed.germanium_extractors.append(token_info)
            elif "silicon_extractor" in tag_name:
                parsed.silicon_extractors.append(token_info)

        return parsed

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

    def _verify_and_correct_station_positions(self, state: HarvestState, obs: AgentObservation) -> None:
        """Proactively verify all station positions match observation and correct any drift.

        This prevents position drift from corrupting the map by checking ALL visible stations
        every step and updating state.discovery.stations if they don't match reality.

        Args:
            state: Agent state
            obs: Current observation
        """
        if not obs or not obs.tokens:
            return

        # Check each known station type
        for station_type, known_pos in state.discovery.stations.items():
            if not known_pos:
                continue

            # Find this station in observation
            for tok in obs.tokens:
                if tok.feature.name == "tag":
                    tag_name = self._tag_names.get(tok.value, "").lower()
                    if station_type in tag_name:
                        # Calculate world position from observation
                        obs_r, obs_c = tok.location
                        observed_world_r = obs_r - self._obs_hr + state.row
                        observed_world_c = obs_c - self._obs_wr + state.col
                        _observed_pos = (observed_world_r, observed_world_c)

                        # DISABLED: This drift fix causes catastrophic position accumulation!
                        # It moves objects to match wrong agent position, creating a death spiral.
                        # The correct fix would be to adjust state.row/col, not move objects.
                        # For now, disable and rely on landmark verification.
                        break

    def _detect_and_heal_false_wall_traps(self, state: HarvestState):
        """Detect when agent is trapped by false walls and heal the map.

        Looks for situations where:
        - Agent has been stuck for a long time (50+ consecutive failed moves)
        - Agent still has energy (>10)
        - Position has stabilized (3+ triangulations)
        - Agent needs to collect more resources or craft hearts

        When trapped, clears a radius around the agent back to UNKNOWN,
        allowing fresh observations to rebuild an accurate local map.

        Args:
            state: Agent state
        """
        # Only heal if we've been stuck for a long time
        if state.nav.consecutive_failed_moves < RecoveryThresholds.LEVEL_1_STEPS:
            return

        # Only heal if position has stabilized (to avoid clearing during early game)
        if state.triangulation_success_count < PositionTrackingThresholds.TRIANGULATION_SUCCESS_REQUIRED:
            return

        # Only heal if we still have energy and work to do
        if state.energy <= 10:
            return

        # Check if we still need to gather resources or craft hearts
        needs_work = False
        if state.discovery.heart_recipe is not None:
            # Check if we have all required resources
            for resource, amount in state.discovery.heart_recipe.items():
                if resource == "energy":
                    continue
                current_amount = getattr(state, resource, 0)
                if current_amount < amount:
                    needs_work = True
                    break
            # Or if we have resources but no hearts yet
            if not needs_work and state.hearts == 0:
                needs_work = True
        else:
            # Don't know recipe yet, keep exploring
            needs_work = True

        if not needs_work:
            return

        # Check if agent is surrounded by walls (trapped)
        trapped = True
        current_pos = (state.row, state.col)
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            adj_r, adj_c = current_pos[0] + dr, current_pos[1] + dc
            if self.map_manager.is_reachable_adjacent(adj_r, adj_c):
                trapped = False
                break

        if not trapped:
            return

        # Agent is trapped! Heal the map
        self._logger.error(
            f"  🚨 FALSE WALL TRAP DETECTED at step {state.step_count}! "
            f"Stuck for {state.nav.consecutive_failed_moves} steps with energy={state.energy}. "
            f"Healing map in radius 5 around {current_pos}."
        )

        # Clear the local map
        self.map_manager.heal_map_around_position(state.row, state.col, radius=5)

        # CRITICAL: Mark station positions as UNCERTAIN instead of clearing
        # This allows the agent to navigate toward approximate positions and
        # re-discover them visually, which is essential for large maps.
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf >= 0.5:
            # High confidence - positions might be wrong, mark as uncertain for re-verification
            old_assembler = state.discovery.stations.assembler
            old_chest = state.discovery.stations.chest
            DiscoveryStateManager.mark_all_stations_uncertain(state.discovery)
            DiscoveryStateManager.clear_alternate_observations(state.discovery, "assembler")
            DiscoveryStateManager.clear_alternate_observations(state.discovery, "chest")
            self._logger.warning(
                f"  MAP HEAL: Marked station positions as UNCERTAIN (assembler: {old_assembler}, chest: {old_chest}) "
                f"for re-verification (belief_conf={belief_conf:.2f})"
            )
        else:
            # Low confidence - keep station positions, they're probably correct
            self._logger.info(
                f"  MAP HEAL: Kept station positions (assembler: {state.discovery.stations.assembler}, "
                f"chest: {state.discovery.stations.chest}) - belief_conf={belief_conf:.2f} "
                f"too low to trust trap detection"
            )

        # Reset navigation failure counters to give fresh observations a chance
        NavigationStateManager.reset_failure_counters(state.nav)
        NavigationStateManager.end_recovery(state.nav)
        NavigationStateManager.clear_cached_path(state.nav)

    def _detect_and_handle_nav_failures(
        self, state: HarvestState, current_pos: tuple[int, int]
    ) -> Optional[tuple[Action, HarvestState]]:
        """Detect navigation failures and handle recovery.

        Detects:
        - Oscillation loops
        - Stuck in small area
        - Stationary for too long

        If desperate recovery (random walk) is needed, returns an action.
        Otherwise returns None and the caller continues normal processing.

        Args:
            state: Agent state
            current_pos: Current agent position

        Returns:
            Optional action/state tuple if desperate recovery triggered, else None
        """
        # Periodically clear dead-end positions (they can become valid when new areas explored)
        if state.step_count % DeadEndThresholds.CLEAR_INTERVAL == 0 and len(state.nav.dead_end_positions) > 0:
            cleared_count = len(state.nav.dead_end_positions)
            state.nav.dead_end_positions.clear()
            self._logger.info(f"  ♻️  CLEARED {cleared_count} dead-end positions at step {state.step_count}")

        # Detect and handle navigation failures (oscillation, small area, stationary)
        # Skip detection if already in recovery mode OR if intentionally stationary
        if not state.nav.nav_failure_recovery_active and not state.using_object_this_step:
            nav_failing = (
                self.oscillation_detector.detect_nav_failure_loop(state)
                or self.oscillation_detector.detect_nav_failure_small_area(state)
                or self.oscillation_detector.detect_nav_failure_stationary(state)
            )
            if nav_failing:
                if not state.nav.nav_failure_recovery_active:
                    # First time detecting navigation failure - start the recovery timer
                    self._logger.warning(f"  ⚠️ NAV FAILURE/OSCILLATION DETECTED at step {state.step_count}")
                    NavigationStateManager.start_recovery(state.nav, state.step_count)
                # Clear cached paths and resource claims to force fresh navigation
                NavigationStateManager.clear_cached_path(state.nav)
                # Blacklist claimed extractors before clearing to avoid reclaiming unreachable ones
                all_known_extractors = (
                    len(self.map_manager.carbon_extractors)
                    + len(self.map_manager.oxygen_extractors)
                    + len(self.map_manager.germanium_extractors)
                    + len(self.map_manager.silicon_extractors)
                )
                # Only blacklist if we have at least 2 extractors
                if all_known_extractors >= 2:
                    for pos in list(state.resource_claims.keys()):
                        # SHORT BLACKLIST: 20 steps to try alternatives before retrying
                        DiscoveryStateManager.blacklist_extractor(state.discovery, pos, state.step_count)
                        self._logger.warning(f"  🚫 BLACKLISTED: Extractor at {pos} (blacklisted for 20 steps)")
                else:
                    self._logger.warning(
                        f"  ⚠️ NOT BLACKLISTING: Only {all_known_extractors} extractor(s) known, need to explore more"
                    )
                # Release all resource claims to allow trying different extractors
                state.resource_claims.clear()
                if self._should_log_this_step(state):
                    self._logger.debug("  NAV FAILURE: Cleared cached paths and resource claims")

        # Position-based navigation failure detection - be less aggressive
        same_position_count = sum(1 for pos in state.nav.position_history if pos == current_pos)
        if same_position_count >= RecoveryThresholds.SAME_POSITION_THRESHOLD:
            # CRITICAL: Don't count recharging as navigation failure
            # Agent intentionally stays at charger until energy is full
            is_recharging = state.phase == HarvestPhase.RECHARGE

            if state.using_object_this_step or is_recharging:
                # Intentionally stationary - reset counters
                NavigationStateManager.reset_failure_counters(state.nav)
                if is_recharging and self._should_log_this_step(state):
                    self._logger.debug(f"  RECHARGE: Staying at charger (energy={state.energy})")
            else:
                # Navigation failing - increment failure counter
                NavigationStateManager.record_same_position(state.nav, same_position_count)
                if self._should_log_this_step(state):
                    self._logger.debug(f"  NAV FAILURE: same position for {same_position_count} steps")
        else:
            # Moving or oscillating - only fully reset if making good progress
            # DON'T reset if agent is actually stuck (high total_steps_without_motion)
            if (same_position_count <= RecoveryThresholds.GOOD_MOVEMENT_THRESHOLD
                    and state.nav.total_steps_without_motion < 10):
                NavigationStateManager.record_successful_move(state.nav, state.step_count)

                # Only exit navigation failure recovery if we've been in recovery for a while AND making progress
                # Don't exit immediately after 1-2 moves - ensure navigation has actually recovered
                if state.nav.nav_failure_recovery_active:
                    recovery_duration = state.step_count - state.nav.nav_failure_recovery_start_step
                    if recovery_duration > RecoveryThresholds.RECOVERY_EXIT_DURATION:
                        NavigationStateManager.end_recovery(state.nav)
                    # Otherwise stay in recovery mode to continue recovering
                else:
                    state.nav.forced_exploration_direction = None

        # EXTREME STUCK RECOVERY: If stuck for 100+ steps WITHOUT making inventory progress
        # Don't trigger if agent is waiting at extractor during cooldown (inventory will change soon)
        if state.nav.total_steps_without_motion > 100 and state.phase == HarvestPhase.GATHER:
            # Check if inventory changed recently (successful extraction)
            total_inventory = state.carbon + state.oxygen + state.germanium + state.silicon
            inventory_changed = (total_inventory != state._last_total_inventory)
            state._last_total_inventory = total_inventory

            # CRITICAL: Check if agent is physically ON an extractor position
            # If so, agent is waiting for cooldown/multi-extraction - don't interrupt!
            agent_pos = (state.row, state.col)
            on_claimed_extractor = False
            for claim in state.resource_claims.values():
                if claim.agent_id == state.agent_id and claim.extractor_position == agent_pos:
                    on_claimed_extractor = True
                    break

            if not inventory_changed and not on_claimed_extractor:
                # Truly stuck - no progress for 100 steps AND not at an extractor
                if state.nav.total_steps_without_motion % 100 == 1:
                    self._logger.warning(
                        f"  🚨 STUCK: {state.nav.total_steps_without_motion} steps without progress! "
                        f"Releasing current claim"
                    )
                state.resource_claims.clear()
                NavigationStateManager.clear_cached_path(state.nav)
            elif on_claimed_extractor and state.nav.total_steps_without_motion % 50 == 1:
                # Agent is at extractor waiting for extraction - log but don't interrupt
                self._logger.debug(
                    f"  ⏳ WAITING: At extractor {agent_pos} for {state.nav.total_steps_without_motion} steps, "
                    f"inventory={total_inventory} (waiting for extraction)"
                )

        # Activate recovery after LEVEL_1 steps without motion, random walk after LEVEL_3
        elif state.nav.total_steps_without_motion > RecoveryThresholds.LEVEL_1_STEPS:
            if not state.nav.nav_failure_recovery_active:
                self._logger.warning(
                    f"  ⚠️ NAV FAILURE: {state.nav.total_steps_without_motion} steps without motion, activating recovery"
                )
                NavigationStateManager.start_recovery(state.nav, state.step_count)

            # NUCLEAR RECOVERY: If stuck for 50+ steps, force abandon current goal
            # Don't trigger if agent is at an extractor (legitimately waiting for extraction)
            if state.nav.total_steps_without_motion > 50:
                agent_pos = (state.row, state.col)
                on_claimed_extractor = False
                for claim in state.resource_claims.values():
                    if claim.agent_id == state.agent_id and claim.extractor_position == agent_pos:
                        on_claimed_extractor = True
                        break

                if not on_claimed_extractor:
                    # Agent is truly stuck (not legitimately waiting at extractor)
                    # Permanently block any claimed extractors - they're unreachable
                    for claim in list(state.resource_claims.values()):
                        if claim.agent_id == state.agent_id:
                            extractor_pos = claim.extractor_position
                            # Permanently mark as inaccessible
                            DiscoveryStateManager.mark_extractor_used(state.discovery, extractor_pos)
                            self._logger.warning(
                                f"  🚫 NUCLEAR: Stuck {state.nav.total_steps_without_motion} steps! "
                                f"Permanently blocking unreachable extractor at {extractor_pos}"
                            )

                    # CRITICAL: Clear local map around agent to force re-exploration
                    # Position drift can corrupt the map, making agent think it's surrounded by walls
                    agent_row, agent_col = state.row, state.col
                    clear_radius = 10
                    cleared_count = 0
                    for dr in range(-clear_radius, clear_radius + 1):
                        for dc in range(-clear_radius, clear_radius + 1):
                            check_r, check_c = agent_row + dr, agent_col + dc
                            if 0 <= check_r < state.map_height and 0 <= check_c < state.map_width:
                                # Reset cell to unknown (will be re-explored)
                                if self.map_manager.grid[check_r][check_c] == MapCellType.WALL:
                                    self.map_manager.grid[check_r][check_c] = MapCellType.UNKNOWN
                                    cleared_count += 1

                    self._logger.warning(
                        f"  🗺️  NUCLEAR: Cleared {cleared_count} cells in {clear_radius}-cell "
                        f"radius to force re-exploration"
                    )

                    # Clear all claims and paths
                    state.resource_claims.clear()
                    NavigationStateManager.clear_cached_path(state.nav)

                    # Clear dead-end markers
                    state.nav.dead_end_positions.clear()

                    # Force exploration for next 50 steps
                    state.exploration_forced_until_step = state.step_count + 50

                    # Reset stuck counter to avoid immediate re-trigger
                    state.nav.total_steps_without_motion = 0
                    NavigationStateManager.reset_failure_counters(state.nav)

                    # CRITICAL: Force immediate movement using OBSERVATION (ground truth)
                    # Don't wait for pathfinding - just move in any valid direction from observation
                    directions: list[Literal["north", "south", "east", "west"]] = [
                        "north",
                        "south",
                        "east",
                        "west",
                    ]
                    self._rng.shuffle(directions)
                    for direction in directions:
                        dr, dc = self._move_deltas.get(direction, (0, 0))
                        test_r, test_c = state.row + dr, state.col + dc
                        # Use OBSERVATION (state.occupancy), not corrupted map
                        if (
                            0 <= test_r < state.map_height
                            and 0 <= test_c < state.map_width
                            and state.occupancy[test_r][test_c] != CellType.OBSTACLE.value
                        ):
                            self._logger.warning(
                                f"  🚀 NUCLEAR MOVE: Moving {direction} using observation (map corrupted)"
                            )
                            action = Action(name=f"move_{direction}")
                            state.last_action = action
                            return action, state

            # After LEVEL_3 steps, try random walk as desperate recovery
            if state.nav.total_steps_without_motion > RecoveryThresholds.LEVEL_3_STEPS:
                directions: list[Literal["north", "south", "east", "west"]] = [
                    "north",
                    "south",
                    "east",
                    "west",
                ]
                random_dir = self._rng.choice(directions)
                dr, dc = self._move_deltas.get(random_dir, (0, 0))
                test_r, test_c = state.row + dr, state.col + dc

                # Check if random direction is valid (not into wall, in bounds)
                if (
                    0 <= test_r < state.map_height
                    and 0 <= test_c < state.map_width
                    and state.occupancy[test_r][test_c] != CellType.OBSTACLE.value
                ):
                    self._logger.warning(
                        f"  🎲 DESPERATE: Random walk {random_dir} after "
                        f"{state.nav.total_steps_without_motion} steps without motion"
                    )
                    action = Action(name=f"move_{random_dir}")
                    state.last_action = action
                    return action, state

        return None

    def _update_position_from_last_move(self, state: HarvestState, obs: AgentObservation) -> bool:
        """Update agent position based on last move action.

        Uses hybrid position tracking:
        1. Triangulation from landmarks (ground truth when available)
        2. Particle filter (probabilistic estimation)
        3. Dead reckoning (fallback when others unavailable)

        Args:
            state: Agent state to update
            obs: Current observation

        Returns:
            True if triangulation succeeded this step
        """
        assert self.position_tracker is not None

        # Clamp position to valid bounds to prevent drift corruption
        if state.row < 0 or state.row >= state.map_height:
            old_row = state.row
            state.row = max(0, min(state.map_height - 1, state.row))
            self._logger.warning(f"  DRIFT CORRECTION: Clamped row {old_row} → {state.row}")
        if state.col < 0 or state.col >= state.map_width:
            old_col = state.col
            state.col = max(0, min(state.map_width - 1, state.col))
            self._logger.warning(f"  DRIFT CORRECTION: Clamped col {old_col} → {state.col}")

        move_deltas = DIRECTION_DELTAS

        # PARTICLE FILTER: Initialize on first step
        if self.use_particle_filter and not self.particle_filter.initialized:
            self.particle_filter.initialize(
                initial_pos=Position(state.row, state.col),
                map_height=state.map_height,
                map_width=state.map_width,
                uncertainty_radius=5,
            )
            self._logger.info("  PARTICLE FILTER: Initialized for robust position tracking")

        # Try triangulation EVERY step to prevent position drift
        # The overhead is minimal compared to position drift issues
        should_triangulate = True

        triangulated = False
        if should_triangulate:
            old_pos = (state.row, state.col)
            triangulated = self.position_tracker.update_position_from_observation(
                state, obs, self._tag_names, map_manager=self.map_manager
            )
            if triangulated:
                state.steps_since_last_triangulation = 0

                # NOTE: Severe drift handling removed - now handled in position blending below
                # The particle filter acts as a gatekeeper against bad triangulation jumps
        else:
            state.steps_since_last_triangulation += 1

        # Update position based on last move
        if state.last_action and state.last_action.name.startswith("move_") and not state.using_object_this_step:
            direction = state.last_action.name[5:]  # Remove "move_" prefix
            dr, dc = move_deltas.get(direction, (0, 0))

            # ALWAYS run particle filter predict+update for every move attempt
            # This ensures the PF tracks position even when triangulation doesn't run
            if self.use_particle_filter and self.particle_filter.initialized:
                # PREDICT: Model the intended motion (all particles move by dr, dc + noise)
                self.particle_filter.predict(
                    action_delta=(dr, dc),
                    map_height=state.map_height,
                    map_width=state.map_width,
                    map_manager=self.map_manager,
                )

                # UPDATE: Use landmark observations to reweight particles
                # If move failed, landmarks will be at expected positions -> particles that
                # didn't move get higher weight. If move succeeded, landmarks shift -> particles
                # that moved get higher weight.
                landmarks = self._extract_triangulation_landmarks(state)
                if landmarks:
                    self.particle_filter.update(landmarks)
                    self.particle_filter.resample()

            if triangulated:
                # Triangulation succeeded - trust it as ground truth
                NavigationStateManager.record_successful_move(state.nav, state.step_count)

                # Sync particle filter to triangulation position if it drifted
                if self.use_particle_filter and self.particle_filter.initialized:
                    pf_pos = self.particle_filter.get_position_estimate()
                    pf_distance = abs(state.row - pf_pos.row) + abs(state.col - pf_pos.col)

                    if pf_distance > PositionTrackingThresholds.PARTICLE_FILTER_DRIFT_THRESHOLD:
                        # PF has drifted - reset it to triangulation
                        self.particle_filter.reset_to_position(state.row, state.col)
            else:
                # No triangulation - use particle filter position
                if self.use_particle_filter and self.particle_filter.initialized:
                    pf_pos = self.particle_filter.get_position_estimate()
                    uncertainty = self.particle_filter.get_uncertainty()

                    old_pos = (state.row, state.col)
                    state.row, state.col = pf_pos.row, pf_pos.col

                    # Clamp to bounds
                    state.row = max(0, min(state.map_height - 1, state.row))
                    state.col = max(0, min(state.map_width - 1, state.col))

                    if (state.row, state.col) != old_pos:
                        self._logger.debug(
                            f"  PARTICLE FILTER: Position {old_pos} → ({state.row}, {state.col}) "
                            f"(uncertainty={uncertainty:.1f})"
                        )
                else:
                    # NO dead reckoning - hold position until triangulation can verify
                    self._logger.debug(
                        f"  POSITION: Holding at ({state.row}, {state.col}) (no triangulation, no particle filter)"
                    )
                    state.steps_since_last_triangulation = 999

        return triangulated

    def _manage_breadcrumbs(self, state: HarvestState, triangulated: bool) -> None:
        """Manage breadcrumb navigation trail.

        Breadcrumbs help the agent find its way back to base when triangulation
        fails. They are dropped when moving away from the assembler and cleared
        when returning to base.

        Args:
            state: Agent state
            triangulated: Whether triangulation succeeded this step
        """
        current_pos = (state.row, state.col)
        assembler_pos = state.discovery.stations.assembler
        chest_pos = state.discovery.stations.chest

        # Clear breadcrumbs when agent is back at base (near assembler or chest)
        if assembler_pos:
            dist_to_assembler = abs(current_pos[0] - assembler_pos[0]) + abs(current_pos[1] - assembler_pos[1])
            if dist_to_assembler <= PositionTrackingThresholds.BREADCRUMB_PROXIMITY and len(state.nav.breadcrumbs) > 5:
                # Back at base - clear old breadcrumbs for fresh trail next time
                NavigationStateManager.clear_breadcrumbs(state.nav)
        elif chest_pos:
            dist_to_chest = abs(current_pos[0] - chest_pos[0]) + abs(current_pos[1] - chest_pos[1])
            if dist_to_chest <= PositionTrackingThresholds.BREADCRUMB_PROXIMITY and len(state.nav.breadcrumbs) > 5:
                NavigationStateManager.clear_breadcrumbs(state.nav)

        if assembler_pos and triangulated:
            # Only drop breadcrumbs when we have good position (triangulation succeeded)
            # Drop breadcrumb every 5 cells or if we don't have many yet
            should_drop = False

            if len(state.nav.breadcrumbs) == 0:
                should_drop = True  # First breadcrumb
            elif len(state.nav.breadcrumbs) < 10:
                # Drop frequently early on to establish path
                last_crumb = state.nav.breadcrumbs[-1]
                distance = abs(current_pos[0] - last_crumb[0]) + abs(current_pos[1] - last_crumb[1])
                if distance >= 3:
                    should_drop = True
            else:
                # Drop less frequently once we have a good trail
                last_crumb = state.nav.breadcrumbs[-1]
                distance = abs(current_pos[0] - last_crumb[0]) + abs(current_pos[1] - last_crumb[1])
                if distance >= 5:
                    should_drop = True

            if should_drop:
                NavigationStateManager.add_breadcrumb(
                    state.nav, current_pos, state.step_count, PositionTrackingThresholds.MAX_BREADCRUMBS
                )

    def _get_vibe_for_phase(self, state: HarvestState) -> str:
        """Get the vibe to broadcast for the current phase.

        ADAPTIVE VIBES: Broadcasts the resource we're actually gathering,
        based on which extractors we've discovered and claimed.
        """
        # When navigation recovery is active, use neutral vibe for movement flexibility
        if state.nav.nav_failure_recovery_active:
            return "default"

        if state.phase == HarvestPhase.GATHER:
            # Check if we have an active claim - broadcast that resource
            for claim in state.resource_claims.values():
                if claim.agent_id == self._agent_id:
                    # Broadcasting the resource we're actively gathering
                    return f"{claim.resource_type}_a"

            # No active claim - broadcast next needed resource based on discoveries
            # Prioritize resources we need AND have discovered extractors for
            if state.discovery.heart_recipe:
                discovered_resources = []

                # Check which resource types we've discovered extractors for
                for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                    needed = state.discovery.heart_recipe.get(resource, 0)
                    current = getattr(state, resource, 0)
                    if current < needed:
                        # Check if we've discovered any extractors for this resource
                        extractor_list = state.discovery.extractors.get(resource, [])
                        if extractor_list and len(extractor_list) > 0:
                            discovered_resources.append(resource)

                # Broadcast first discovered resource we need
                if discovered_resources:
                    return f"{discovered_resources[0]}_a"

                # Fallback: broadcast first needed resource (encourages exploration)
                for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                    needed = state.discovery.heart_recipe.get(resource, 0)
                    current = getattr(state, resource, 0)
                    if current < needed:
                        return f"{resource}_a"
            return "default"
        elif state.phase == HarvestPhase.ASSEMBLE:
            return "heart_a"  # Fix: use heart_a instead of heart
        elif state.phase == HarvestPhase.DELIVER:
            return "default"  # Must be "default" to deposit hearts into chest
        elif state.phase == HarvestPhase.RECHARGE:
            return "charger"
        return "default"

    def _convert_action_name_to_action(self, action_name: str) -> Action:
        """Convert action name string to Action object."""
        if action_name == "noop":
            return Action(name="noop")
        elif action_name in (
            "north",
            "south",
            "east",
            "west",
        ) or action_name.startswith("move_"):
            # Handle both "north" and "move_north" formats
            direction = action_name.replace("move_", "")
            if direction in ("north", "south", "east", "west"):
                return Action(name=f"move_{direction}")
            return Action(name="noop")
        elif action_name.startswith("vibe:"):
            vibe_name = action_name[5:]
            return change_vibe_action(vibe_name)
        else:
            self._logger.warning(f"Unknown action name: {action_name}")
            return Action(name="noop")


class HarvestPolicy(MultiAgentPolicy):
    """Multi-agent wrapper for harvest policy."""

    def __init__(self, policy_env_info: PolicyEnvInterface):
        self._policy_env_info = policy_env_info

    def agent_policy(self, agent_id: int) -> StatefulAgentPolicy[HarvestState]:
        """Create a stateful policy for a single agent."""
        base_policy = HarvestAgentPolicy(self._policy_env_info, agent_id)
        return StatefulAgentPolicy(base_policy, self._policy_env_info, agent_id)
