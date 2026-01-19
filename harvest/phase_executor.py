"""Phase execution logic for harvest policy.

This module implements the execution layer for each phase of the harvest mission.
It coordinates between all the specialized managers to execute phase-specific behaviors.

Phases:
- GATHER: Collect carbon and oxygen from extractors
- ASSEMBLE: Craft hearts at the assembler
- DELIVER: Deposit hearts in the chest
- RECHARGE: Restore energy at chargers

The executor respects team coordination by checking resource claims, craft queue,
and avoiding collisions with teammates.
"""

import logging
import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from .constants import RecoveryThresholds
from .deadend_escape import DeadEndEscapeManager
from .discovery_state_manager import DiscoveryStateManager
from .map import MapCellType
from .pathfinding_manager import PathfindingManager
from .state import ExtractorRevisit, HarvestPhase, HarvestState
from .station_finder import StationFinder
from .team_coordinator import TeamCoordinator
from .types import CellType
from .utils import move_into_cell

if TYPE_CHECKING:
    from mettagrid.simulator.interface import AgentObservation

    from .exploration import ExplorationManager
    from .map import MapManager


@dataclass
class PhaseExecutorConfig:
    """Configuration for PhaseExecutor to reduce parameter count.

    Encapsulates all manager dependencies and configuration needed
    by the phase executor.
    """

    station_finder: StationFinder
    pathfinding_manager: PathfindingManager
    team_coordinator: TeamCoordinator
    tag_names: dict[int, str]
    map_manager: "MapManager"
    exploration_manager: "ExplorationManager"
    deadend_manager: DeadEndEscapeManager
    move_deltas: dict[str, tuple[int, int]]
    rng: random.Random
    logger: Optional[logging.Logger] = None


class PhaseExecutor:
    """Executes phase-specific behaviors for the harvest mission.

    This is the orchestration layer that brings together all specialized managers
    to execute the agent's current phase. It delegates to:
    - StationFinder: Locate stations and extractors
    - PathfindingManager: Navigate to targets
    - TeamCoordinator: Multi-agent coordination
    - MapManager: Map knowledge
    - ExplorationManager: Frontier-based exploration

    All methods are stateless - state lives in HarvestState.
    """

    def __init__(self, config: PhaseExecutorConfig):
        """Initialize the phase executor with configuration.

        Args:
            config: PhaseExecutorConfig containing all manager dependencies
        """
        self.station_finder = config.station_finder
        self.pathfinding_manager = config.pathfinding_manager
        self.team_coordinator = config.team_coordinator
        self.tag_names = config.tag_names
        self.map_manager = config.map_manager
        self.exploration_manager = config.exploration_manager
        self.deadend_manager = config.deadend_manager
        self.move_deltas = config.move_deltas
        self._rng = config.rng
        self._logger = config.logger if config.logger is not None else logging.getLogger("PhaseExecutor")

    def get_safe_directions(self, obs: "AgentObservation", state: Optional[HarvestState] = None) -> dict[str, bool]:
        """Get which directions are safe to move based on OBSERVATION ONLY.

        This is the CORE SAFETY LAYER that prevents wall collisions.
        Uses ONLY the 11x11 observation window (ground truth), ignores world coordinates.

        A direction is SAFE if the adjacent cell does NOT contain:
        - Wall (impassable terrain)
        - Another agent (collision risk)

        A direction is UNSAFE (but navigable) if it contains:
        - Extractor (can move into to use, but pathfinding should reach adjacent)
        - Station (assembler/chest/charger - move into to use)

        Args:
            obs: Current observation (11x11 window, agent at center)
            state: Optional state for optimization (uses parsed_tokens if available)

        Returns:
            Dict mapping direction to safety: {"north": bool, "south": bool, "east": bool, "west": bool}
            True = safe to move (empty cell or station/extractor)
            False = blocked (wall or other agent)
        """
        # Default: all directions safe (optimistic)
        safe_directions = {
            "north": True,
            "south": True,
            "east": True,
            "west": True,
        }

        if not obs or not obs.tokens:
            # No observation - return optimistic defaults
            # The environment will reject invalid moves
            self._logger.debug("  🔍 SAFETY: No observation tokens, assuming all directions safe")
            return safe_directions

        # Observation window center (agent's position in observation coordinates)
        obs_hr = self.station_finder._obs_hr  # = 5
        obs_wr = self.station_finder._obs_wr  # = 5

        if state and state.step_count % 100 == 0:
            self._logger.debug(f"  🔍 SAFETY: obs_center=({obs_hr}, {obs_wr}), checking adjacent cells")

        # Map directions to observation offsets
        direction_offsets = {
            "north": (-1, 0),
            "south": (1, 0),
            "east": (0, 1),
            "west": (0, -1),
        }

        # Check each direction for blocking obstacles
        for direction, (dr, dc) in direction_offsets.items():
            target_obs_r = obs_hr + dr
            target_obs_c = obs_wr + dc

            # Token locations use (row, col) format (from PackedCoordinate.unpack)
            target_location = (target_obs_r, target_obs_c)

            # Fast path: use parsed_tokens if available (O(1) lookup)
            if state is not None and state.parsed_tokens is not None:
                # Check if position is blocked (wall or agent)
                # position_index uses (row, col) format
                tokens_at_pos = state.parsed_tokens.position_index.get((target_obs_r, target_obs_c), [])
                for token_info in tokens_at_pos:
                    tag_name = token_info.tag_name
                    # Block on walls and other agents ONLY
                    # Stations and extractors are OK to move into (triggers onUse)
                    if "wall" in tag_name:
                        safe_directions[direction] = False
                        break
                    elif "agent" in tag_name:
                        # Block on other agents to avoid collision
                        safe_directions[direction] = False
                        break
            else:
                # Slow path: iterate through all tokens (O(n) where n = ~121)
                for tok in obs.tokens:
                    if tok.feature.name == "tag" and tok.location == target_location:
                        tag_name = self.tag_names.get(tok.value, "").lower()
                        # Block on walls and other agents ONLY
                        if "wall" in tag_name:
                            safe_directions[direction] = False
                            break
                        elif "agent" in tag_name:
                            safe_directions[direction] = False
                            break

        return safe_directions

    def pick_best_safe_direction(
        self,
        safe_directions: dict[str, bool],
        preferred_order: list[str],
    ) -> Optional[str]:
        """Pick the best safe direction from a list of preferences.

        Args:
            safe_directions: Dict of which directions are safe (from get_safe_directions)
            preferred_order: List of directions in order of preference

        Returns:
            First safe direction from preferred_order, or None if all unsafe
        """
        for direction in preferred_order:
            if direction in safe_directions and safe_directions[direction]:
                return direction
        return None

    def _make_move(self, state: HarvestState, obs: "AgentObservation", direction: str, reason: str) -> tuple[str, str]:
        """Create a safe move action using observation-first validation.

        NEW ARCHITECTURE: Check safety BEFORE generating the action, not after.
        Uses get_safe_directions() to proactively filter out unsafe moves.

        Args:
            state: Current state
            obs: Current observation
            direction: Preferred direction to move ("north", "south", "east", "west")
            reason: Reason for the action

        Returns:
            (action, reason) tuple - either the requested move or a safe alternative
        """
        if direction not in ["north", "south", "east", "west"]:
            self._logger.error(f"  ❌ Invalid direction: {direction}")
            return "noop", f"invalid_direction_{direction}_{reason}"

        # PROACTIVE SAFETY CHECK: Get safe directions from observation
        safe_directions = self.get_safe_directions(obs, state)

        # If requested direction is safe, use it
        if safe_directions[direction]:
            return f"move_{direction}", reason

        # Requested direction is blocked - find a safe alternative
        # Try alternatives in a sensible order based on original intent
        if direction in ["north", "south"]:
            # Was trying vertical, try horizontal alternatives
            alternatives = ["east", "west", "south" if direction == "north" else "north"]
        else:
            # Was trying horizontal, try vertical alternatives
            alternatives = ["north", "south", "west" if direction == "east" else "east"]

        for alt_dir in alternatives:
            if safe_directions[alt_dir]:
                self._logger.info(
                    f"  🔄 SAFETY REDIRECT: {direction} blocked, using {alt_dir} ({reason})"
                )
                return f"move_{alt_dir}", f"safe_alt_{alt_dir}_was_{direction}_{reason}"

        # All directions blocked - check if truly surrounded or at a station
        if not any(safe_directions.values()):
            # Truly surrounded - should only happen at stations/extractors
            self._logger.debug(f"  ⏸️  NO SAFE MOVES: All directions blocked ({reason})")
            return "noop", f"surrounded_{reason}"

        # Should never reach here
        self._logger.error("  ❌ IMPOSSIBLE: No safe direction found but some exist")
        return "noop", f"logic_error_{reason}"

    def _validate_move_against_observation(
        self, state: HarvestState, obs: "AgentObservation", action: str, reason: str
    ) -> tuple[str, str]:
        """Validate a move action against observation to prevent walking into obstacles.

        Args:
            state: Current state
            obs: Current observation
            action: Proposed move action (e.g., "move_north")
            reason: Reason for the action

        Returns:
            Validated (action, reason) tuple - may return different action if obstacle detected
        """
        if not obs or not obs.tokens:
            # DEBUG: Log when validation skipped due to missing observation
            if state.step_count % 100 == 0:  # Log every 100 steps to avoid spam
                self._logger.debug(f"  ⚠️  VALIDATION SKIPPED: No observation tokens (step {state.step_count})")
            return action, reason

        # Extract direction from action
        direction = action.replace("move_", "")
        if direction not in ["north", "south", "east", "west"]:
            return action, reason

        # Calculate target cell in observation space (agent is at center)
        obs_hr = self.station_finder._obs_hr
        obs_wr = self.station_finder._obs_wr
        agent_obs_r = obs_hr
        agent_obs_c = obs_wr

        # Map direction to observation offset
        direction_offsets = {
            "north": (-1, 0),
            "south": (1, 0),
            "east": (0, 1),
            "west": (0, -1),
        }

        dr, dc = direction_offsets[direction]
        target_obs_r = agent_obs_r + dr
        target_obs_c = agent_obs_c + dc

        # Check for WALLS and OTHER AGENTS
        # - Walls: Block completely (no purpose)
        # - Other agents: Block completely (collision)
        # - Stations/extractors: ALLOW (agents use them by moving into them - triggers onUse)
        is_blocked = False
        blocking_type = None
        target_tags = []

        for tok in obs.tokens:

            if tok.feature.name == "tag" and tok.location == (target_obs_r, target_obs_c):
                tag_name = self.tag_names.get(tok.value, "").lower()
                target_tags.append(tag_name)
                if "wall" in tag_name:
                    is_blocked = True
                    blocking_type = "wall"
                elif "agent" in tag_name:
                    is_blocked = True
                    blocking_type = "agent"

        if not is_blocked:
            # Allow move - empty, station, or extractor (stations/extractors trigger onUse)
            return action, reason

        # Target is a wall! Find an alternative direction that's not blocked
        target_desc = ", ".join(target_tags) if target_tags else "wall"
        self._logger.warning(
            f"  🚫 BLOCKED: Attempted {direction} into {target_desc} at obs({target_obs_r}, {target_obs_c}), "
            f"finding alternative direction"
        )

        # Try directions in order of preference based on original intent
        alternative_directions = []
        if direction in ["north", "south"]:
            # Was trying to move vertically, try horizontal alternatives first
            alternative_directions = ["east", "west", "south" if direction == "north" else "north"]
        else:
            # Was trying to move horizontally, try vertical alternatives first
            alternative_directions = ["north", "south", "west" if direction == "east" else "east"]

        for alt_dir in alternative_directions:
            alt_dr, alt_dc = direction_offsets[alt_dir]
            alt_target_r = agent_obs_r + alt_dr
            alt_target_c = agent_obs_c + alt_dc

            # Check if this alternative is also blocked (wall or agent)
            alt_is_blocked = False
            for tok in obs.tokens:

                if tok.feature.name == "tag" and tok.location == (alt_target_r, alt_target_c):
                    alt_tag_name = self.tag_names.get(tok.value, "").lower()
                    if "wall" in alt_tag_name or "agent" in alt_tag_name:
                        alt_is_blocked = True
                        break

            if not alt_is_blocked:
                # Found a clear alternative!
                self._logger.info(
                    f"  ✅ OBSTACLE AVOID: Switched from {direction} to {alt_dir} to avoid {blocking_type}"
                )
                return f"move_{alt_dir}", f"avoid_{blocking_type}_{alt_dir}_was_{direction}_{reason}"

        # All directions blocked by walls
        # Return noop instead of trying to move into a wall
        self._logger.warning("  ⚠️  SURROUNDED BY WALLS: All directions blocked by walls, using noop")
        return "noop", f"surrounded_by_walls_was_{reason}"

    def _find_assembler_obs_relative(self, obs: "AgentObservation") -> Optional[tuple[int, int]]:
        """Find assembler in observation, returning OBSERVATION-RELATIVE position.

        Unlike station_finder.find_assembler_in_observation which returns world coordinates,
        this returns the raw observation position (row, col) which is immune to position drift.

        Args:
            obs: Current observation

        Returns:
            Observation position (obs_row, obs_col) of assembler, or None if not found.
            The agent is at position (obs_hr, obs_wr) in the observation (center).
        """
        if not obs.tokens:
            return None

        # DEBUG: Check what tags we see
        tag_names_seen = []
        for tok in obs.tokens:
            if tok.feature.name == "tag":
                tag_name = self.tag_names.get(tok.value, "").lower()
                tag_names_seen.append(tag_name)
                if "assembler" in tag_name:
                    self._logger.warning(f"  🔍 FOUND ASSEMBLER in obs at {tok.location}!")
                    return tok.location  # Returns (obs_row, obs_col)

        # DEBUG: Log what we saw if no assembler
        if tag_names_seen:
            unique_tags = list(set(tag_names_seen))[:10]
            self._logger.debug(f"  🔍 No assembler in obs, saw: {', '.join(unique_tags)}")

        return None

    def _is_obs_cell_impassable(
        self, obs: "AgentObservation", obs_r: int, obs_c: int, state: Optional[HarvestState] = None
    ) -> bool:
        """Check if a cell in the observation is impassable.

        A cell is impassable if it contains:
        - wall
        - charger (stand adjacent to use)
        - assembler (stand adjacent to use)
        - chest (stand adjacent to use)
        - any extractor (stand adjacent to use)

        Args:
            obs: Current observation
            obs_r: Observation row
            obs_c: Observation column
            state: Optional state for O(1) lookup via parsed_tokens

        Returns:
            True if cell is impassable, False if traversable
        """
        # O(1) position lookup if parsed_tokens available
        if state is not None and state.parsed_tokens is not None:
            return state.parsed_tokens.is_position_blocked(obs_r, obs_c)

        if not obs.tokens:
            return False

        impassable_keywords = ["wall", "charger", "assembler", "chest", "extractor", "agent"]

        # obs_r and obs_c are in standard (row, col) convention here (function params)
        # tok.location is (row, col) format, so compare directly
        for tok in obs.tokens:
            if tok.feature.name == "tag" and tok.location == (obs_r, obs_c):
                tag_name = self.tag_names.get(tok.value, "").lower()
                for keyword in impassable_keywords:
                    if keyword in tag_name:
                        return True

        return False

    def _try_unstuck_navigation(self, state: HarvestState, obs: "AgentObservation") -> Optional[tuple[str, str]]:
        """Try safe directions when stuck for 3+ steps.

        NEW ARCHITECTURE: Use get_safe_directions() to find moves that won't hit walls.

        Args:
            state: Current state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason) if a safe direction found, None otherwise
        """
        if state.nav.consecutive_failed_moves < 3:
            return None

        self._logger.warning(
            f"  🔓 UNSTUCK: Stuck for {state.nav.consecutive_failed_moves} steps, trying safe directions"
        )

        # Get safe directions from observation
        safe_directions = self.get_safe_directions(obs, state)
        safe_dir_list = [d for d, safe in safe_directions.items() if safe]

        # DEBUG: Log what's in each direction
        obs_center = 5
        direction_offsets = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}
        direction_contents = {}
        for direction, (dr, dc) in direction_offsets.items():
            target_r = obs_center + dr
            target_c = obs_center + dc
            contents = []
            if state.parsed_tokens:
                tokens = state.parsed_tokens.position_index.get((target_r, target_c), [])
                contents = [t.tag_name for t in tokens]
            direction_contents[direction] = contents

        # Also log what's at agent's current position and raw observations
        all_tokens_at_center = []
        if state.parsed_tokens:
            all_tokens_at_center = [t.tag_name for t in state.parsed_tokens.position_index.get((obs_center, obs_center), [])]

        # Log observation tokens around agent (check for walls at north/east/south/west specifically)
        obs_sample = []
        agent_adjacent = {"north": [], "south": [], "east": [], "west": [], "center": []}
        if obs and obs.tokens:
            for tok in obs.tokens:
                if tok.feature.name == "tag":
                    row, col = tok.location
                    tag_name = self.tag_names.get(tok.value, f"unknown_{tok.value}")
                    # Check if this is adjacent to agent
                    if row == obs_center and col == obs_center:
                        agent_adjacent["center"].append(tag_name)
                    elif row == obs_center - 1 and col == obs_center:  # North
                        agent_adjacent["north"].append(tag_name)
                    elif row == obs_center + 1 and col == obs_center:  # South
                        agent_adjacent["south"].append(tag_name)
                    elif col == obs_center + 1 and row == obs_center:  # East
                        agent_adjacent["east"].append(tag_name)
                    elif col == obs_center - 1 and row == obs_center:  # West
                        agent_adjacent["west"].append(tag_name)

        self._logger.warning(
            f"  🔍 STUCK DEBUG: safe={safe_directions}, world_pos=({state.row},{state.col})"
        )
        self._logger.warning(
            f"  🔍 PARSED: N={direction_contents['north']}, S={direction_contents['south']}, "
            f"E={direction_contents['east']}, W={direction_contents['west']}, center={all_tokens_at_center}"
        )
        self._logger.warning(
            f"  🔍 RAW OBS: N={agent_adjacent['north']}, S={agent_adjacent['south']}, "
            f"E={agent_adjacent['east']}, W={agent_adjacent['west']}, center={agent_adjacent['center']}"
        )

        # CRITICAL BUG DETECTED: If observation shows empty cells but moves fail repeatedly,
        # the agent's BELIEVED position doesn't match its ACTUAL simulator position.
        # This happens when belief_conf=0.00 and position tracking has drifted.
        #
        # FIX: Try each direction directly with raw simulator actions, bypassing all our logic.
        if state.nav.consecutive_failed_moves >= 10:
            # Severe desync - try a completely raw move in any safe direction
            self._logger.error(
                f"  🚨 POSITION DESYNC: {state.nav.consecutive_failed_moves} failed moves with "
                f"empty cells visible. Believed pos=({state.row},{state.col}) likely wrong. "
                f"Using RAW actions to break desync."
            )

            # Try each "empty" direction from raw observation
            for direction in ["north", "south", "east", "west"]:
                if len(agent_adjacent[direction]) == 0:  # Truly empty in observation
                    self._logger.warning(f"  🚨 DESYNC FIX: Trying raw move_{direction} to empty cell")
                    # Return raw action name directly - don't use _make_move which might modify it
                    return f"move_{direction}", f"desync_fix_{direction}"

        if not safe_dir_list:
            # No safe directions available
            self._logger.warning("  🔓 UNSTUCK: No safe directions available")
            return None

        # Shuffle and pick first safe direction
        self._rng.shuffle(safe_dir_list)
        direction = safe_dir_list[0]

        self._logger.info(f"  🔓 UNSTUCK: Picked {direction} from {len(safe_dir_list)} safe options")
        return self._make_move(state, obs, direction, "unstuck_safe_move")

    def _find_visible_objects(
        self, state: HarvestState, obs: "AgentObservation"
    ) -> tuple[
        dict[str, tuple[int, int]], Optional[tuple[int, int]], Optional[tuple[int, int]], Optional[tuple[int, int]]
    ]:
        """Find all visible extractors, chargers, assembler, and chest in observation.

        Args:
            state: Current state
            obs: Current observation

        Returns:
            Tuple of (visible_extractors, visible_charger, visible_assembler, visible_chest)
            where visible_extractors is dict[resource_type -> (obs_row, obs_col)]
        """
        obs_center = 5

        # Find useful objects in observation
        visible_extractors_all = {
            "carbon": [],
            "oxygen": [],
            "germanium": [],
            "silicon": [],
        }  # resource_type -> list of (obs_row, obs_col)
        visible_charger = None
        visible_assembler = None
        visible_chest = None

        for tok in obs.tokens:
            if tok.feature.name != "tag":
                continue

            tag_name = self.tag_names.get(tok.value, "").lower()
            obs_row, obs_col = tok.location

            # Check for extractors - keep ALL of them, not just last!
            if "carbon_extractor" in tag_name:
                visible_extractors_all["carbon"].append((obs_row, obs_col))
            elif "oxygen_extractor" in tag_name:
                visible_extractors_all["oxygen"].append((obs_row, obs_col))
            elif "germanium_extractor" in tag_name:
                visible_extractors_all["germanium"].append((obs_row, obs_col))
            elif "silicon_extractor" in tag_name:
                visible_extractors_all["silicon"].append((obs_row, obs_col))
            elif "charger" in tag_name:
                visible_charger = (obs_row, obs_col)
            elif "assembler" in tag_name:
                visible_assembler = (obs_row, obs_col)
            elif "chest" in tag_name:
                visible_chest = (obs_row, obs_col)

        # Pick the CLOSEST extractor of each type (prevents oscillation between distant extractors)
        visible_extractors = {}
        for resource, positions in visible_extractors_all.items():
            if positions:
                # Pick closest by Manhattan distance from agent (obs_center)
                closest = min(positions, key=lambda pos: abs(pos[0] - obs_center) + abs(pos[1] - obs_center))
                visible_extractors[resource] = closest

        return visible_extractors, visible_charger, visible_assembler, visible_chest

    def _select_observation_target(
        self,
        state: HarvestState,
        visible_extractors: dict[str, tuple[int, int]],
        visible_charger: Optional[tuple[int, int]],
        visible_assembler: Optional[tuple[int, int]],
        visible_chest: Optional[tuple[int, int]],
        obs,
    ) -> tuple[Optional[tuple[int, int]], Optional[str]]:
        """Pick what to move toward based on phase and needs with commitment to prevent oscillation.

        Args:
            state: Current state
            visible_extractors: Dict of resource_type -> (obs_row, obs_col)
            visible_charger: Charger position if visible
            visible_assembler: Assembler position if visible
            visible_chest: Chest position if visible

        Returns:
            Tuple of (target_position, target_name) or (None, None) if no target found
        """
        target = None
        target_name = None

        # NAVIGATION PERSISTENCE: Check if we're committed to a target in GATHER phase
        if state.phase == HarvestPhase.GATHER and state.committed_obs_target_resource:
            committed_resource = state.committed_obs_target_resource
            steps_committed = state.committed_obs_target_steps
            steps_since_seen = state.step_count - state.committed_obs_target_last_seen_step

            # Check if committed resource is still visible and still needed
            recipe = state.discovery.heart_recipe or {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}
            current = getattr(state, committed_resource, 0)
            needed = recipe.get(committed_resource, 1)
            still_needed = current < needed

            if still_needed and committed_resource in visible_extractors:
                # Target still visible and needed - continue pursuing it!
                target = visible_extractors[committed_resource]
                target_name = f"{committed_resource}_extractor"
                state.committed_obs_target_steps += 1
                state.committed_obs_target_last_seen_step = state.step_count

                # Check if we've been pursuing too long without success (stuck on unreachable extractor)
                if steps_committed > state.obs_target_commitment_duration:
                    self._logger.info(
                        f"  🔄 COMMITMENT EXPIRED: Pursued {committed_resource} for {steps_committed} steps, "
                        f"reconsidering targets"
                    )
                    state.committed_obs_target_resource = None
                    state.committed_obs_target_steps = 0
                    # Fall through to select new target
                else:
                    self._logger.debug(
                        f"  🎯 COMMITTED: Continuing to pursue {committed_resource} extractor "
                        f"(step {steps_committed}/{state.obs_target_commitment_duration})"
                    )
                    return target, target_name
            elif steps_since_seen < 3:
                # Target disappeared recently but might reappear - give it a few steps
                state.committed_obs_target_steps += 1
                self._logger.debug(
                    f"  🔍 COMMITMENT HELD: {committed_resource} not visible but only {steps_since_seen} steps ago"
                )
                # Don't return target, but don't clear commitment yet - will explore/move and check again
            else:
                # Target gone for 3+ steps or no longer needed - clear commitment
                reason = "no longer needed" if not still_needed else f"not seen for {steps_since_seen} steps"
                self._logger.info(
                    f"  ❌ COMMITMENT CLEARED: {committed_resource} {reason}, selecting new target"
                )
                state.committed_obs_target_resource = None
                state.committed_obs_target_steps = 0
                # Fall through to select new target

        if state.phase == HarvestPhase.GATHER:
            # Look for extractors for needed resources - SMART PRIORITY
            # Priority order:
            # 1. Resources with 0 discovered extractors (MUST find them!)
            # 2. Resources partially gathered (finish what we started)
            # 3. Resources with 0 inventory but known extractors (by deficit)
            recipe = state.discovery.heart_recipe or {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}

            # Get extractor counts for each resource type
            extractor_counts = {
                "carbon": len(self.map_manager.carbon_extractors),
                "oxygen": len(self.map_manager.oxygen_extractors),
                "germanium": len(self.map_manager.germanium_extractors),
                "silicon": len(self.map_manager.silicon_extractors),
            }

            # Categorize resources by priority
            undiscovered = []  # No extractors discovered yet
            partial = []  # Have some inventory
            zero_with_extractors = []  # Have 0 but know where extractors are
            discovered_not_visible = []  # Discovered but not currently visible

            for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                current = getattr(state, resource, 0)
                needed = recipe.get(resource, 1)
                deficit = needed - current
                if deficit <= 0:
                    continue  # Don't need more

                has_extractors = extractor_counts.get(resource, 0) > 0

                if not has_extractors:
                    undiscovered.append((resource, deficit))
                elif resource in visible_extractors:
                    # Visible extractor - prioritize by current inventory
                    if current > 0:
                        partial.append((resource, deficit))
                    else:
                        zero_with_extractors.append((resource, deficit))
                elif has_extractors:
                    # Discovered but not visible - lower priority than visible
                    discovered_not_visible.append((resource, deficit))

            # Sort categories
            undiscovered.sort(key=lambda x: x[1])  # Smallest deficit first
            partial.sort(key=lambda x: x[1])  # Smallest deficit first
            zero_with_extractors.sort(key=lambda x: x[1], reverse=True)  # Largest deficit first
            discovered_not_visible.sort(key=lambda x: x[1])  # Smallest deficit first

            # Priority order to ensure ALL resources are collected:
            # 1. Resources at ZERO inventory (must collect these first!)
            # 2. Resources partially gathered (finish what we started, but lower priority than zeros)
            # 3. Discovered-but-not-visible (explore for them)
            # 4. Undiscovered (discover new sources)
            # This prevents agents from specializing in 1-2 resources while ignoring others!
            priority_list = zero_with_extractors + partial + discovered_not_visible + undiscovered

            # Target highest priority resource (visible first, then discovered-but-not-visible)
            target_resource_not_visible = None
            for resource, deficit in priority_list:
                if resource in visible_extractors:
                    target = visible_extractors[resource]
                    target_name = f"{resource}_extractor"

                    # COMMIT to this target to prevent oscillation
                    if state.committed_obs_target_resource != resource:
                        # New target selected - start commitment
                        state.committed_obs_target_resource = resource
                        state.committed_obs_target_steps = 1
                        state.committed_obs_target_last_seen_step = state.step_count
                        self._logger.info(
                            f"  🎯 NEW COMMITMENT: {resource} extractor for {state.obs_target_commitment_duration} steps "
                            f"(deficit={deficit}, discovered={extractor_counts.get(resource, 0)})"
                        )

                    self._logger.debug(
                        f"  👁️  OBS NAV GATHER: Targeting VISIBLE {resource} extractor "
                        f"(deficit={deficit}, discovered={extractor_counts.get(resource, 0)})"
                    )
                    break
                elif extractor_counts.get(resource, 0) > 0 and target_resource_not_visible is None:
                    # Discovered but not visible - will explore for it if no visible extractor found
                    target_resource_not_visible = resource

            # If no visible extractor but we have discovered extractors, NAVIGATE TO THEM!
            if not target and target_resource_not_visible:
                # Get the discovered extractors for this resource
                if target_resource_not_visible == "carbon":
                    extractors = self.map_manager.carbon_extractors
                elif target_resource_not_visible == "oxygen":
                    extractors = self.map_manager.oxygen_extractors
                elif target_resource_not_visible == "germanium":
                    extractors = self.map_manager.germanium_extractors
                else:  # silicon
                    extractors = self.map_manager.silicon_extractors

                if extractors:
                    # Find closest discovered extractor (extractors are tuples (row, col))
                    closest_pos = min(extractors, key=lambda pos: abs(pos[0] - state.row) + abs(pos[1] - state.col))
                    # Use pathfinding to navigate to the discovered extractor
                    self._logger.warning(
                        f"  👁️  OBS NAV GATHER: No visible extractor for {target_resource_not_visible}, "
                        f"but discovered at {closest_pos} - using pathfinding to navigate!"
                    )
                    # Ask pathfinding to navigate there (reach_adjacent=True to get close enough to use)
                    nav_action = self.pathfinding_manager.navigate_to_position(state, closest_pos, True, obs=obs)
                    if nav_action:
                        # Return a special marker to signal pathfinding action
                        # We'll return this via a different path
                        return (None, f"pathfind_to_discovered_{target_resource_not_visible}_extractor")
                    # If pathfinding returns None, fall through to exploration

        elif state.phase == HarvestPhase.ASSEMBLE:
            if visible_assembler:
                target = visible_assembler
                target_name = "assembler"
                # Reset search pattern when assembler found
                if state.nav.search_pattern_active:
                    self._logger.info("  🔍 SEARCH PATTERN: Assembler found! Resetting pattern.")
                    state.nav.search_pattern_active = False
            elif visible_chest:
                # If assembler not visible, navigate toward chest (usually adjacent to assembler)
                target = visible_chest
                target_name = "chest_to_find_assembler"
                self._logger.info(
                    f"  👁️  OBS NAV: Assembler not visible, navigating toward chest at obs{visible_chest} "
                    f"(assembler usually adjacent)"
                )

        elif state.phase == HarvestPhase.DELIVER:
            if visible_chest:
                target = visible_chest
                target_name = "chest"

        elif state.phase == HarvestPhase.RECHARGE:
            if visible_charger:
                target = visible_charger
                target_name = "charger"

        return target, target_name

    def _navigate_toward_visible_object(
        self, state: HarvestState, obs: "AgentObservation", target: tuple[int, int], target_name: str
    ) -> Optional[tuple[str, str]]:
        """Navigate to a visible object in observation.

        Args:
            state: Current state
            obs: Current observation
            target: Target position in observation coordinates (obs_row, obs_col)
            target_name: Name of target for logging

        Returns:
            Tuple of (action_name, reason) if navigation successful, None if blocked
        """
        obs_center = 5
        target_r, target_c = target
        dr = target_r - obs_center
        dc = target_c - obs_center
        manhattan_dist = abs(dr) + abs(dc)

        # If target is ADJACENT (distance 1), interact with it!
        # - EXTRACTORS: Use NOOP when adjacent to extract resources
        # - ASSEMBLER/CHEST: Move INTO them to interact
        if manhattan_dist == 1:
            # Check if target is an extractor - they require NOOP when adjacent
            if "extractor" in target_name.lower():
                self._logger.info(
                    f"  👁️  OBS NAV: ADJACENT to {target_name} at obs{target}, using NOOP to extract"
                )
                return "noop", f"obs_nav_extract_{target_name}"
            else:
                # Assembler/chest/charger - move into them
                if dr == -1:
                    direction = "north"
                elif dr == 1:
                    direction = "south"
                elif dc == -1:
                    direction = "west"
                else:
                    direction = "east"
                self._logger.info(
                    f"  👁️  OBS NAV: ADJACENT to {target_name} at obs{target}, moving {direction} INTO it to interact"
                )
                return self._make_move(state, obs, direction, f"obs_nav_interact_{target_name}")

        # If target is at same position (distance 0), move off to re-approach
        if manhattan_dist == 0:
            self._logger.info(
                f"  👁️  OBS NAV: ON {target_name} at obs{target}, moving north to step off and re-approach"
            )
            return self._make_move(state, obs, "north", f"obs_nav_step_off_{target_name}")

        # Target is far away - move toward it
        # Try both directions in order of priority (vertical vs horizontal)
        # But check if each direction is blocked using observation tokens
        directions_to_try = []
        if abs(dr) > abs(dc):
            # Prioritize vertical, then horizontal
            directions_to_try = [
                ("south" if dr > 0 else "north", dr, 0),
                ("east" if dc > 0 else "west", 0, dc),
            ]
        else:
            # Prioritize horizontal, then vertical
            directions_to_try = [
                ("east" if dc > 0 else "west", 0, dc),
                ("south" if dr > 0 else "north", dr, 0),
            ]

        # Try each direction and check if it's blocked
        for direction, delta_row, delta_col in directions_to_try:
            if delta_row == 0 and delta_col == 0:
                continue  # Skip if no movement in this direction

            # Check if target direction is blocked by ANY impassable object
            check_r = obs_center + (1 if "south" in direction else (-1 if "north" in direction else 0))
            check_c = obs_center + (1 if "east" in direction else (-1 if "west" in direction else 0))

            if not self._is_obs_cell_impassable(obs, check_r, check_c):
                self._logger.info(
                    f"  👁️  OBS NAV: Moving {direction} toward visible {target_name} at obs{target} "
                    f"(distance={manhattan_dist})"
                )
                return self._make_move(state, obs, direction, f"obs_nav_to_{target_name}")

        # Both directions blocked - return None
        self._logger.warning(
            f"  👁️  OBS NAV: Target {target_name} visible at obs{target} but all paths blocked, using random movement"
        )
        return None

    def _observation_driven_navigation(self, state: HarvestState, obs: "AgentObservation") -> Optional[tuple[str, str]]:
        """Navigate using ONLY observation when position tracking is lost.

        When belief_conf is very low, world coordinates are meaningless.
        Instead, look at what's VISIBLE in the observation and move toward useful objects.

        Strategy:
        1. Check what's visible in observation (extractors, chargers, assembler, chest)
        2. Move toward useful objects based on current phase/needs
        3. If nothing useful visible, explore (move in clear direction)

        Args:
            state: Current state
            obs: Current observation (ground truth, centered on agent's TRUE position)

        Returns:
            Tuple of (action_name, reason) or None if no action determined
        """
        if not obs.tokens:
            return None

        # Step 1: Try unstuck navigation if agent is stuck
        unstuck_action = self._try_unstuck_navigation(state, obs)
        if unstuck_action:
            return unstuck_action

        # Step 2: Find all visible objects
        visible_extractors, visible_charger, visible_assembler, visible_chest = self._find_visible_objects(state, obs)

        # Step 3: Select target based on phase and needs
        target, target_name = self._select_observation_target(
            state, visible_extractors, visible_charger, visible_assembler, visible_chest, obs
        )

        # Handle special case: pathfinding action returned via target_name
        if target is None and target_name and target_name.startswith("pathfind_to_discovered_"):
            # Extract the resource type and get the pathfinding action
            resource = target_name.replace("pathfind_to_discovered_", "").replace("_extractor", "")
            if resource == "carbon":
                extractors = self.map_manager.carbon_extractors
            elif resource == "oxygen":
                extractors = self.map_manager.oxygen_extractors
            elif resource == "germanium":
                extractors = self.map_manager.germanium_extractors
            else:  # silicon
                extractors = self.map_manager.silicon_extractors

            if extractors:
                closest_pos = min(extractors, key=lambda pos: abs(pos[0] - state.row) + abs(pos[1] - state.col))
                nav_action = self.pathfinding_manager.navigate_to_position(state, closest_pos, True, obs=obs)
                if nav_action:
                    return nav_action.name, target_name

        # Step 4: Navigate toward the selected target
        if target is not None and target_name is not None:
            return self._navigate_toward_visible_object(state, obs, target, target_name)

        return None

    def _systematic_search_pattern(
        self, state: HarvestState, obs: "AgentObservation", reason: str = "systematic_search"
    ) -> tuple[str, str]:
        """Execute systematic expanding square spiral search pattern.

        When the agent has all resources but can't find the assembler (position lost),
        use an expanding square spiral instead of random wandering. This is FAR more
        efficient on large maps.

        Pattern: N, E, S, S, W, W, N, N, N, E, E, E, S, S, S, S, ...
        Each direction is repeated with increasing length: 1,1,2,2,3,3,4,4,...

        Args:
            state: Current state
            obs: Current observation
            reason: Reason for search

        Returns:
            Tuple of (action_name, reason)
        """
        # Observation window size (11×11, centered at index 5)
        obs_center = 5

        # Initialize search pattern if not active
        if not state.nav.search_pattern_active:
            state.nav.search_pattern_active = True
            state.nav.search_pattern_start_pos = (state.row, state.col)
            state.nav.search_pattern_steps = 0
            state.nav.search_pattern_direction_idx = 0  # Start going North
            # Start with larger leg length if searching for assembler near center
            if "assembler" in reason and "center" in reason:
                state.nav.search_pattern_leg_length = 10  # Start big for faster coverage
                state.nav.search_pattern_legs_completed = 18  # Pretend we already did small circles
                self._logger.warning("  🔍 SEARCH PATTERN: FAST SEARCH from center, starting with leg_length=10")
            else:
                state.nav.search_pattern_leg_length = 1
                state.nav.search_pattern_legs_completed = 0
            self._logger.info(
                f"  🔍 SEARCH PATTERN: Initialized expanding square spiral from {state.nav.search_pattern_start_pos}"
            )

        # Define directions: N=0, E=1, S=2, W=3
        direction_names = ["north", "east", "south", "west"]
        direction_deltas = [(-1, 0), (0, 1), (1, 0), (0, -1)]  # N, E, S, W

        # Get current direction
        direction_name = direction_names[state.nav.search_pattern_direction_idx]
        dr, dc = direction_deltas[state.nav.search_pattern_direction_idx]

        # Check if direction is blocked by obstacles during navigation
        check_r = obs_center + dr
        check_c = obs_center + dc
        is_blocked = False
        searching_for_assembler = "assembler" in reason.lower()

        for tok in obs.tokens:

            if tok.feature.name == "tag" and tok.location == (check_r, check_c):
                tag_name = self.tag_names.get(tok.value, "").lower()

                if searching_for_assembler:
                    # When searching for assembler, only avoid walls
                    if "wall" in tag_name:
                        is_blocked = True
                        break
                else:
                    # When exploring, avoid walls and all stations
                    if any(x in tag_name for x in ["wall", "extractor", "assembler", "chest", "charger"]):
                        is_blocked = True
                        break

        # If blocked, try alternative directions
        if is_blocked:
            self._logger.warning(f"  🔍 SEARCH PATTERN: {direction_name} blocked, trying alternatives")
            # Try other directions in order
            for alt_idx in [
                (state.nav.search_pattern_direction_idx + 1) % 4,
                (state.nav.search_pattern_direction_idx + 3) % 4,
                (state.nav.search_pattern_direction_idx + 2) % 4,
            ]:
                alt_name = direction_names[alt_idx]
                alt_dr, alt_dc = direction_deltas[alt_idx]
                alt_check_r = obs_center + alt_dr
                alt_check_c = obs_center + alt_dc

                # Check if alternative is also blocked (context-aware)
                alt_is_blocked = False
                for tok in obs.tokens:

                    if tok.feature.name == "tag" and tok.location == (alt_check_r, alt_check_c):
                        alt_tag_name = self.tag_names.get(tok.value, "").lower()

                        if searching_for_assembler:
                            # When searching for assembler, only avoid walls
                            if "wall" in alt_tag_name:
                                alt_is_blocked = True
                                break
                        else:
                            # When exploring, avoid walls and all stations
                            if any(x in alt_tag_name for x in ["wall", "extractor", "assembler", "chest", "charger"]):
                                alt_is_blocked = True
                                break

                if not alt_is_blocked:
                    direction_name = alt_name
                    self._logger.info(f"  🔍 SEARCH PATTERN: Using alternative direction {alt_name}")
                    # Don't update pattern state - just skip this step
                    return self._make_move(state, obs, alt_name, f"{reason}_alt_{alt_name}")

            # All directions blocked - this should be rare
            self._logger.error("  🔍 SEARCH PATTERN: All directions blocked!")
            return "noop", f"{reason}_all_blocked"

        # Execute move in current direction
        state.nav.search_pattern_steps += 1

        # Check if we've completed the current leg
        if state.nav.search_pattern_steps >= state.nav.search_pattern_leg_length:
            # Move to next direction (turn right in spiral)
            state.nav.search_pattern_direction_idx = (state.nav.search_pattern_direction_idx + 1) % 4
            state.nav.search_pattern_steps = 0
            state.nav.search_pattern_legs_completed += 1

            # Every 2 legs, increase the leg length (1,1,2,2,3,3,4,4,...)
            if state.nav.search_pattern_legs_completed % 2 == 0:
                state.nav.search_pattern_leg_length += 1

            self._logger.debug(
                f"  🔍 SEARCH PATTERN: Completed leg {state.nav.search_pattern_legs_completed}, "
                f"new direction={direction_names[state.nav.search_pattern_direction_idx]}, "
                f"leg_length={state.nav.search_pattern_leg_length}"
            )

        # Reset search pattern if we've searched too far
        # For LARGE maps (machina_1 is 200x200), we need a MUCH bigger search area
        # After 80 legs, leg_length=40, covering ~40x40 = 1600 cells
        # If still not found after 80 legs, restart from a random offset
        if state.nav.search_pattern_legs_completed >= 80:
            self._logger.warning(
                "  🔍 SEARCH PATTERN: Searched 1600+ cells without finding assembler, "
                "restarting pattern from new position"
            )
            # Reset pattern state but move to a random offset before restarting
            state.nav.search_pattern_active = False
            state.nav.search_pattern_legs_completed = 0
            state.nav.search_pattern_leg_length = 1
            state.nav.search_pattern_steps = 0

            # Move in a random direction to explore a different area
            directions = ["north", "south", "east", "west"]
            random_dir = directions[self._rng.randint(0, 3)]
            return self._make_move(state, obs, random_dir, f"{reason}_pattern_restart_{random_dir}")

        self._logger.debug(
            f"  🔍 SEARCH PATTERN: Moving {direction_name} (leg {state.nav.search_pattern_legs_completed + 1}, "
            f"step {state.nav.search_pattern_steps}/{state.nav.search_pattern_leg_length})"
        )

        return self._make_move(
            state, obs, direction_name, f"{reason}_spiral_{direction_name}_leg{state.nav.search_pattern_legs_completed}"
        )

    def _has_all_resources(self, state: HarvestState) -> bool:
        """Check if agent has all resources needed for crafting.

        Args:
            state: Current state

        Returns:
            True if has all required resources
        """
        if state.discovery.heart_recipe is None:
            return False

        for resource, amount in state.discovery.heart_recipe.items():
            if resource == "energy":
                continue
            current_amount = getattr(state, resource, 0)
            if current_amount < amount:
                return False

        return True

    def _immediate_observation_move(
        self, state: HarvestState, obs: "AgentObservation", reason: str = "pathfinding_failed"
    ) -> tuple[str, str]:
        """IMMEDIATELY move using observation to pick a safe direction.

        NEW ARCHITECTURE: Use observation to guarantee safe movement.
        Never attempt moves into walls - we can see them!

        Args:
            state: Current state
            obs: Current observation (ground truth)
            reason: Why we're using this (for logging)

        Returns:
            Tuple of (action_name, reason)
        """
        # Get safe directions from observation (ground truth)
        safe_directions = self.get_safe_directions(obs, state)

        # Pick a random safe direction
        safe_dir_list = [d for d, safe in safe_directions.items() if safe]

        if not safe_dir_list:
            # No safe directions - truly surrounded (shouldn't happen in open world)
            self._logger.error(f"  🚨 IMPOSSIBLE: Agent surrounded by walls ({reason})")
            return "noop", f"surrounded_{reason}"

        # Shuffle for randomness, then pick first
        self._rng.shuffle(safe_dir_list)
        chosen_direction = safe_dir_list[0]

        self._logger.info(
            f"  🎯 OBSERVATION MOVE: Picked {chosen_direction} from {len(safe_dir_list)} safe options ({reason})"
        )
        return self._make_move(state, obs, chosen_direction, f"obs_safe_{reason}")

    def execute_phase(self, state: HarvestState, obs: "AgentObservation") -> tuple[str, str]:
        """Execute the current phase and return the next action.

        This is the main dispatcher that delegates to phase-specific methods.

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason) where action_name is one of:
            - "north", "south", "east", "west": Movement
            - "noop": Stay in place and interact with adjacent station
            - "vibe:<name>": Change vibe
        """
        # CRITICAL OVERRIDE: When completely lost (belief_conf=0.00) and stuck (10+ failed moves),
        # the simulator has entered an impossible state. Try NOOP for 3 steps to reset, then move.
        belief_conf = state.belief.position.confidence if state.belief else 1.0
        if belief_conf < 0.01 and state.nav.consecutive_failed_moves >= 10:
            # Try NOOPs first (maybe we're in some state that needs resetting)
            if state.nav.consecutive_failed_moves >= 10 and state.nav.consecutive_failed_moves < 13:
                self._logger.error(
                    f"  🚨 SIMULATOR RESET: Stuck {state.nav.consecutive_failed_moves} steps, "
                    f"trying NOOP to reset state"
                )
                return "noop", "simulator_reset_noop"

            self._logger.error(
                f"  🚨 EMERGENCY MODE: belief_conf={belief_conf:.2f}, stuck={state.nav.consecutive_failed_moves} steps. "
                f"Using PURE observation movement, bypassing all logic."
            )
            # Get safe directions and pick one randomly
            safe_directions = self.get_safe_directions(obs, state)
            safe_dirs = [d for d, safe in safe_directions.items() if safe]
            if safe_dirs:
                self._rng.shuffle(safe_dirs)
                direction = safe_dirs[0]
                self._logger.error(f"  🚨 EMERGENCY: Moving {direction} (pure observation)")
                return f"move_{direction}", "emergency_obs_movement"
            else:
                self._logger.error("  🚨 EMERGENCY: No safe directions, using NOOP")
                return "noop", "emergency_surrounded"

        if state.phase == HarvestPhase.ASSEMBLE:
            has_resources = self._has_all_resources(state)
            self._logger.debug(f"  🔍 OVERRIDE: phase=ASSEMBLE, has_resources={has_resources}")

            if has_resources:
                # ALWAYS use observation-based detection when available - it's ground truth!
                # Position coordinates can be wrong even with high confidence due to drift.
                obs_assembler_pos = self._find_assembler_obs_relative(obs)
                self._logger.debug(f"  🔍 OVERRIDE: obs_assembler_pos={obs_assembler_pos}")

                if obs_assembler_pos is not None:
                    obs_row, obs_col = obs_assembler_pos
                    obs_hr = self.station_finder._obs_hr
                    obs_wr = self.station_finder._obs_wr
                    dr = obs_row - obs_hr  # Row offset from center (agent position)
                    dc = obs_col - obs_wr  # Col offset from center
                    obs_dist = abs(dr) + abs(dc)
                    self._logger.debug(f"  🔍 OVERRIDE: assembler_dist={obs_dist}, dr={dr}, dc={dc}")

                    if obs_dist == 1:
                        # ADJACENT - move INTO assembler immediately!
                        # BYPASS VALIDATION: Moving into assembler is intentional, not an obstacle
                        if dr == -1:
                            direction = "north"
                        elif dr == 1:
                            direction = "south"
                        elif dc == -1:
                            direction = "west"
                        else:
                            direction = "east"

                        self._logger.warning(
                            f"  🎯🎯🎯 CRITICAL CRAFT OVERRIDE (OBS): Adjacent to assembler, "
                            f"moving {direction} to craft (energy={state.energy})"
                        )
                        # Return raw action WITHOUT validation - assembler is meant to be entered
                        return f"move_{direction}", "critical_craft_override_obs"

                # Assembler not visible - NAVIGATE TO CENTER (assembler is near map center!)
                # Use compass navigation: move toward center (250, 250) while avoiding obstacles
                # When close to center, switch to expanding search to find assembler

                center_r = state.map_height // 2
                center_c = state.map_width // 2

                # Calculate direction toward center
                dr_to_center = center_r - state.row
                dc_to_center = center_c - state.col
                distance_to_center = abs(dr_to_center) + abs(dc_to_center)

                self._logger.warning(
                    f"  🧭 COMPASS NAV: Distance to center=({distance_to_center}), "
                    f"offset=({dr_to_center},{dc_to_center})"
                )

                # If we're close to center (within 15 cells), use expanding search pattern
                # This handles uncertainty in position and searches systematically
                if distance_to_center <= 15:
                    self._logger.warning("  🔍 NEAR CENTER: Switching to expanding search")
                    action, reason = self._systematic_search_pattern(state, obs, "searching_for_assembler_near_center")
                    return action, reason

                # Far from center - use compass navigation to get closer
                obs_hr = self.station_finder._obs_hr
                obs_wr = self.station_finder._obs_wr
                direction_offsets = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}

                # Pick direction that moves us closer to center
                preferred_directions = []
                if abs(dr_to_center) > abs(dc_to_center):
                    # Row difference larger - prioritize N/S movement
                    if dr_to_center < 0:
                        preferred_directions = ["north", "east", "west", "south"]
                    else:
                        preferred_directions = ["south", "east", "west", "north"]
                else:
                    # Col difference larger - prioritize E/W movement
                    if dc_to_center < 0:
                        preferred_directions = ["west", "north", "south", "east"]
                    else:
                        preferred_directions = ["east", "north", "south", "west"]

                # Try directions in order, only avoiding walls
                # (Compass nav is used to find assembler, so don't avoid it!)
                for direction in preferred_directions:
                    dr, dc = direction_offsets[direction]
                    target_r = obs_hr + dr
                    target_c = obs_wr + dc

                    # Check if direction has a wall
                    has_wall = False
                    for tok in obs.tokens:
                        if tok.feature.name == "tag" and tok.location == (target_r, target_c):
                            tag_name = self.tag_names.get(tok.value, "").lower()
                            if "wall" in tag_name:
                                has_wall = True
                                break

                    if not has_wall:
                        return self._make_move(state, obs, direction, f"compass_nav_to_center_{direction}")

                # All directions blocked by walls - noop
                return "noop", "compass_nav_surrounded_by_walls"

        # Update teammate observations before executing phase
        self.team_coordinator.update_teammate_observations(state, obs)

        # Observation-driven nav checks for walls and avoids them
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.30:
            # If position confidence improved, reset search pattern to use normal nav
            pass  # Logic below handles low confidence case
        else:
            # Position confidence is good - reset search pattern if active
            has_undiscovered = False
            if state.phase == HarvestPhase.GATHER:
                recipe = state.discovery.heart_recipe or {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}
                for r in ["carbon", "oxygen", "germanium", "silicon"]:
                    needed = recipe.get(r, 0)
                    current = getattr(state, r, 0)
                    if needed > current:
                        # We need this resource - check if we have extractors
                        if r == "carbon" and len(self.map_manager.carbon_extractors) == 0:
                            has_undiscovered = True
                            break
                        elif r == "oxygen" and len(self.map_manager.oxygen_extractors) == 0:
                            has_undiscovered = True
                            break
                        elif r == "germanium" and len(self.map_manager.germanium_extractors) == 0:
                            has_undiscovered = True
                            break
                        elif r == "silicon" and len(self.map_manager.silicon_extractors) == 0:
                            has_undiscovered = True
                            break

            if state.nav.search_pattern_active and not has_undiscovered:
                self._logger.info(
                    f"  🔍 SEARCH PATTERN: Position confidence improved to {belief_conf:.2f}, resetting pattern"
                )
                state.nav.search_pattern_active = False

        if belief_conf < 0.30:
            # SPECIAL CASE: In ASSEMBLE phase with all resources, use OBSERVATION-BASED crafting
            # Position tracking is unreliable, but OBSERVATION is GROUND TRUTH
            if (
                state.phase == HarvestPhase.ASSEMBLE
                and state.discovery.stations.assembler is not None
                and self._has_all_resources(state)
            ):
                # Use observation to find assembler - observation is ground truth!
                # Don't trust stored coordinates or blind navigation when position is lost.
                obs_assembler_pos = self._find_assembler_obs_relative(obs)

                if obs_assembler_pos is not None:
                    obs_row, obs_col = obs_assembler_pos
                    obs_hr = self.station_finder._obs_hr
                    obs_wr = self.station_finder._obs_wr
                    dr = obs_row - obs_hr  # Row offset from center (agent position)
                    dc = obs_col - obs_wr  # Col offset from center
                    obs_dist = abs(dr) + abs(dc)

                    self._logger.debug(
                        f"  👁️  LOW CONF ASSEMBLER: Found at obs({obs_row}, {obs_col}), "
                        f"relative ({dr}, {dc}), dist={obs_dist}, conf={belief_conf:.2f}"
                    )

                    if obs_dist == 0:
                        # ON the assembler - move off to adjacent cell
                        self._logger.info("  🔧 LOW CONF ON ASSEMBLER: At obs center, moving off to craft")
                        return self._make_move(state, obs, "north", "obs_low_conf_moving_off_assembler")

                    elif obs_dist == 1:
                        # ADJACENT - move INTO assembler to trigger onUse()
                        if dr == -1:
                            direction = "north"
                        elif dr == 1:
                            direction = "south"
                        elif dc == -1:
                            direction = "west"
                        else:
                            direction = "east"

                        self._logger.info(
                            f"  🔧 LOW CONF OBS CRAFTING: Adjacent to assembler at obs({obs_row}, {obs_col}), "
                            f"moving {direction} to trigger onUse()"
                        )
                        return self._make_move(state, obs, direction, "obs_low_conf_crafting_at_assembler")

                    else:
                        # Not adjacent - navigate toward assembler using observation
                        if abs(dr) >= abs(dc):
                            direction = "north" if dr < 0 else "south"
                        else:
                            direction = "west" if dc < 0 else "east"
                        self._logger.debug(f"  👁️  LOW CONF NAV: Moving {direction} toward assembler (dist={obs_dist})")
                        return self._make_move(state, obs, direction, f"obs_low_conf_nav_to_assembler_dist_{obs_dist}")

                else:
                    # Assembler NOT visible - use BLIND NAVIGATION toward stored position
                    # Even with position drift, moving in the general direction helps
                    # This is the original strategy that worked 33% of the time
                    assembler_r, assembler_c = state.discovery.stations.assembler
                    dr = assembler_r - state.row
                    dc = assembler_c - state.col
                    manhattan_dist = abs(dr) + abs(dc)

                    # Only use blind nav if we're moderately confident (conf >= 0.10)
                    # Below 0.10, positions are meaningless - try observation nav first
                    # EXCEPT for RECHARGE phase - let do_recharge handle it!
                    if belief_conf < 0.10 and state.phase != HarvestPhase.RECHARGE:
                        self._logger.warning(
                            f"  🚨 POSITION COMPLETELY LOST (conf={belief_conf:.2f}), "
                            "trying observation-based navigation"
                        )
                        # Try observation navigation first - might find assembler or chest
                        obs_nav_action = self._observation_driven_navigation(state, obs)
                        if obs_nav_action:
                            return obs_nav_action

                        # Assembler not visible - try blind nav toward assembler_area_position
                        # This is where we were when we last saw assembler (with high confidence)
                        # Even if current position is wrong, this gives us a DIRECTION to move
                        self._logger.warning(
                            f"  📍 DEBUG: assembler_area_position={state.assembler_area_position}, "
                            f"current_pos=({state.row}, {state.col})"
                        )
                        if state.assembler_area_position:
                            # Use stored position as navigation target
                            target_r, target_c = state.assembler_area_position
                            dr = target_r - state.row
                            dc = target_c - state.col
                            dist = abs(dr) + abs(dc)
                            self._logger.warning(f"  🏠 LOST NAV: dr={dr}, dc={dc}, dist={dist}")

                            if dist > 0:
                                # Navigate toward stored position using alternating axes
                                prefer_vertical = state.step_count % 2 == 0
                                if prefer_vertical and dr != 0:
                                    direction = "south" if dr > 0 else "north"
                                elif not prefer_vertical and dc != 0:
                                    direction = "east" if dc > 0 else "west"
                                elif dr != 0:
                                    direction = "south" if dr > 0 else "north"
                                else:
                                    direction = "east" if dc > 0 else "west"

                                self._logger.warning(
                                    f"  🏠 LOST NAV: Moving {direction} toward assembler_area_position "
                                    f"{state.assembler_area_position} (believed dist={dist})"
                                )
                                return self._make_move(state, obs, direction, f"lost_nav_to_assembler_area_dist_{dist}")

                        # Last resort - use systematic search
                        self._logger.warning("  🔍 Assembler not visible, using systematic search pattern")
                        return self._systematic_search_pattern(state, obs, "searching_for_assembler_lost")

                    # If adjacent to assembler (distance 1), MOVE INTO IT to trigger crafting!
                    if manhattan_dist == 1:
                        if dr == -1:
                            direction = "north"
                        elif dr == 1:
                            direction = "south"
                        elif dc == -1:
                            direction = "west"
                        else:
                            direction = "east"
                        self._logger.info(
                            f"  🎯 BLIND NAV: ADJACENT to assembler at ({assembler_r}, {assembler_c}), "
                            f"moving {direction} INTO it to craft!"
                        )
                        return self._make_move(state, obs, direction, "blind_nav_craft_at_assembler")

                    if manhattan_dist == 0:
                        # AT assembler position but can't see it - position must be wrong
                        # Try moving to find the actual assembler
                        self._logger.info(
                            f"  🎯 BLIND NAV: ON assembler position ({assembler_r}, {assembler_c}) "
                            f"but can't see it - moving north to search"
                        )
                        return self._make_move(state, obs, "north", "blind_nav_step_off_assembler")

                    # Navigate toward stored assembler position using alternating axes
                    prefer_vertical = state.step_count % 2 == 0
                    if prefer_vertical and dr != 0:
                        direction = "south" if dr > 0 else "north"
                    elif not prefer_vertical and dc != 0:
                        direction = "east" if dc > 0 else "west"
                    elif dr != 0:
                        direction = "south" if dr > 0 else "north"
                    else:
                        direction = "east" if dc > 0 else "west"

                    self._logger.warning(
                        f"  🎯 BLIND NAV: Navigating {direction} toward assembler "
                        f"at ({assembler_r}, {assembler_c}) (dr={dr}, dc={dc}, dist={manhattan_dist})"
                    )
                    return self._make_move(state, obs, direction, f"blind_nav_to_assembler_dist_{manhattan_dist}")

            # Not in special ASSEMBLE case - use normal observation-driven navigation
            obs_nav_action = self._observation_driven_navigation(state, obs)
            if obs_nav_action:
                return obs_nav_action

            # If observation-driven nav finds nothing useful, check if we need to EXPLORE
            if state.phase == HarvestPhase.GATHER:
                # Check if we have undiscovered resources (no extractors found yet)
                extractor_counts = {
                    "carbon": len(self.map_manager.carbon_extractors),
                    "oxygen": len(self.map_manager.oxygen_extractors),
                    "germanium": len(self.map_manager.germanium_extractors),
                    "silicon": len(self.map_manager.silicon_extractors),
                }
                recipe = state.discovery.heart_recipe or {
                    "carbon": 1,
                    "oxygen": 1,
                    "germanium": 1,
                    "silicon": 1,
                }
                undiscovered_needed = [
                    r
                    for r in ["carbon", "oxygen", "germanium", "silicon"]
                    if extractor_counts[r] == 0 and recipe.get(r, 0) > getattr(state, r, 0)
                ]

                if undiscovered_needed:
                    self._logger.info(
                        f"  🔍 EXPLORATION: Undiscovered resources {undiscovered_needed}, "
                        f"using systematic search instead of random movement"
                    )
                    return self._systematic_search_pattern(state, obs, "exploring_for_extractors")

            # No undiscovered resources or not in GATHER - use random movement
            # Better than falling through to world-coordinate nav with wrong position
            # EXCEPT for RECHARGE phase - let do_recharge handle it!
            if state.phase != HarvestPhase.RECHARGE:
                return self._immediate_observation_move(state, obs, "position_lost_no_visible_targets")

        # POSITION DRIFT CORRECTION: If severe drift detected, force position reset
        # This helps recover from position tracking errors that cause cascading failures
        # NOTE: Don't reset consecutive_failed_moves here - let emergency movement handle it
        if state.nav.consecutive_failed_moves >= RecoveryThresholds.LEVEL_2_STEPS:
            # Clear position drift by forcing triangulation-only position update
            # This discards the potentially wrong dead-reckoning position
            state.nav.cached_path = None
            state.nav.cached_path_target = None
            # Position will be updated by triangulation in next observation processing

        # NAV FAILURE RECOVERY: Smart recovery that uses discovered knowledge
        if state.nav.nav_failure_recovery_active:
            # SMART RECOVERY: In GATHER phase, navigate to discovered extractors instead of random exploration
            if state.phase == HarvestPhase.GATHER:
                smart_action = self._try_smart_gather_recovery(state, obs)
                if smart_action:
                    return smart_action

            # SMART RECOVERY: In ASSEMBLE phase, navigate to assembler instead of random exploration
            elif state.phase == HarvestPhase.ASSEMBLE:
                smart_action = self._try_smart_assemble_recovery(state, obs)
                if smart_action:
                    return smart_action

        # Dispatch to phase-specific handler
        # Execute phase-specific logic
        if state.phase == HarvestPhase.GATHER:
            action, reason = self.do_gather(state, obs)
        elif state.phase == HarvestPhase.ASSEMBLE:
            action, reason = self.do_assemble(state, obs)
        elif state.phase == HarvestPhase.DELIVER:
            action, reason = self.do_deliver(state, obs)
        elif state.phase == HarvestPhase.RECHARGE:
            action, reason = self.do_recharge(state, obs)
        else:
            return "noop", f"Unknown phase: {state.phase}"

        return action, reason

    def _check_extraction_success(self, state: HarvestState, obs: "AgentObservation") -> None:
        """Check if extraction succeeded and record it by comparing inventory snapshots.

        Args:
            state: Current harvest state
            obs: Current observation
        """
        # INTELLIGENT EXTRACTION: Detect if last extraction succeeded
        # Compare current inventory to snapshot from previous step
        if state.discovery.last_inventory_snapshot:
            for resource_type in ["carbon", "oxygen", "germanium", "silicon"]:
                last_amount = state.discovery.last_inventory_snapshot.get(resource_type, 0)
                current_amount = getattr(state, resource_type, 0)

                # Check if we gained resources from extraction
                if current_amount > last_amount:
                    # Extraction succeeded! Reset failure counter for current claim
                    if state.resource_claims:
                        for claim in state.resource_claims.values():
                            if claim.agent_id == state.agent_id:
                                extractor_pos = claim.extractor_position
                                DiscoveryStateManager.clear_extraction_attempts(state.discovery, extractor_pos)
                                self._logger.info(
                                    f"  ✅ EXTRACTED: +{current_amount - last_amount} {resource_type} "
                                    f"from {extractor_pos}"
                                )
                                break

                    # Clear observation-based navigation commitment if we extracted the committed resource
                    if state.committed_obs_target_resource == resource_type:
                        self._logger.info(
                            f"  ✅ COMMITMENT SUCCESS: Extracted {resource_type}, clearing commitment"
                        )
                        state.committed_obs_target_resource = None
                        state.committed_obs_target_steps = 0

        # Update inventory snapshot for next step
        DiscoveryStateManager.update_inventory_snapshot(
            state.discovery,
            {
                "carbon": state.carbon,
                "oxygen": state.oxygen,
                "germanium": state.germanium,
                "silicon": state.silicon,
            },
        )

    def _get_needed_resources(self, state: HarvestState) -> dict[str, bool]:
        """Determine which resources we still need based on recipe.

        Args:
            state: Current harvest state

        Returns:
            Dict mapping resource name to whether it's needed
        """
        # Determine which resources we need (check ALL 4 resources)
        recipe_carbon = state.discovery.heart_recipe.get("carbon", 1) if state.discovery.heart_recipe else 1
        recipe_oxygen = state.discovery.heart_recipe.get("oxygen", 1) if state.discovery.heart_recipe else 1
        recipe_germanium = state.discovery.heart_recipe.get("germanium", 1) if state.discovery.heart_recipe else 1
        recipe_silicon = state.discovery.heart_recipe.get("silicon", 1) if state.discovery.heart_recipe else 1

        return {
            "carbon": state.carbon < recipe_carbon,
            "oxygen": state.oxygen < recipe_oxygen,
            "germanium": state.germanium < recipe_germanium,
            "silicon": state.silicon < recipe_silicon,
        }

    def _has_imbalanced_inventory(self, state: HarvestState, needed_resources: dict[str, bool]) -> bool:
        """Check if we have some but not all resources (imbalanced inventory).

        Args:
            state: Current harvest state
            needed_resources: Dict of which resources are still needed

        Returns:
            True if we have imbalanced inventory (some resources but missing others)
        """
        # Count missing resources and resources we've collected
        missing_resources = [name for name, needed in needed_resources.items() if needed]
        resources_with_inventory = sum(
            [
                state.carbon > 0,
                state.oxygen > 0,
                state.germanium > 0,
                state.silicon > 0,
            ]
        )

        # If we have SOME resources but are MISSING others, we're imbalanced
        return len(missing_resources) > 0 and resources_with_inventory > 0

    def _search_for_missing_resources(
        self, state: HarvestState, obs: "AgentObservation", needed_resources: dict[str, bool]
    ) -> tuple[str, str] | None:
        """Force search when we have imbalanced inventory.

        Args:
            state: Current harvest state
            obs: Current observation
            needed_resources: Dict of which resources are still needed

        Returns:
            Tuple of (action_name, reason) or None if not applicable
        """
        missing_resources = [name for name, needed in needed_resources.items() if needed]
        resources_with_inventory = sum(
            [
                state.carbon > 0,
                state.oxygen > 0,
                state.germanium > 0,
                state.silicon > 0,
            ]
        )

        # If we have SOME resources but are MISSING others, force search for missing
        if missing_resources and resources_with_inventory > 0:
            self._logger.debug(
                f"  🎯 FORCE SEARCH: Have {resources_with_inventory}/4 resources "
                f"(C:{state.carbon} O:{state.oxygen} G:{state.germanium} Si:{state.silicon}), "
                f"missing: {missing_resources}"
            )
            # Clear current claims so we search for new resources
            state.resource_claims.clear()
            # Use systematic search for missing resources
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action_obj = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
                if action_obj:
                    return action_obj.name, f"force_search_for_missing_{','.join(missing_resources)}"
            # Fall through to observation-based movement if pathfinding fails
            action_name, reason = self._immediate_observation_move(
                state, obs, f"force_search_missing_{','.join(missing_resources)}"
            )
            return action_name, reason
        return None

    def _select_target_extractor(
        self, state: HarvestState, needed_resources: dict[str, bool]
    ) -> tuple[list, list[str]]:
        """Pick which extractor to target based on intelligent prioritization.

        Args:
            state: Current harvest state
            needed_resources: Dict of which resources are still needed

        Returns:
            Tuple of (target_extractors, resource_priority)
        """
        # Get recipe requirements
        recipe_carbon = state.discovery.heart_recipe.get("carbon", 1) if state.discovery.heart_recipe else 1
        recipe_oxygen = state.discovery.heart_recipe.get("oxygen", 1) if state.discovery.heart_recipe else 1
        recipe_germanium = state.discovery.heart_recipe.get("germanium", 1) if state.discovery.heart_recipe else 1
        recipe_silicon = state.discovery.heart_recipe.get("silicon", 1) if state.discovery.heart_recipe else 1

        # Calculate deficit for each resource
        resource_deficits = []
        if needed_resources["carbon"]:
            deficit = recipe_carbon - state.carbon
            resource_deficits.append(("carbon", deficit, state.carbon))
        if needed_resources["oxygen"]:
            deficit = recipe_oxygen - state.oxygen
            resource_deficits.append(("oxygen", deficit, state.oxygen))
        if needed_resources["germanium"]:
            deficit = recipe_germanium - state.germanium
            resource_deficits.append(("germanium", deficit, state.germanium))
        if needed_resources["silicon"]:
            deficit = recipe_silicon - state.silicon
            resource_deficits.append(("silicon", deficit, state.silicon))

        # SMART PRIORITY (with exploration awareness):
        # 1. HIGHEST: Resources with 0 discovered extractors - MUST explore first!
        # 2. Resources partially gathered (have >0 but <needed) - finish these
        # 3. Resources we have ZERO of with known extractors - by deficit
        undiscovered_resources = []  # No extractors found yet - need to explore!
        partial_inventory = []  # Have some but not enough - finish these first!
        zero_inventory = []  # Have 0 with known extractors

        # Get extractor counts for each resource type
        extractor_counts = {
            "carbon": len(self.map_manager.carbon_extractors),
            "oxygen": len(self.map_manager.oxygen_extractors),
            "germanium": len(self.map_manager.germanium_extractors),
            "silicon": len(self.map_manager.silicon_extractors),
        }

        for resource_type, deficit, current in resource_deficits:
            has_extractors = extractor_counts.get(resource_type, 0) > 0

            if not has_extractors:
                # NO extractors discovered - MUST explore first!
                undiscovered_resources.append((resource_type, deficit, current))
            elif current > 0:
                # Already started gathering this resource - prioritize finishing it
                partial_inventory.append((resource_type, deficit, current))
            else:
                # Haven't started yet but have extractors
                zero_inventory.append((resource_type, deficit, current))

        # Sort each category:
        # - Undiscovered: smallest deficit first (easier to complete after discovery)
        undiscovered_resources.sort(key=lambda x: x[1])
        # - Partial: smallest deficit first (finish what we started)
        partial_inventory.sort(key=lambda x: x[1])
        # - Zero with known extractors: largest deficit first
        zero_inventory.sort(key=lambda x: x[1], reverse=True)

        # Build final priority: explore for undiscovered first, then partials, then zeros
        resource_priority = (
            [r[0] for r in undiscovered_resources] + [r[0] for r in partial_inventory] + [r[0] for r in zero_inventory]
        )

        if undiscovered_resources:
            self._logger.warning(
                f"  ⚠️  UNDISCOVERED RESOURCES: {[r[0] for r in undiscovered_resources]} - exploration needed!"
            )

        self._logger.debug(
            f"  🎯 RESOURCE PRIORITY: {resource_priority} "
            f"(inventory: C:{state.carbon}/{recipe_carbon} O:{state.oxygen}/{recipe_oxygen} "
            f"G:{state.germanium}/{recipe_germanium} Si:{state.silicon}/{recipe_silicon})"
        )

        # Find unclaimed extractors for ALL needed resource types
        target_extractors = []
        for resource_type in resource_priority:
            unclaimed = self.team_coordinator.get_unclaimed_extractors(state, resource_type)
            for extractor in unclaimed:
                if extractor.resource_type in (resource_type, f"{resource_type}_a"):
                    # INTELLIGENT EXTRACTION: Check if extractor can be revisited
                    if extractor.position in state.discovery.used_extractors:
                        # Check if this extractor is scheduled for revisit and ready
                        if extractor.position in state.discovery.extractors_to_revisit:
                            revisit_info = state.discovery.extractors_to_revisit[extractor.position]
                            if state.step_count >= revisit_info.revisit_after_step:
                                # Ready to revisit! Remove from used list
                                state.discovery.used_extractors.discard(extractor.position)
                                del state.discovery.extractors_to_revisit[extractor.position]
                                self._logger.info(
                                    f"  ♻️  REVISIT: Extractor at {extractor.position} ({resource_type}) "
                                    f"ready after {state.step_count - revisit_info.revisit_after_step + 500} "
                                    f"step cooldown"
                                )
                            else:
                                # Not ready yet - skip for now
                                continue
                        else:
                            # Marked as used but no revisit scheduled - skip permanently
                            continue

                    # Skip if this extractor was recently blocked
                    if extractor.position in state.discovery.blocked_extractors:
                        blocked_step = state.discovery.blocked_extractors[extractor.position]
                        if state.step_count - blocked_step < 100:
                            continue  # Skip recently blocked extractors
                        else:
                            # Unblock after 100 steps
                            DiscoveryStateManager.unblock_extractor(state.discovery, extractor.position)

                    # Don't skip extractors with cooldown!
                    # On machina_1, all extractors show cooldown=255 (likely initialization issue)
                    if extractor.cooldown_remaining > 100:
                        self._logger.debug(
                            f"  ⚠️  Extractor at {extractor.position} shows high "
                            f"cooldown={extractor.cooldown_remaining}, will try anyway"
                        )

                    target_extractors.append(extractor)

        return target_extractors, resource_priority

    def _navigate_to_extractor(self, state: HarvestState, obs: "AgentObservation", my_claim) -> tuple[str, str]:
        """Navigate to a claimed extractor.

        Args:
            state: Current harvest state
            obs: Current observation
            my_claim: The resource claim object

        Returns:
            Tuple of (action_name, reason)
        """
        extractor_pos = my_claim.extractor_position
        current_pos = (state.row, state.col)

        # Calculate Manhattan distance to extractor
        distance = abs(current_pos[0] - extractor_pos[0]) + abs(current_pos[1] - extractor_pos[1])

        if distance == 0:
            # We're ON the extractor - handled by _handle_extraction_at_position
            return self._handle_extraction_at_position(state, obs, extractor_pos, my_claim.resource_type)
        elif distance == 1:
            # We're ADJACENT to the extractor - MOVE INTO it to extract
            action = move_into_cell(state, extractor_pos)
            state.using_object_this_step = True  # Prevent position update
            return (
                action.name,
                f"moving_into_extractor_{extractor_pos}_to_extract_{my_claim.resource_type}",
            )
        else:
            # Navigate ADJACENT to the extractor
            action_obj = self.pathfinding_manager.navigate_to_position(state, extractor_pos, reach_adjacent=True, obs=obs)
            if action_obj:
                action_name = action_obj.name
                # Check for teammate collision
                target_pos = self._get_target_pos(current_pos, action_name)
                if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                    # Try alternative direction
                    alt_action = self._get_alternative_direction(state, extractor_pos, action_name)
                    if alt_action:
                        return (
                            alt_action,
                            "navigate_to_claimed_extractor_avoiding_teammate",
                        )
                # Navigation succeeding - reset failure counter
                state.nav.current_claim_nav_failures = 0
                state.nav.last_claim_position = extractor_pos
                return action_name, f"navigate_to_claimed_extractor_{extractor_pos}"
            else:
                # Path blocked - TRY OBSERVATION-BASED NAVIGATION FIRST!
                self._logger.warning(f"  🔍 PATHFINDING FAILED to {extractor_pos}: trying observation-based navigation")

                # Try to find this type of extractor in the current observation
                obs_action, obs_reason = self._immediate_observation_move(
                    state, obs, f"obs_search_for_{my_claim.resource_type}_extractor"
                )
                if obs_action and obs_action != "noop":
                    # Found a valid move using observation - use it instead of giving up
                    self._logger.info(f"  ✅ OBS NAV: {obs_reason}")
                    return obs_action, obs_reason

                # Path blocked - track failures for THIS specific claim
                import logging

                logger = logging.getLogger("HarvestPolicy")
                logger.info(
                    f"  ⚠️  PATH BLOCKED to {extractor_pos} from {current_pos}, "
                    f"distance={abs(extractor_pos[0] - current_pos[0]) + abs(extractor_pos[1] - current_pos[1])}"
                )

                if state.nav.last_claim_position != extractor_pos:
                    # New claim - reset counter
                    state.nav.current_claim_nav_failures = 0
                    state.nav.last_claim_position = extractor_pos

                state.nav.current_claim_nav_failures += 1

                # Only release claim after consecutive failures
                if state.nav.current_claim_nav_failures >= RecoveryThresholds.FAILED_MOVES_CONCERN:
                    # Multiple failures - release claim and mark blocked
                    failure_count = state.nav.current_claim_nav_failures
                    if extractor_pos in state.resource_claims:
                        del state.resource_claims[extractor_pos]

                    # Track how many times this extractor has been blocked
                    block_count = state.discovery.extractor_block_count.get(extractor_pos, 0) + 1
                    state.discovery.extractor_block_count[extractor_pos] = block_count

                    if block_count >= 3:
                        # Extractor has been blocked 3+ times - permanently mark as inaccessible
                        DiscoveryStateManager.mark_extractor_used(state.discovery, extractor_pos)
                        self._logger.warning(
                            f"  🚫 PERMANENTLY BLOCKED: Extractor at {extractor_pos} blocked {block_count} times, "
                            f"marking as permanently inaccessible"
                        )
                    else:
                        # Temporarily block (will unblock after 100 steps)
                        DiscoveryStateManager.mark_extractor_blocked(state.discovery, extractor_pos, state.step_count)
                        self._logger.warning(
                            f"  ⏸️  TEMP BLOCKED: Extractor at {extractor_pos} blocked (attempt {block_count}/3)"
                        )

                    state.nav.current_claim_nav_failures = 0
                    state.nav.last_claim_position = None
                    # Don't sit still - move using observation
                    action_name, reason = self._immediate_observation_move(
                        state, obs, f"released_claim_after_{failure_count}_failures"
                    )
                    return action_name, reason
                else:
                    # Pathfinding failed - don't sit still, move using observation
                    action_name, reason = self._immediate_observation_move(
                        state, obs, f"claimed_extractor_path_blocked_{state.nav.current_claim_nav_failures}"
                    )
                    return action_name, reason

    def _handle_extraction_at_position(
        self, state: HarvestState, obs: "AgentObservation", extractor_pos: tuple[int, int], resource_type: str
    ) -> tuple[str, str]:
        """Handle being at or near an extractor position.

        Args:
            state: Current harvest state
            obs: Current observation
            extractor_pos: Position of the extractor
            resource_type: Type of resource being extracted

        Returns:
            Tuple of (action_name, reason)
        """
        # We're ON the extractor - NOOP to continue extraction cycle
        # INTELLIGENT EXTRACTION: Track attempts to detect exhausted extractors
        attempts = state.discovery.extraction_attempts.get(extractor_pos, 0)

        # IMPROVED: Be more patient with extractors - they have cooldowns between uses
        if attempts >= 20:
            # Extractor has long cooldown or is temporarily exhausted
            # Schedule for revisit after 500 steps instead of marking permanently used
            resource_type_clean = resource_type.replace("_a", "")
            revisit_step = state.step_count + 500
            DiscoveryStateManager.add_extractor_to_revisit(
                state.discovery,
                extractor_pos,
                ExtractorRevisit(
                    position=extractor_pos,
                    resource_type=resource_type_clean,
                    revisit_after_step=revisit_step,
                ),
            )
            DiscoveryStateManager.mark_extractor_used(state.discovery, extractor_pos)
            if extractor_pos in state.resource_claims:
                del state.resource_claims[extractor_pos]
            DiscoveryStateManager.clear_extraction_attempts(state.discovery, extractor_pos)
            self._logger.warning(
                f"  ⏰ COOLDOWN: Extractor at {extractor_pos} ({resource_type_clean}) has long cooldown, "
                f"scheduled for revisit in 500 steps (step {revisit_step})"
            )
            return "noop", f"released_exhausted_extractor_{extractor_pos}"

        # Increment attempt counter (will be reset on successful extraction)
        DiscoveryStateManager.record_extraction_attempt(state.discovery, extractor_pos)

        return (
            "noop",
            f"extracting_{resource_type}_from_{extractor_pos}_attempt_{attempts + 1}",
        )

    def do_gather(self, state: HarvestState, obs: "AgentObservation") -> tuple[str, str]:
        """Execute GATHER phase: collect all resources (carbon, oxygen, germanium, silicon) from extractors.

        Strategy:
        1. Check if we have unclaimed extractors for needed resources
        2. Claim the closest unclaimed extractor for the highest priority needed resource
        3. Navigate ADJACENT to claimed extractor
        4. Use NOOP while adjacent to extract resource
        5. Coordinate with teammates to avoid claiming same extractor

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason)
        """
        # Step 1: Check extraction success and update inventory snapshot
        self._check_extraction_success(state, obs)

        # Step 2: Determine what resources we still need
        needed_resources = self._get_needed_resources(state)

        # Step 3: Handle imbalanced inventory (have some but not all resources)
        if self._has_imbalanced_inventory(state, needed_resources):
            result = self._search_for_missing_resources(state, obs, needed_resources)
            if result:
                return result

        # Get recipe requirements for later use
        recipe_carbon = state.discovery.heart_recipe.get("carbon", 1) if state.discovery.heart_recipe else 1
        recipe_oxygen = state.discovery.heart_recipe.get("oxygen", 1) if state.discovery.heart_recipe else 1
        recipe_germanium = state.discovery.heart_recipe.get("germanium", 1) if state.discovery.heart_recipe else 1
        recipe_silicon = state.discovery.heart_recipe.get("silicon", 1) if state.discovery.heart_recipe else 1

        # Check if ALL resources are collected
        if not any(needed_resources.values()):
            # Should have already transitioned to ASSEMBLE phase
            self._logger.warning(
                f"  🎉 ALL RESOURCES GATHERED! C:{state.carbon}/{recipe_carbon} O:{state.oxygen}/{recipe_oxygen} "
                f"G:{state.germanium}/{recipe_germanium} Si:{state.silicon}/{recipe_silicon} - "
                f"Should transition to ASSEMBLE!"
            )
            return "noop", "gather_complete_but_phase_not_updated"

        # OBSERVATION-BASED EXTRACTION: If position confidence is very low, can't use world coordinates
        # Switch to observation-based navigation for extractors we can SEE
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.20:  # Very low confidence - world coordinates unreliable
            obs_center = 5  # Agent is always at (5,5) in 11×11 observation
            visible_extractors, _, _, _ = self._find_visible_objects(state, obs)

            # Check each visible extractor for needed resources
            for resource, obs_pos in visible_extractors.items():
                if needed_resources.get(resource, False):
                    obs_row, obs_col = obs_pos
                    distance = abs(obs_row - obs_center) + abs(obs_col - obs_center)

                    if distance == 1:
                        # Adjacent to extractor - extract using NOOP!
                        self._logger.info(
                            f"  👁️  OBS EXTRACTION: {resource} extractor adjacent at obs{obs_pos}, "
                            f"using NOOP (belief_conf={belief_conf:.2f})"
                        )
                        return "noop", f"obs_extract_{resource}"
                    elif distance <= 5:
                        # Extractor visible but not adjacent - navigate toward it using observation
                        result = self._navigate_toward_visible_object(state, obs, obs_pos, f"{resource}_extractor")
                        if result:
                            action_name, reason = result
                            self._logger.info(
                                f"  👁️  OBS NAVIGATION: Moving toward {resource} extractor at obs{obs_pos} "
                                f"(belief_conf={belief_conf:.2f})"
                            )
                            return action_name, reason

        # ASSEMBLER TETHERING: If we've discovered extractors for all resources and haven't seen
        # assembler in a while, navigate back toward assembler area to prevent wandering too far.
        resources_complete = sum([not needed_resources[k] for k in needed_resources])
        total_gathered = state.carbon + state.oxygen + state.germanium + state.silicon
        total_needed = recipe_carbon + recipe_oxygen + recipe_germanium + recipe_silicon
        gathering_progress = total_gathered / max(1, total_needed)

        # Check if we have extractors discovered for all needed resources
        # This indicates exploration is "done" and we should stay near assembler
        extractor_counts = {
            "carbon": len(self.map_manager.carbon_extractors),
            "oxygen": len(self.map_manager.oxygen_extractors),
            "germanium": len(self.map_manager.germanium_extractors),
            "silicon": len(self.map_manager.silicon_extractors),
        }
        have_all_extractors_discovered = all(
            extractor_counts.get(r, 0) > 0 for r, needed in needed_resources.items() if needed
        )

        # Check if we have a claim we're working on (resource_claims is keyed by position)
        my_claim = None
        for claim in state.resource_claims.values():
            if claim.agent_id == state.agent_id:
                my_claim = claim
                break

        # Check if we should return to assembler area
        # Tether when:
        # 1. We've seen assembler before AND haven't seen it in a while
        # 2. Either: we have all extractors discovered (exploration done) OR substantial progress
        # 3. Not currently working on extracting
        steps_since_assembler = state.step_count - state.last_assembler_seen_step
        should_return_to_assembler = (
            state.last_assembler_seen_step > 0  # We've seen assembler at least once
            and steps_since_assembler > 150  # Haven't seen it in a while (reduced from 250)
            and (
                have_all_extractors_discovered  # Exploration done - stay near assembler
                or resources_complete >= 2  # Have 2+ resource types complete
                or gathering_progress > 0.4  # Have 40%+ of resources
            )
            and my_claim is None  # Not currently extracting
        )

        if should_return_to_assembler:
            belief_conf = state.belief.position.confidence if state.belief else 0.0
            self._logger.warning(
                f"  🏠 TETHERING: Haven't seen assembler in {steps_since_assembler} steps, "
                f"progress={gathering_progress:.1%}, returning toward assembler area"
            )

            # First, check if assembler is visible in observation (most reliable)
            obs_assembler = self._find_assembler_obs_relative(obs)
            if obs_assembler:
                # Assembler is visible - update tracking and navigate toward it
                state.last_assembler_seen_step = state.step_count
                obs_col, obs_row = obs_assembler
                obs_hr = self.station_finder._obs_hr
                obs_wr = self.station_finder._obs_wr
                dr = obs_row - obs_hr
                dc = obs_col - obs_wr
                dist = abs(dr) + abs(dc)

                if dist > 1:
                    # Navigate toward assembler using observation
                    if abs(dr) >= abs(dc):
                        direction = "north" if dr < 0 else "south"
                    else:
                        direction = "west" if dc < 0 else "east"
                    return self._make_move(state, obs, direction, f"tether_nav_to_visible_assembler_dist_{dist}")

            # Assembler not visible - try to navigate toward stored position
            assembler_pos = state.discovery.stations.assembler
            if assembler_pos and belief_conf >= 0.15:
                # Use pathfinding if confidence is reasonable
                action_obj = self.pathfinding_manager.navigate_to_position(state, assembler_pos, reach_adjacent=True, obs=obs)
                if action_obj:
                    return action_obj.name, f"tether_pathfind_to_assembler_{steps_since_assembler}_steps_away"

            # If pathfinding failed or confidence too low, try observation-driven navigation
            # which will move toward any visible landmarks (chest is usually near assembler)
            obs_nav = self._observation_driven_navigation(state, obs)
            if obs_nav:
                return obs_nav

            # Last resort: navigate toward assembler_area_position (where we were when we last saw it)
            if state.assembler_area_position and belief_conf >= 0.10:
                dr = state.assembler_area_position[0] - state.row
                dc = state.assembler_area_position[1] - state.col
                if abs(dr) > 0 or abs(dc) > 0:
                    if abs(dr) >= abs(dc):
                        direction = "north" if dr < 0 else "south"
                    else:
                        direction = "west" if dc < 0 else "east"
                    return self._make_move(
                        state, obs, direction, f"tether_blind_nav_to_assembler_area_conf_{belief_conf:.2f}"
                    )

        # STUCK DETECTION: If agent has 3/4 resources but missing one for extended period, force exploration
        # Don't trigger if agent is actively working on a partial resource (e.g., Si:15/30)
        if resources_complete >= 3:
            # Check if agent has a valid claim for the incomplete resource
            has_valid_claim_for_partial = False
            missing_resource = next((k for k, v in needed_resources.items() if v), None)

            # Check if agent has a claim on an extractor for the missing resource
            if missing_resource:
                for claim in state.resource_claims.values():
                    if claim.agent_id == state.agent_id:
                        claimed_resource = claim.resource_type.replace("_a", "")
                        if claimed_resource == missing_resource:
                            has_valid_claim_for_partial = True
                            break

            if state.partial_resources_since_step == 0:
                state.partial_resources_since_step = state.step_count
            elif state.step_count - state.partial_resources_since_step > 100 and not has_valid_claim_for_partial:
                # Only trigger if NO valid claim (agent isn't actively extracting) AND 100+ steps
                steps_stuck = state.step_count - state.partial_resources_since_step
                self._logger.warning(
                    f"  ⚠️ STUCK: Have 3/4 resources for {steps_stuck} steps without active claim! "
                    f"Forcing exploration for 100 steps."
                )
                state.resource_claims.clear()  # Release all claims
                state.exploration_forced_until_step = state.step_count + 100  # Force exploration
                state.waiting_for_extractors_since = None  # Stop waiting
                state.partial_resources_since_step = state.step_count  # Reset to avoid spamming
            elif has_valid_claim_for_partial:
                # Agent is actively working on completing the partial resource - reset timer
                state.partial_resources_since_step = state.step_count
        else:
            state.partial_resources_since_step = 0  # Reset when making progress

        # Step 4: Select target extractor based on intelligent prioritization
        target_extractors, resource_priority = self._select_target_extractor(state, needed_resources)

        # Step 5: Navigate to claimed extractor if we have one
        my_claim = None
        for claim in state.resource_claims.values():
            if claim.agent_id == state.agent_id:
                my_claim = claim
                break

        # Release claim if we no longer need that resource type
        if my_claim:
            # Check if we still need this resource
            claimed_resource = my_claim.resource_type.replace("_a", "")  # Remove suffix
            current_amount = getattr(state, claimed_resource, 0)
            needed_amount = state.discovery.heart_recipe.get(claimed_resource, 1) if state.discovery.heart_recipe else 1

            if current_amount >= needed_amount:
                # MULTI-AGENT COORDINATION: Release claim so teammates can use this extractor
                if my_claim.extractor_position in state.resource_claims:
                    del state.resource_claims[my_claim.extractor_position]
                self._logger.info(
                    f"  🤝 RELEASED: Extractor at {my_claim.extractor_position} ({claimed_resource}) "
                    f"- have {current_amount}/{needed_amount}, letting teammates use it"
                )
                my_claim = None

        # Step 6: Navigate to extractor or handle extraction
        if my_claim:
            return self._navigate_to_extractor(state, obs, my_claim)

        # No current claim - use intelligent selector to find best extractor
        if target_extractors:
            current_pos = (state.row, state.col)

            # INTELLIGENT SELECTION: Consider scarcity, cooldowns, routing, priority
            closest = self._select_intelligent_extractor(state, target_extractors, resource_priority)

            if closest is None:
                # Intelligent selector returned None - either wait or explore
                # This happens when all extractors are on cooldown or should wait for scarce resource
                # The exploration logic below will handle this
                pass  # Fall through to exploration logic
            else:
                # We have a valid extractor - claim and navigate to it
                distance = abs(closest.position[0] - current_pos[0]) + abs(closest.position[1] - current_pos[1])
                # Account for pathfinding detours around obstacles + extraction time
                # Manhattan distance underestimates actual path length by ~30-50%
                estimated_steps = int(distance * 1.5) + 5  # 1.5x distance + 5 step buffer

                # Claim the extractor
                if self.team_coordinator.claim_extractor(
                    state, closest.position, closest.resource_type, estimated_steps
                ):
                    # New claim - reset navigation failure counter
                    state.nav.current_claim_nav_failures = 0
                    state.nav.last_claim_position = closest.position

                    # Check if we're already ADJACENT to the extractor we just claimed
                    distance = abs(current_pos[0] - closest.position[0]) + abs(current_pos[1] - closest.position[1])
                    if distance <= 1:
                        # Already adjacent - use it immediately!
                        return (
                            "noop",
                            f"extracting_{closest.resource_type}_from_{closest.position}",
                        )

                    # Navigate ADJACENT to the claimed extractor (agents use extractors from adjacent cells)
                    action_obj = self.pathfinding_manager.navigate_to_position(
                        state, closest.position, reach_adjacent=True
                    )
                    if action_obj:
                        return (
                            action_obj.name,
                            f"claimed_and_navigating_to_{closest.resource_type}",
                        )
                    else:
                        # Pathfinding failed - don't sit still, move using observation
                        action_name, reason = self._immediate_observation_move(state, obs, "claimed_but_path_blocked")
                        return action_name, reason
                else:
                    # Claim failed (someone else claimed it)
                    return "noop", "claim_failed_extractor_taken"

        # No unclaimed extractors available - check if exploration is necessary

        # Check if we have discovered ENOUGH extractors for all needed resource types
        # Don't explore if we have multiple extractors per resource (some will free up soon)
        need_to_explore = False

        # Check all resources
        resources_needing_exploration = []
        for resource_type in resource_priority:
            # Count discovered extractors (from map_manager)
            extractor_count = 0
            if resource_type == "carbon":
                extractor_count = len(self.map_manager.carbon_extractors)
            elif resource_type == "oxygen":
                extractor_count = len(self.map_manager.oxygen_extractors)
            elif resource_type == "germanium":
                extractor_count = len(self.map_manager.germanium_extractors)
            elif resource_type == "silicon":
                extractor_count = len(self.map_manager.silicon_extractors)

            # Need to explore if we have 0-1 extractors for a needed resource
            # (With only 1, if it's claimed we have no alternatives)
            if extractor_count <= 1:
                resources_needing_exploration.append(f"{resource_type}({extractor_count})")
                need_to_explore = True
                # DON'T break - check ALL resources!

        if resources_needing_exploration:
            self._logger.debug(f"  🔍 EXPLORATION NEEDED: {resources_needing_exploration}")

        # COOLDOWN CHECK: If we recently forced exploration, don't allow waiting yet
        # This prevents the agent from immediately returning to wait state after timeout
        if state.exploration_forced_until_step > 0 and state.step_count < state.exploration_forced_until_step:
            need_to_explore = True  # Still in cooldown - must explore
            remaining = state.exploration_forced_until_step - state.step_count
            self._logger.debug(f"  COOLDOWN: Forced exploration active ({remaining} steps remaining)")

        # If we have multiple extractors for all needed resources, wait instead of exploring
        if not need_to_explore:
            # Track how long we've been waiting
            if state.waiting_for_extractors_since is None:
                state.waiting_for_extractors_since = state.step_count

            waiting_steps = state.step_count - state.waiting_for_extractors_since

            # TIMEOUT: If we've been waiting for 10+ steps, give up and explore anyway
            # PERFORMANCE: Reduced from 30 to 10 to avoid wasting time in wait loops
            # This prevents infinite waiting loops when extractors never free up
            # Also check if nav is failing (stationary) - if so, don't wait
            is_nav_failing = state.nav.nav_failure_recovery_active or (
                state.nav.last_motion_step > 0 and (state.step_count - state.nav.last_motion_step) >= 10
            )

            if waiting_steps >= 10 or is_nav_failing:
                self._logger.warning(
                    f"  TIMEOUT: Waited {waiting_steps} steps for extractors, forcing exploration for 50 steps"
                )
                state.waiting_for_extractors_since = None  # Reset waiting tracker
                state.exploration_forced_until_step = state.step_count + 50  # Don't allow waiting for next 50 steps
                need_to_explore = True  # Override - force exploration
            else:
                # SAFETY CHECK: If we have breadcrumbs but are far from the last one, try to get back
                # This helps when agent is lost and waiting
                if state.nav.breadcrumbs and len(state.nav.breadcrumbs) > 0:
                    current_pos = (state.row, state.col)
                    last_crumb = state.nav.breadcrumbs[-1]
                    dist_from_last_crumb = abs(current_pos[0] - last_crumb[0]) + abs(current_pos[1] - last_crumb[1])

                    # If we're more than 10 cells from our last known good position, try to return
                    if dist_from_last_crumb > 10:
                        action_obj = self.pathfinding_manager.navigate_to_position(state, last_crumb, obs=obs)
                        if action_obj:
                            self._logger.warning(
                                f"  LOST NAV: Returning to breadcrumb {last_crumb} (dist={dist_from_last_crumb})"
                            )
                            return action_obj.name, "lost_returning_to_last_breadcrumb"

                # Multiple extractors per resource - one will free up soon
                # Try recharging if energy is low, otherwise explore
                if state.energy < 150 and state.discovery.stations.charger:
                    # Navigate to charger to recharge while waiting
                    charger_pos = state.discovery.stations.charger
                    action_obj = self.pathfinding_manager.navigate_to_position(state, charger_pos, obs=obs)
                    if action_obj:
                        return action_obj.name, "recharging_while_waiting_for_extractors"
                    else:
                        # Charger navigation failed - don't sit still
                        action_name, reason = self._immediate_observation_move(
                            state, obs, "charger_blocked_while_waiting"
                        )
                        return action_name, reason

                # Don't just wait - explore while waiting for extractors to free up
                # The agent can always move, so sitting still is lazy coding
                action_name, reason = self._immediate_observation_move(
                    state, obs, f"exploring_while_waiting_step_{waiting_steps}"
                )
                return action_name, reason
        else:
            # If we're exploring, reset the waiting tracker
            state.waiting_for_extractors_since = None

        # When nav failing, use forced direction consistently to avoid oscillation
        if state.nav.nav_failure_recovery_active and state.nav.forced_exploration_direction:
            # Stick with forced direction for at least 10 steps
            steps_in_recovery = state.step_count - state.nav.last_motion_step
            if steps_in_recovery < 10:
                return (
                    state.nav.forced_exploration_direction,
                    "nav_failure_recovery_forced_direction",
                )
            else:
                # After 10 steps, try a new direction
                directions = ["north", "south", "east", "west"]
                try:
                    current_idx = directions.index(state.nav.forced_exploration_direction)
                    state.nav.forced_exploration_direction = directions[(current_idx + 1) % 4]
                except ValueError:
                    state.nav.forced_exploration_direction = directions[0]
                return (
                    state.nav.forced_exploration_direction,
                    "nav_failure_recovery_new_direction",
                )

        # This prevents wasting 30+ steps walking into walls
        if state.nav.consecutive_failed_moves >= 3:
            if state.committed_frontier_target is not None:
                self._logger.warning(
                    f"  ⚠️ ABANDON FRONTIER: Failed {state.nav.consecutive_failed_moves} moves, "
                    f"clearing commitment to {state.committed_frontier_target}"
                )
                state.committed_frontier_target = None
                state.frontier_target_commitment_steps = 0
            if state.committed_exploration_direction is not None:
                self._logger.warning(
                    f"  ⚠️ ABANDON DIRECTION: Failed {state.nav.consecutive_failed_moves} moves, "
                    f"clearing commitment to {state.committed_exploration_direction}"
                )
                state.committed_exploration_direction = None
                state.committed_direction_steps = 0

        # 1. If we have a committed frontier target, continue pursuing it
        if state.committed_frontier_target is not None:
            action = self.pathfinding_manager.navigate_to_position(state, state.committed_frontier_target, obs=obs)
            if action:
                state.frontier_target_commitment_steps += 1
                # Clear commitment after 10 steps or if we reached it (reduced from 20 for faster response)
                current_pos = (state.row, state.col)
                if state.frontier_target_commitment_steps >= 10 or current_pos == state.committed_frontier_target:
                    state.committed_frontier_target = None
                    state.frontier_target_commitment_steps = 0
                return (
                    action.name,
                    f"committed_frontier_step_{state.frontier_target_commitment_steps}",
                )
            else:
                # Path blocked, clear commitment
                state.committed_frontier_target = None
                state.frontier_target_commitment_steps = 0

        # 2. If we have a committed random direction, continue with it
        if state.committed_exploration_direction is not None and state.committed_direction_steps > 0:
            direction = state.committed_exploration_direction
            state.committed_direction_steps -= 1
            return (
                direction,
                f"committed_direction_step_{8 - state.committed_direction_steps}/8",
            )

        # 3. No active commitment - choose a NEW strategy and commit to it
        undiscovered_resources = []
        for resource_name, needed in needed_resources.items():
            if needed:
                extractor_count = len(getattr(self.map_manager, f"{resource_name}_extractors", []))
                if extractor_count == 0:
                    undiscovered_resources.append(resource_name)

        energy_threshold = 70  # Don't explore below this energy level
        if undiscovered_resources and state.energy > energy_threshold:
            self._logger.info(
                f"  🔍 SYSTEMATIC SEARCH: Using expanding spiral to find extractors for {undiscovered_resources}"
            )
            return self._systematic_search_pattern(state, obs, "exploring_for_undiscovered_extractors")
        elif undiscovered_resources:
            # Energy is low - skip exploring for undiscovered and focus on gathering discovered resources
            self._logger.warning(
                f"  ⚠️ LOW ENERGY ({state.energy}): Skipping search for undiscovered resources {undiscovered_resources} "
                f"to focus on gathering discovered resources"
            )

        # Try frontier-based exploration for other cases (when we have known extractors but need alternatives)
        target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
        if target:
            # Commit to this frontier target for multiple steps
            state.committed_frontier_target = target
            state.frontier_target_commitment_steps = 0
            action = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
            if action:
                return action.name, "new_frontier_commitment"

        # 4. No frontier - use directional exploration with dead-end escape
        exploration_direction = self.pathfinding_manager.choose_exploration_direction(
            state, self.map_manager, self.deadend_manager
        )
        if exploration_direction:
            return exploration_direction, "new_direction_commitment"

        # 5. Last resort: try random exploration if we need resources
        # This helps escape dead-ends when pathfinding fails
        if any(needed_resources.values()):
            # Try each direction to find one that works
            directions = ["north", "south", "east", "west"]
            self._rng.shuffle(directions)
            for test_dir in directions:
                # Try this direction - pathfinding will validate if it's passable
                return test_dir, "random_exploration_fallback"

        # 6. Absolute last resort: nothing to do
        return "noop", "no_exploration_options_available"

    def do_assemble(self, state: HarvestState, obs: "AgentObservation") -> tuple[str, str]:
        """Execute ASSEMBLE phase: craft hearts at the assembler.

        Strategy:
        1. Enter craft queue with teammate coordination
        2. Wait for our turn if other teammates are crafting
        3. Navigate to assembler when it's our turn
        4. Use NOOP when adjacent to craft
        5. Communicate via vibe changes (e.g., "carbon_a" while gathering)

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason)
        """
        obs_assembler_pos = self._find_assembler_obs_relative(obs)
        position_confidence = state.belief.position.confidence if state.belief else 0.0

        if obs_assembler_pos is not None and self._has_all_resources(state):
            # Assembler IS visible in observation - use observation-based movement (most reliable)
            obs_col, obs_row = obs_assembler_pos
            obs_hr = self.station_finder._obs_hr
            obs_wr = self.station_finder._obs_wr
            dr = obs_row - obs_hr
            dc = obs_col - obs_wr
            obs_dist = abs(dr) + abs(dc)

            if obs_dist == 0:
                # On the assembler - move off to adjacent
                return self._make_move(state, obs, "north", "obs_assembler_move_off_to_adjacent")
            elif obs_dist == 1:
                # Adjacent to assembler in observation - move INTO it to craft!
                if dr == -1:
                    direction = "north"
                elif dr == 1:
                    direction = "south"
                elif dc == -1:
                    direction = "west"
                else:
                    direction = "east"
                self._logger.info(
                    f"  ✅ OBS VERIFY CRAFT: Assembler visible and adjacent in obs, moving {direction} to craft!"
                )
                return self._make_move(state, obs, direction, "obs_verified_crafting")
            else:
                # Visible but not adjacent - navigate closer using observation
                if abs(dr) >= abs(dc):
                    direction = "north" if dr < 0 else "south"
                else:
                    direction = "west" if dc < 0 else "east"
                return self._make_move(state, obs, direction, f"obs_navigate_to_assembler_dist_{obs_dist}")

        # assembler not visible but we have all resources, SEARCH for it!
        # Don't rely on coordinates - they're unreliable. Use systematic visual search.
        if self._has_all_resources(state):
            self._logger.warning(
                f"  🔍 ASSEMBLE SEARCH: Have all resources but assembler not visible, "
                f"using systematic search (conf={position_confidence:.2f})"
            )
            return self._systematic_search_pattern(state, obs, "searching_for_assembler_with_resources")

        # Check if we're in the craft queue
        in_queue = any(entry.agent_id == state.agent_id for entry in state.craft_queue)

        if not in_queue:
            # Enter the queue - use correct resource check that validates ALL recipe items
            has_all_resources = self._has_all_resources(state)
            self.team_coordinator.enter_craft_queue(state, has_all_resources)

        # Check if it's our turn
        if not self.team_coordinator.is_my_turn_to_craft(state):
            # Wait our turn - maybe explore or stay near assembler
            current_pos = (state.row, state.col)
            assembler_pos = self.station_finder.find_assembler_in_observation(obs, self.tag_names, current_pos)
            if not assembler_pos:
                assembler_pos = state.discovery.stations.assembler

            if assembler_pos:
                # Stay near but not blocking the assembler
                distance = abs(assembler_pos[0] - current_pos[0]) + abs(assembler_pos[1] - current_pos[1])
                if distance > 3:
                    # Move closer to assembler area
                    action_obj = self.pathfinding_manager.navigate_to_position(
                        state, assembler_pos, reach_adjacent=True
                    )
                    if action_obj:
                        return action_obj.name, "waiting_in_queue_moving_closer"
                    else:
                        # Pathfinding failed - don't sit still
                        action_name, reason = self._immediate_observation_move(state, obs, "queue_wait_path_blocked")
                        return action_name, reason

                # Close enough to assembler - explore while waiting
                action_name, reason = self._immediate_observation_move(
                    state, obs, f"queue_wait_exploring_position_{self._get_queue_position(state)}"
                )
                return action_name, reason
            else:
                # Can't find assembler - explore
                target = self.pathfinding_manager.find_exploration_target(
                    state, self.map_manager, self.exploration_manager
                )
                if target:
                    action_obj = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
                    if action_obj:
                        return action_obj.name, "exploring_for_assembler"
                    else:
                        # Exploration pathfinding failed - use immediate observation move
                        action_name, reason = self._immediate_observation_move(
                            state, obs, "queue_wait_exploration_blocked"
                        )
                        return action_name, reason
                # No exploration target - move anyway
                action_name, reason = self._immediate_observation_move(state, obs, "queue_wait_no_assembler")
                return action_name, reason

        # It's our turn - navigate to assembler and craft
        current_pos = (state.row, state.col)

        # First, scan observation for assembler (returns observation-relative position)
        obs_assembler_pos = self._find_assembler_obs_relative(obs)

        if obs_assembler_pos is not None:
            obs_col, obs_row = obs_assembler_pos
            # Calculate relative position from observation center (agent is at center)
            # Observation half-radii are stored in station_finder
            obs_hr = self.station_finder._obs_hr
            obs_wr = self.station_finder._obs_wr
            dr = obs_row - obs_hr  # Row offset from center
            dc = obs_col - obs_wr  # Col offset from center
            obs_dist = abs(dr) + abs(dc)

            self._logger.debug(
                f"  👁️  OBS ASSEMBLER: Found at obs({obs_row}, {obs_col}), relative ({dr}, {dc}), dist={obs_dist}"
            )

            # Update discovered position from observation (correct any drift)
            world_row = state.row + dr
            world_col = state.col + dc
            world_pos = (world_row, world_col)
            stored_pos = state.discovery.stations.assembler
            if stored_pos != world_pos:
                drift = abs(stored_pos[0] - world_row) + abs(stored_pos[1] - world_col) if stored_pos else 0
                if drift > 0:
                    self._logger.info(
                        f"  🔧 CORRECTED: Assembler position {stored_pos} → {world_pos} (drift: {drift} cells)"
                    )
                DiscoveryStateManager.set_station(state.discovery, "assembler", world_pos)

            if obs_dist == 0:
                # Agent is ON the assembler (center of observation)
                # Move off to an adjacent cell so we can interact with it
                self._logger.info("  🔧 ON ASSEMBLER: At obs center, moving off to adjacent cell to craft")
                return self._make_move(state, obs, "north", "obs_moving_off_assembler")

            elif obs_dist == 1:
                # Agent is ADJACENT to assembler - move INTO it to trigger onUse()
                # The Move action handler calls onUse() when you try to enter the cell
                if dr == -1:
                    direction = "north"
                elif dr == 1:
                    direction = "south"
                elif dc == -1:
                    direction = "west"
                else:
                    direction = "east"

                self._logger.info(
                    f"  🔧 OBS CRAFTING: Adjacent to assembler at obs({obs_row}, {obs_col}), "
                    f"moving {direction} to trigger onUse()"
                )
                return self._make_move(state, obs, direction, "obs_crafting_at_assembler")

            else:
                # Not adjacent - navigate toward assembler using observation
                if abs(dr) >= abs(dc):
                    direction = "north" if dr < 0 else "south"
                else:
                    direction = "west" if dc < 0 else "east"
                self._logger.debug(f"  👁️  OBS NAV: Moving {direction} toward assembler (dist={obs_dist})")
                return self._make_move(state, obs, direction, f"obs_navigate_to_assembler_dist_{obs_dist}")

        # Assembler NOT visible in observation - fall back to map-based navigation
        assembler_pos = state.discovery.stations.assembler
        if assembler_pos:
            self._logger.debug(f"  ASSEMBLER: Using stored position {assembler_pos} (not in observation)")

        if assembler_pos:
            # Check distance to assembler using believed positions
            manhattan_dist = abs(current_pos[0] - assembler_pos[0]) + abs(current_pos[1] - assembler_pos[1])
            position_confidence = state.belief.position.confidence if state.belief else 0.0

            if position_confidence < 0.30:
                # Position tracking is too weak to trust coordinates
                # Use observation-driven navigation to search for assembler
                self._logger.warning(
                    f"  🔍 LOW CONFIDENCE CRAFTING: Confidence={position_confidence:.2f} too low to trust "
                    f"stored position {assembler_pos}, using observation-driven search instead"
                )
                action_name, reason = self._immediate_observation_move(state, obs, "obs_search_assembler_low_conf")
                return action_name, reason

            # When assembler is not visible but we have its position, navigate toward it
            # Be more cautious since we can't verify position with observation
            if manhattan_dist <= 2 and position_confidence < 0.5:
                # Close to assembler but low confidence - explore to find it visually
                self._logger.warning(
                    f"  ⚠️ ASSEMBLER CLOSE BUT UNCERTAIN: dist={manhattan_dist}, "
                    f"conf={position_confidence:.2f}, searching"
                )
                action_name, reason = self._immediate_observation_move(state, obs, "search_for_assembler_uncertain")
                return action_name, reason

            # If we're adjacent (distance == 1), try direct move into assembler
            if manhattan_dist == 1 and position_confidence >= 0.30:
                # VIBE COORDINATION: Check if we need teammates with matching vibes
                # Only enforce coordination if we have teammates (don't block solo missions)
                current_vibe = state.current_glyph
                has_teammates = len(state.teammates) > 0

                if current_vibe == "heart_a" and has_teammates:
                    teammates_with_vibe = self.team_coordinator.count_teammates_with_vibe_near(
                        state, assembler_pos, current_vibe, radius=2
                    )
                    total_with_vibe = 1 + teammates_with_vibe  # Self + teammates

                    # For vibe_check mission, we need at least 2 agents with "heart_a" vibe
                    if total_with_vibe < 2:
                        # Start tracking wait time if not already waiting
                        if state.vibe_coordination_wait_start == 0:
                            state.vibe_coordination_wait_start = state.step_count

                        wait_duration = state.step_count - state.vibe_coordination_wait_start

                        # TIMEOUT: If we've waited too long, give up and try crafting alone
                        # Teammates might not be ready, interested, or able to coordinate
                        if wait_duration >= RecoveryThresholds.RECOVERY_EXIT_DURATION:
                            self._logger.warning(
                                f"  ⏰ VIBE COORDINATION TIMEOUT: Waited {wait_duration} steps, "
                                f"proceeding without coordination"
                            )
                            state.vibe_coordination_wait_start = 0  # Reset for next time
                            # Continue to crafting (don't return, fall through to move into assembler)
                        else:
                            # Not enough teammates with matching vibe - wait for them
                            self._logger.info(
                                f"  🤝 VIBE COORDINATION: Waiting for teammates with {current_vibe} vibe "
                                f"(have {total_with_vibe}, need 2+, waited {wait_duration}/20 steps)"
                            )
                            return (
                                "noop",
                                f"waiting_for_vibe_coordination_{total_with_vibe}_of_2",
                            )
                    else:
                        # Success! We have enough teammates
                        self._logger.info(
                            f"  ✅ VIBE COORDINATION: Ready to craft with {total_with_vibe} agents "
                            f"with {current_vibe} vibe"
                        )
                        state.vibe_coordination_wait_start = 0  # Reset for next time

                # The assembler's onUse() is triggered when the agent MOVES INTO the assembler cell.
                # The Move action handler calls onUse() BEFORE the agent enters the cell,
                # so the agent is still "adjacent" when the resources are pooled from surrounding agents.
                dr = assembler_pos[0] - current_pos[0]
                dc = assembler_pos[1] - current_pos[1]

                if dr == -1:
                    direction = "north"
                elif dr == 1:
                    direction = "south"
                elif dc == -1:
                    direction = "west"
                else:
                    direction = "east"

                self._logger.info(
                    f"  🔧 CRAFTING: Adjacent to assembler at {assembler_pos}, moving {direction} to trigger onUse()"
                )
                return self._make_move(state, obs, direction, f"crafting_at_assembler_{assembler_pos}")

            # Not adjacent yet - navigate to become adjacent to assembler
            # Then move INTO it to trigger onUse()
            action_obj = self.pathfinding_manager.navigate_to_position(
                state,
                assembler_pos,
                reach_adjacent=True,  # Navigate ADJACENT first, then move into assembler
            )
            if action_obj:
                action_name = action_obj.name
                # Check for collision
                target_pos = self._get_target_pos(current_pos, action_name)
                if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                    alt_action = self._get_alternative_direction(state, assembler_pos, action_name)
                    if alt_action:
                        return alt_action, "navigate_to_assembler_avoiding_teammate"
                return action_name, f"navigate_to_assembler_{assembler_pos}"
            else:
                self._logger.warning(
                    f"  🚫 PATH BLOCKED: Assembler at {assembler_pos} unreachable, clearing map and moving"
                )

                # Clear map in radius around assembler (corrupted by position drift)
                clear_radius = 5
                cleared_count = 0
                for dr in range(-clear_radius, clear_radius + 1):
                    for dc in range(-clear_radius, clear_radius + 1):
                        check_r, check_c = assembler_pos[0] + dr, assembler_pos[1] + dc
                        if 0 <= check_r < state.map_height and 0 <= check_c < state.map_width:
                            if self.map_manager.grid[check_r][check_c] == MapCellType.WALL:
                                # Reset corrupted walls to FREE so pathfinding can try again
                                self.map_manager.grid[check_r][check_c] = MapCellType.FREE
                                cleared_count += 1

                if cleared_count > 0:
                    self._logger.info(f"  🗺️  Cleared {cleared_count} corrupted cells around assembler")

                # DON'T wait for strategies, DON'T check counters - IMMEDIATELY move using observation
                # The agent can ALWAYS move - sitting still for 30-50 steps is lazy coding
                action_name, reason = self._immediate_observation_move(state, obs, "assembler_path_blocked")
                return action_name, reason
        else:
            # Can't find assembler - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action_obj = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
                if action_obj:
                    return action_obj.name, "exploring_for_assembler"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action_name, reason = self._immediate_observation_move(state, obs, "assembler_exploration_blocked")
                    return action_name, reason
            # No exploration target - move anyway to find assembler
            action_name, reason = self._immediate_observation_move(state, obs, "assembler_not_found")
            return action_name, reason

    def do_deliver(self, state: HarvestState, obs: "AgentObservation") -> tuple[str, str]:
        """Execute DELIVER phase: deposit hearts in the chest.

        Strategy:
        1. Navigate to chest
        2. Use NOOP when adjacent to deposit
        3. Coordinate with teammates to avoid congestion

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason)
        """
        # Find chest in observation or map
        current_pos = (state.row, state.col)

        chest_pos = self.station_finder.find_chest_in_observation(obs, self.tag_names, current_pos)

        if chest_pos:
            # Update discovered position if different (correct drift)
            stored_pos = state.discovery.stations.chest
            if stored_pos and stored_pos != chest_pos:
                distance = abs(stored_pos[0] - chest_pos[0]) + abs(stored_pos[1] - chest_pos[1])
                if distance > 0:
                    self._logger.info(
                        f"  🔧 CORRECTED: Chest position {stored_pos} → {chest_pos} (drift: {distance} cells)"
                    )
                    DiscoveryStateManager.set_station(state.discovery, "chest", chest_pos)
        else:
            # Use stored position if not visible
            chest_pos = state.discovery.stations.chest

        if chest_pos:
            # Calculate distance to chest
            manhattan_dist = abs(current_pos[0] - chest_pos[0]) + abs(current_pos[1] - chest_pos[1])
            is_on_chest = current_pos == chest_pos
            is_adjacent = manhattan_dist == 1

            # Handle chest deposits based on position:
            # - Adjacent: MOVE into chest to trigger deposit protocol
            # - On chest: Use noop for traversable chests
            if is_adjacent:
                # We're adjacent! Try to move directly into chest to trigger deposit protocol
                # The game will intercept this move and handle the deposit
                dr = chest_pos[0] - current_pos[0]
                dc = chest_pos[1] - current_pos[1]

                if dr == -1:
                    return self._make_move(state, obs, "north", f"depositing_at_chest_{chest_pos}")
                elif dr == 1:
                    return self._make_move(state, obs, "south", f"depositing_at_chest_{chest_pos}")
                elif dc == -1:
                    return self._make_move(state, obs, "west", f"depositing_at_chest_{chest_pos}")
                elif dc == 1:
                    return self._make_move(state, obs, "east", f"depositing_at_chest_{chest_pos}")

            if is_on_chest:
                # Already on chest (traversable chest in Training Facility)
                # Count hearts being deposited (before they're cleared from inventory)
                hearts_in_inventory = state.inventory.get("heart", 0)

                # Reset delivery failure counter on success
                state.nav.delivery_path_failures = 0

                # Update hearts counter BEFORE deposit (inventory will be cleared after noop)
                if hearts_in_inventory > 0:
                    state.hearts += hearts_in_inventory
                    self._logger.info(
                        f"  ✅ DELIVERED: {hearts_in_inventory} heart(s)! Total delivered: {state.hearts}"
                    )

                # Deposit from current position
                return "noop", "depositing_hearts_in_chest"
            else:
                # Navigate to chest - try to get ON it, but will settle for adjacent if blocked
                # Pathfinding will handle impassable chests by stopping adjacent
                action_obj = self.pathfinding_manager.navigate_to_position(
                    state,
                    chest_pos,
                    reach_adjacent=False,  # Try to reach chest itself
                )
                if action_obj:
                    action_name = action_obj.name
                    # Check for collision
                    target_pos = self._get_target_pos(current_pos, action_name)
                    if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                        alt_action = self._get_alternative_direction(state, chest_pos, action_name)
                        if alt_action:
                            return alt_action, "navigate_to_chest_avoiding_teammate"
                    return action_name, f"navigate_to_chest_{chest_pos}"
                else:
                    self._logger.warning(f"  🚨 DELIVERY PATH BLOCKED: Chest at {chest_pos} unreachable")

                    # Clear dead-ends in radius around chest to help future pathfinding
                    for dr in range(-10, 11):
                        for dc in range(-10, 11):
                            pos = (chest_pos[0] + dr, chest_pos[1] + dc)
                            state.nav.dead_end_positions.discard(pos)

                    action_name, reason = self._immediate_observation_move(state, obs, "chest_path_blocked")
                    return action_name, reason
        else:
            # Can't find chest - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action_obj = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
                if action_obj:
                    return action_obj.name, "exploring_for_chest"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action_name, reason = self._immediate_observation_move(state, obs, "chest_exploration_blocked")
                    return action_name, reason
            # No exploration target - move anyway to find chest
            action_name, reason = self._immediate_observation_move(state, obs, "chest_not_found")
            return action_name, reason

    def do_recharge(self, state: HarvestState, obs: "AgentObservation") -> tuple[str, str]:
        """Execute RECHARGE phase: restore energy at chargers.

        Strategy:
        1. Navigate to selected charger (chosen in phase_manager)
        2. Use NOOP when adjacent to recharge
        3. Avoid chargers occupied by teammates

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason)
        """
        # Use the selected charger from state (should be set by phase_manager or energy manager)
        current_pos = (state.row, state.col)

        # ALWAYS check observation first to handle position drift
        # If charger visible in current observation, use that position (most accurate)
        # Otherwise fall back to stored target or discovered chargers
        charger_pos: tuple[int, int] | None = None
        charger_pos = self.station_finder.find_charger_in_observation(obs, self.tag_names, current_pos)

        if charger_pos:
            # Found charger in observation - use it and update target
            if state.current_recharge_target and state.current_recharge_target != charger_pos:
                distance = abs(state.current_recharge_target[0] - charger_pos[0]) + abs(
                    state.current_recharge_target[1] - charger_pos[1]
                )
                old_pos = state.current_recharge_target
                self._logger.info(f"  🔧 CORRECTED: Charger {old_pos} → {charger_pos} (drift: {distance})")
            state.current_recharge_target = charger_pos
        elif state.current_recharge_target:
            # Not visible but we have a stored target - use it
            charger_pos = state.current_recharge_target
        elif state.discovery.discovered_chargers:
            # No target set - pick closest discovered charger
            chargers = list(state.discovery.discovered_chargers)
            chargers.sort(key=lambda c: abs(c[0] - current_pos[0]) + abs(c[1] - current_pos[1]))
            charger_pos = chargers[0]
            state.current_recharge_target = charger_pos

        if charger_pos:
            # Check observation to see if we're ACTUALLY on/near a charger
            # When position is lost (belief_conf=0.00), current_pos is wrong, so we can't rely on it
            # Instead, check if charger is visible in observation at agent's position or adjacent
            obs_center = 5  # Agent is always at (5,5) in 11×11 observation
            charger_at_or_near_agent_in_obs = False

            if obs.tokens:
                for tok in obs.tokens:
                    if tok.feature.name == "tag":
                        tag_name = self.tag_names.get(tok.value, "").lower()
                        if "charger" in tag_name:
                            obs_row, obs_col = tok.location
                            # Check if charger is at agent position or adjacent (distance ≤ 1)
                            distance = abs(obs_row - obs_center) + abs(obs_col - obs_center)
                            if distance <= 1:
                                charger_at_or_near_agent_in_obs = True
                                break

            if charger_at_or_near_agent_in_obs:
                # Charger visible at/near agent in observation - STAY PUT to recharge!
                self._logger.debug("  🔋 RECHARGE: Charger visible in observation, using NOOP to recharge")
                return "noop", "recharging_at_charger_obs"
            # Check if we're adjacent to charger (using potentially incorrect position estimate)
            elif self.station_finder.is_adjacent_to_station(current_pos, charger_pos):
                # Use NOOP when adjacent to recharge
                # The charger interaction happens automatically when adjacent
                return "noop", "recharging_at_charger"
            else:
                # Navigate to charger
                action_obj = self.pathfinding_manager.navigate_to_position(state, charger_pos, reach_adjacent=True, obs=obs)
                if action_obj:
                    action_name = action_obj.name
                    # Check for collision
                    target_pos = self._get_target_pos(current_pos, action_name)
                    if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                        alt_action = self._get_alternative_direction(state, charger_pos, action_name)
                        if alt_action:
                            return alt_action, "navigate_to_charger_avoiding_teammate"
                    return action_name, f"navigate_to_charger_{charger_pos}"
                else:
                    # Path blocked - try different charger next time and move now
                    state.current_recharge_target = None
                    # Don't sit still - move using observation
                    action_name, reason = self._immediate_observation_move(state, obs, "charger_path_blocked")
                    return action_name, reason
        else:
            # Can't find charger - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action_obj = self.pathfinding_manager.navigate_to_position(state, target, obs=obs)
                if action_obj:
                    return action_obj.name, "exploring_for_charger"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action_name, reason = self._immediate_observation_move(state, obs, "charger_exploration_blocked")
                    return action_name, reason
            # No exploration target - move anyway to find charger
            action_name, reason = self._immediate_observation_move(state, obs, "charger_not_found")
            return action_name, reason

    # Smart Recovery Methods

    def _try_smart_gather_recovery(self, state: HarvestState, obs: "AgentObservation") -> Optional[tuple[str, str]]:
        """Smart recovery for GATHER phase: navigate to discovered extractors.

        When stuck in nav recovery during GATHER phase, use our knowledge of
        discovered extractors to navigate directly to them instead of random exploration.

        Args:
            state: Current harvest state

        Returns:
            Tuple of (action_name, reason) or None if no smart recovery possible
        """
        # DON'T USE SMART RECOVERY when belief confidence is too low
        # Position estimate is unreliable, so navigation will fail
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.3:
            self._logger.debug(f"  🧠 SMART GATHER RECOVERY: Skipping - belief_conf={belief_conf:.2f} too low")
            return None  # Let agent explore and re-localize

        # If agent has been stuck in recovery for 20+ steps with high confidence,
        # pathfinding-based recovery is FAILING (blocked path, wrong position, etc.)
        # Fall back to observation-based movement immediately
        if state.nav.nav_failure_recovery_active:
            recovery_duration = state.step_count - state.nav.nav_failure_recovery_start_step
            if recovery_duration >= 20:
                self._logger.warning(
                    f"  🧠 SMART RECOVERY: Stuck for {recovery_duration} steps despite high confidence, "
                    "using observation-based movement"
                )
                return self._immediate_observation_move(state, obs, f"smart_recovery_stuck_{recovery_duration}s")

        current_pos = (state.row, state.col)

        # Check what resources we still need
        recipe = state.discovery.heart_recipe or {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}
        needed_resources = []
        if state.carbon < recipe.get("carbon", 1):
            needed_resources.append("carbon")
        if state.oxygen < recipe.get("oxygen", 1):
            needed_resources.append("oxygen")
        if state.germanium < recipe.get("germanium", 1):
            needed_resources.append("germanium")
        if state.silicon < recipe.get("silicon", 1):
            needed_resources.append("silicon")

        if not needed_resources:
            return None  # All resources collected, let generic recovery handle

        # Find discovered extractors for needed resources
        candidate_extractors = []

        for resource in needed_resources:
            extractors = []
            if resource == "carbon":
                extractors = list(self.map_manager.carbon_extractors)
            elif resource == "oxygen":
                extractors = list(self.map_manager.oxygen_extractors)
            elif resource == "germanium":
                extractors = list(self.map_manager.germanium_extractors)
            elif resource == "silicon":
                extractors = list(self.map_manager.silicon_extractors)

            for pos in extractors:
                # Skip used/blocked extractors
                if pos in state.discovery.used_extractors:
                    continue
                if pos in state.discovery.blocked_extractors:
                    blocked_step = state.discovery.blocked_extractors[pos]
                    if state.step_count - blocked_step < 100:
                        continue

                distance = abs(current_pos[0] - pos[0]) + abs(current_pos[1] - pos[1])
                candidate_extractors.append((pos, resource, distance))

        if not candidate_extractors:
            return None  # No discovered extractors available

        # Sort by distance and pick closest
        candidate_extractors.sort(key=lambda x: x[2])
        target_pos, resource_type, distance = candidate_extractors[0]

        self._logger.info(
            f"  🧠 SMART RECOVERY: Navigating to {resource_type} extractor at {target_pos} "
            f"(distance={distance}, {len(candidate_extractors)} candidates)"
        )

        # Navigate to extractor (reach adjacent since you can't walk on extractors)
        action = self.pathfinding_manager.navigate_to_position(state, target_pos, reach_adjacent=True, obs=obs)
        if action:
            # DON'T end recovery yet - let the agent actually move first
            # Recovery will end naturally when agent makes progress
            return action.name, f"smart_recovery_to_{resource_type}_at_{target_pos}"

        # Navigation failed - try next closest extractor
        if len(candidate_extractors) > 1:
            for pos, resource_type, _ in candidate_extractors[1:4]:  # Try up to 3 more
                action = self.pathfinding_manager.navigate_to_position(state, pos, reach_adjacent=True, obs=obs)
                if action:
                    self._logger.info(f"  🧠 SMART RECOVERY: Alternative path to {resource_type} at {pos}")
                    return action.name, f"smart_recovery_alt_to_{resource_type}_at_{pos}"

        self._logger.warning("  🧠 SMART RECOVERY: All pathfinding failed, trying observation-driven nav")
        obs_action = self._observation_driven_navigation(state, obs)
        if obs_action:
            return obs_action

        # No extractors visible - use random movement to explore
        self._logger.warning("  🧠 SMART RECOVERY: No extractors visible, using random movement")
        return self._immediate_observation_move(state, obs, "smart_gather_recovery_no_visible_extractors")

    def _try_smart_assemble_recovery(self, state: HarvestState, obs: "AgentObservation") -> Optional[tuple[str, str]]:
        """Smart recovery for ASSEMBLE phase: navigate to assembler.

        When stuck in nav recovery during ASSEMBLE phase, use our knowledge of
        discovered assembler to navigate directly there.

        Args:
            state: Current harvest state
            obs: Current observation

        Returns:
            Tuple of (action_name, reason) or None if no smart recovery possible
        """
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.3:
            self._logger.debug(f"  🧠 SMART ASSEMBLE RECOVERY: Skipping - belief_conf={belief_conf:.2f} too low")
            return None  # Let agent explore and re-localize

        if state.nav.nav_failure_recovery_active:
            recovery_duration = state.step_count - state.nav.nav_failure_recovery_start_step
            if recovery_duration >= 20:
                self._logger.warning(
                    f"  🧠 SMART ASSEMBLE RECOVERY: Stuck for {recovery_duration} steps despite high confidence, "
                    "using observation-based movement"
                )
                return self._immediate_observation_move(
                    state, obs, f"smart_assemble_recovery_stuck_{recovery_duration}s"
                )

        current_pos = (state.row, state.col)
        obs_assembler_pos = self.station_finder.find_assembler_in_observation(obs, self.tag_names, current_pos)

        if obs_assembler_pos:
            assembler_pos = obs_assembler_pos
            self._logger.debug(f"  🧠 SMART ASSEMBLE RECOVERY: Using observation assembler at {assembler_pos}")
            # Update discovery if this is a different assembler
            if state.discovery.stations.assembler != assembler_pos:
                self._logger.info(
                    f"  🧠 SMART ASSEMBLE RECOVERY: Found different assembler {assembler_pos} "
                    f"(was {state.discovery.stations.assembler})"
                )
                DiscoveryStateManager.set_station(state.discovery, "assembler", assembler_pos)
        else:
            # Use stored assembler position if not visible in observation
            # Trust the stored position - walls may block view even when close
            stored_pos = state.discovery.stations.assembler
            if stored_pos:
                assembler_pos = stored_pos
                self._logger.debug(f"  🧠 SMART ASSEMBLE RECOVERY: Using stored assembler position {assembler_pos}")
            else:
                return None  # Assembler not discovered

        manhattan_dist = abs(current_pos[0] - assembler_pos[0]) + abs(current_pos[1] - assembler_pos[1])

        # If we're ON the assembler, we need to move off to an adjacent cell
        # The assembler's onUse() only works from surrounding positions, not from ON the assembler
        if manhattan_dist == 0:
            self._logger.info(
                f"  🧠 SMART ASSEMBLE RECOVERY: ON assembler at {assembler_pos}, moving off to adjacent cell"
            )
            return self._make_move(state, obs, "north", f"smart_recovery_moving_off_assembler_{assembler_pos}")

        # If we're adjacent to assembler, move INTO it to trigger onUse()
        # The Move action handler calls onUse() when you try to move into an object
        if manhattan_dist == 1:
            dr = assembler_pos[0] - current_pos[0]
            dc = assembler_pos[1] - current_pos[1]

            if dr == -1:
                direction = "north"
            elif dr == 1:
                direction = "south"
            elif dc == -1:
                direction = "west"
            else:
                direction = "east"

            self._logger.info(
                f"  🧠 SMART ASSEMBLE RECOVERY: Adjacent to assembler at {assembler_pos}, "
                f"moving {direction} to trigger onUse()"
            )
            return self._make_move(state, obs, direction, f"smart_recovery_crafting_at_assembler_{assembler_pos}")

        # Navigate to become adjacent to assembler
        self._logger.info(
            f"  🧠 SMART ASSEMBLE RECOVERY: Navigating to assembler at {assembler_pos} (distance={manhattan_dist})"
        )

        action = self.pathfinding_manager.navigate_to_position(state, assembler_pos, reach_adjacent=True, obs=obs)
        if action:
            return action.name, f"smart_recovery_navigate_to_assembler_{assembler_pos}"

        # Pathfinding failed - try observation-driven navigation first
        # This will look for assembler in observation window and navigate to it
        self._logger.warning("  🧠 SMART ASSEMBLE RECOVERY: Pathfinding failed, trying observation-driven nav")
        obs_action = self._observation_driven_navigation(state, obs)
        if obs_action:
            return obs_action

        # No assembler visible - use random movement to explore
        self._logger.warning("  🧠 SMART ASSEMBLE RECOVERY: No assembler visible, using random movement")
        return self._immediate_observation_move(state, obs, "smart_assemble_recovery_no_visible_assembler")

    # Intelligent Resource Selection

    def _select_intelligent_extractor(self, state: HarvestState, target_extractors: list, resource_priority: list[str]):
        """Select best extractor using intelligent memory and scarcity awareness.

        Considers:
        - Resource scarcity (prioritize rare resources)
        - Cooldown expiration (prefer available now, remember for later)
        - Multi-resource routing (efficient paths)
        - Distance to assembler (next destination)
        - Distance from current position

        Args:
            state: Current harvest state
            target_extractors: List of available extractors
            resource_priority: Ordered list of needed resources

        Returns:
            Best extractor to claim, or None if should explore/wait
        """
        if not target_extractors:
            return None

        current_pos = (state.row, state.col)
        assembler_pos = state.discovery.stations.assembler

        # SCARCITY PRIORITIZATION: Separate scarce vs abundant resources
        scarce_extractors = []
        abundant_extractors = []

        for extractor in target_extractors:
            resource_type = extractor.resource_type.replace("_a", "")  # Normalize
            if resource_type in state.discovery.scarce_resources:
                scarce_extractors.append(extractor)
            else:
                abundant_extractors.append(extractor)

        # Don't filter by cooldown_remaining (unreliable value); let game engine handle cooldowns
        available_scarce = scarce_extractors
        available_abundant = abundant_extractors

        # PRIORITY SELECTION: Scarce available > Abundant available > Explore
        candidates = available_scarce if available_scarce else available_abundant

        if not candidates:
            # No extractors available - signal to explore
            return None

        # INTELLIGENT ROUTING: Score candidates by multiple factors
        def score_extractor(ext) -> float:
            """Score extractor (higher is better).

            Factors:
            - Scarcity bonus: +100 if scarce resource
            - Distance to current position: -1 per cell
            - Distance to assembler: -0.5 per cell (next destination)
            - Resource priority: +50 for higher priority resources
            """
            score = 0.0

            # Scarcity bonus
            resource = ext.resource_type.replace("_a", "")
            if resource in state.discovery.scarce_resources:
                score += 100

            # Resource priority bonus (earlier in list = higher priority)
            try:
                priority_index = resource_priority.index(resource)
                score += (len(resource_priority) - priority_index) * 50
            except ValueError:
                pass

            # Distance from current position (prefer closer for faster collection)
            dist_from_pos = abs(ext.position[0] - current_pos[0]) + abs(ext.position[1] - current_pos[1])
            score -= dist_from_pos * 1.0

            # Distance to assembler (prefer closer to reduce return trip)
            if assembler_pos:
                dist_to_assembler = abs(ext.position[0] - assembler_pos[0]) + abs(ext.position[1] - assembler_pos[1])
                score -= dist_to_assembler * 0.5

            return score

        # Sort by score and return best
        candidates.sort(key=score_extractor, reverse=True)
        best = candidates[0]

        # Log selection rationale if scarce
        if self._logger and best.resource_type.replace("_a", "") in state.discovery.scarce_resources:
            resource = best.resource_type.replace("_a", "")
            dist_pos = abs(best.position[0] - current_pos[0]) + abs(best.position[1] - current_pos[1])
            self._logger.info(
                f"  🎯 PRIORITY: Claiming SCARCE {resource} at {best.position} "
                f"(dist={dist_pos}, total_scarce={len(available_scarce)})"
            )

        return best

    # Helper methods

    def _get_greedy_direction_toward(self, state: HarvestState, target: tuple[int, int]) -> Optional[str]:
        """Get greedy movement direction toward target, using reachable cells.

        Unlike pathfinding, this uses is_reachable_adjacent() which allows
        movement onto stations/extractors. This helps escape dead-end corridors
        where the only exit is through a station.

        Args:
            state: Current harvest state
            target: Target position

        Returns:
            Direction name ("north", "south", etc.) or None if no valid move
        """
        current_pos = (state.row, state.col)
        dr = target[0] - current_pos[0]
        dc = target[1] - current_pos[1]

        # Sort directions by which reduces distance most
        directions_by_priority = []
        if dr > 0:
            directions_by_priority.append(("south", abs(dr)))
        elif dr < 0:
            directions_by_priority.append(("north", abs(dr)))
        if dc > 0:
            directions_by_priority.append(("east", abs(dc)))
        elif dc < 0:
            directions_by_priority.append(("west", abs(dc)))

        # Sort by distance improvement (larger delta = more improvement)
        directions_by_priority.sort(key=lambda x: x[1], reverse=True)

        # Try each direction in priority order
        for direction, _ in directions_by_priority:
            move_dr, move_dc = self.move_deltas.get(direction, (0, 0))
            new_r = current_pos[0] + move_dr
            new_c = current_pos[1] + move_dc

            # Use is_reachable_adjacent which allows stations (more permissive)
            if self.map_manager.is_reachable_adjacent(new_r, new_c):
                return direction

        # No good direction found - try any reachable direction as fallback
        for direction in ["north", "south", "east", "west"]:
            move_dr, move_dc = self.move_deltas.get(direction, (0, 0))
            new_r = current_pos[0] + move_dr
            new_c = current_pos[1] + move_dc
            if self.map_manager.is_reachable_adjacent(new_r, new_c):
                return direction

        return None

    def _get_target_pos(self, pos: tuple[int, int], action_name: str) -> Optional[tuple[int, int]]:
        """Get the target position for a movement action.

        Args:
            pos: Current position
            action_name: Movement action name (north/south/east/west or move_north/move_south/etc)

        Returns:
            Target position or None for non-movement actions
        """
        # Handle both "move_north" and "north" formats
        direction = action_name.replace("move_", "")

        if direction == "north":
            return (pos[0] - 1, pos[1])
        elif direction == "south":
            return (pos[0] + 1, pos[1])
        elif direction == "west":
            return (pos[0], pos[1] - 1)
        elif direction == "east":
            return (pos[0], pos[1] + 1)
        return None

    def _get_alternative_direction(
        self, state: HarvestState, target: tuple[int, int], blocked_action: str
    ) -> Optional[str]:
        """Find an alternative movement direction when preferred direction is blocked.

        Args:
            state: Current harvest state
            target: Target position we're navigating to
            blocked_action: The action name that's blocked

        Returns:
            Alternative action name or None if no good alternative
        """
        current_pos = (state.row, state.col)
        dx = target[0] - current_pos[0]
        dy = target[1] - current_pos[1]

        # Generate alternative actions based on target direction
        alternatives = []

        # Primary directions
        blocked_dir = blocked_action.replace("move_", "")
        if dx > 0 and blocked_dir != "south":
            alternatives.append("south")
        if dx < 0 and blocked_dir != "north":
            alternatives.append("north")
        if dy > 0 and blocked_dir != "east":
            alternatives.append("east")
        if dy < 0 and blocked_dir != "west":
            alternatives.append("west")

        # Try each alternative
        for action_name in alternatives:
            target_pos = self._get_target_pos(current_pos, action_name)
            if target_pos:
                # Check if it's walkable
                r, c = target_pos
                if (
                    0 <= r < state.map_height
                    and 0 <= c < state.map_width
                    and state.occupancy[r][c] == CellType.FREE.value
                ):
                    # Check if teammate is there
                    if not self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                        # Convert to full action name format if needed
                        if not action_name.startswith("move_"):
                            action_name = f"move_{action_name}"
                        return action_name

        return None

    def _get_queue_position(self, state: HarvestState) -> int:
        """Get our position in the craft queue (1-indexed).

        Args:
            state: Current harvest state

        Returns:
            Queue position (1 = first) or 0 if not in queue
        """
        for i, entry in enumerate(state.craft_queue):
            if entry.agent_id == state.agent_id:
                return i + 1
        return 0

    def _count_exits_at_position(self, position: tuple[int, int]) -> int:
        """Count number of traversable exits from a position.

        Args:
            position: Position to check

        Returns:
            Number of traversable neighbors (0-4)
        """
        count = 0
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = position[0] + dr, position[1] + dc
            if self.map_manager.is_traversable(nr, nc):
                count += 1
        return count

    def _is_move_safe_in_observation(self, action: str, obs: "AgentObservation") -> bool:
        """Check if a move direction is safe by looking at observation (ground truth).

        Args:
            action: Direction to move ("north", "south", "east", "west")
            obs: Current observation

        Returns:
            True if move is safe, False if would hit a wall
        """
        # Get observation center (agent's position in observation grid)
        # Observation is 11x11 centered on agent
        obs_center = 5

        # Calculate target cell in observation
        dr = -1 if action == "north" else (1 if action == "south" else 0)
        dc = -1 if action == "west" else (1 if action == "east" else 0)
        target_r = obs_center + dr
        target_c = obs_center + dc

        # Check if target cell is impassable (wall, extractor, station)
        if self._is_obs_cell_impassable(obs, target_r, target_c):
            return False  # Impassable object detected!
        return True  # No blocking object, move is safe

    def _find_safe_direction_in_observation(self, obs: "AgentObservation") -> Optional[str]:
        """Find any safe direction to move by checking observation.

        Args:
            obs: Current observation

        Returns:
            Safe direction, or None if all blocked
        """
        directions = ["north", "south", "east", "west"]
        self._rng.shuffle(directions)

        for direction in directions:
            if self._is_move_safe_in_observation(direction, obs):
                return direction

        return None  # All directions blocked
