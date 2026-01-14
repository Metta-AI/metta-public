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
from typing import TYPE_CHECKING, Optional

from .constants import RecoveryThresholds
from .discovery_state_manager import DiscoveryStateManager
from .pathfinding_manager import PathfindingManager
from .recovery import NavigationRecoveryManager
from .state import ExtractorRevisit, HarvestPhase, HarvestState
from .station_finder import StationFinder
from .team_coordinator import TeamCoordinator
from .map import MapCellType
from .types import CellType
from .utils import move_into_cell

if TYPE_CHECKING:
    from mettagrid.simulator.interface import AgentObservation

    from .exploration import ExplorationManager
    from .map import MapManager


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

    def __init__(
        self,
        station_finder: StationFinder,
        pathfinding_manager: PathfindingManager,
        team_coordinator: TeamCoordinator,
        tag_names: dict[int, str],
        map_manager: "MapManager",
        exploration_manager: "ExplorationManager",
        deadend_manager,  # DeadEndEscapeManager
        move_deltas: dict[str, tuple[int, int]],
        rng,  # random.Random instance for determinism
        logger=None,  # Logger instance (optional)
    ):
        """Initialize the phase executor with manager dependencies.

        Args:
            station_finder: For locating stations and extractors
            pathfinding_manager: For navigation and exploration
            team_coordinator: For multi-agent coordination
            tag_names: Mapping of tag IDs to names for observation parsing
            map_manager: Map knowledge manager
            exploration_manager: Exploration strategy manager
            deadend_manager: Comprehensive dead-end escape manager
            move_deltas: Direction to (row, col) delta mapping
            rng: Random number generator for deterministic behavior
            logger: Logger instance for warnings/info
        """
        self.station_finder = station_finder
        self.pathfinding_manager = pathfinding_manager
        self.team_coordinator = team_coordinator
        self.tag_names = tag_names
        self.map_manager = map_manager
        self.exploration_manager = exploration_manager
        self.deadend_manager = deadend_manager
        self.move_deltas = move_deltas
        self._rng = rng
        self._logger = logger if logger is not None else logging.getLogger("PhaseExecutor")

        # Create recovery manager for centralized nav failure handling
        self.recovery_manager = NavigationRecoveryManager(
            logger=self._logger,
            pathfinding_manager=pathfinding_manager,
            map_manager=map_manager,
            deadend_manager=deadend_manager,
            rng=self._rng,
        )

    def _observation_driven_navigation(
        self, state: HarvestState, obs: "AgentObservation"
    ) -> Optional[tuple[str, str]]:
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

        # Observation is 11x11 centered on agent
        obs_center = 5

        # CRITICAL: If we haven't moved for 3+ steps, the normal target-seeking is failing
        # Try ALL four directions to find one that's actually clear
        if state.nav.consecutive_failed_moves >= 3:
            self._logger.warning(f"  👁️  OBS NAV: Stuck for {state.nav.consecutive_failed_moves} steps, trying all directions")

            # Try each direction and check if it's blocked
            directions = ["north", "south", "east", "west"]
            import random
            self._rng.shuffle(directions)

            for direction in directions:
                check_r = obs_center + (1 if direction == "south" else (-1 if direction == "north" else 0))
                check_c = obs_center + (1 if direction == "east" else (-1 if direction == "west" else 0))

                # Check if blocked by wall
                is_blocked = False
                for tok in obs.tokens:
                    if tok.feature.name == "tag" and tok.location == (check_r, check_c):
                        tag_name = self.tag_names.get(tok.value, "").lower()
                        if "wall" in tag_name:
                            is_blocked = True
                            break

                if not is_blocked:
                    self._logger.info(f"  👁️  OBS NAV: Found clear direction: {direction}")
                    return direction, f"obs_nav_unstuck_{direction}"

            # All directions blocked - return None to fallback to random
            self._logger.warning("  👁️  OBS NAV: All directions blocked, using random fallback")
            return None

        # Find useful objects in observation
        # CRITICAL: Keep ALL visible extractors, not just last one - prevents oscillation!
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
            obs_r, obs_c = tok.location

            # Check for extractors - keep ALL of them, not just last!
            if "carbon_extractor" in tag_name:
                visible_extractors_all["carbon"].append((obs_r, obs_c))
            elif "oxygen_extractor" in tag_name:
                visible_extractors_all["oxygen"].append((obs_r, obs_c))
            elif "germanium_extractor" in tag_name:
                visible_extractors_all["germanium"].append((obs_r, obs_c))
            elif "silicon_extractor" in tag_name:
                visible_extractors_all["silicon"].append((obs_r, obs_c))
            elif "charger" in tag_name:
                visible_charger = (obs_r, obs_c)
            elif "assembler" in tag_name:
                visible_assembler = (obs_r, obs_c)
            elif "chest" in tag_name:
                visible_chest = (obs_r, obs_c)

        # Pick the CLOSEST extractor of each type (prevents oscillation between distant extractors)
        visible_extractors = {}
        for resource, positions in visible_extractors_all.items():
            if positions:
                # Pick closest by Manhattan distance from agent (obs_center)
                closest = min(positions, key=lambda pos: abs(pos[0] - obs_center) + abs(pos[1] - obs_center))
                visible_extractors[resource] = closest

        # Decide what to move toward based on phase and needs
        target = None
        target_name = None

        if state.phase == HarvestPhase.GATHER:
            # Look for extractors for needed resources
            recipe = state.discovery.heart_recipe or {"carbon": 1, "oxygen": 1, "germanium": 1, "silicon": 1}
            for resource in ["carbon", "oxygen", "germanium", "silicon"]:
                if resource in visible_extractors:
                    current = getattr(state, resource, 0)
                    needed = recipe.get(resource, 1)
                    if current < needed:
                        target = visible_extractors[resource]
                        target_name = f"{resource}_extractor"
                        break

        elif state.phase == HarvestPhase.ASSEMBLE:
            if visible_assembler:
                target = visible_assembler
                target_name = "assembler"
                # Reset search pattern when assembler found
                if state.nav.search_pattern_active:
                    self._logger.info("  🔍 SEARCH PATTERN: Assembler found! Resetting pattern.")
                    state.nav.search_pattern_active = False

        elif state.phase == HarvestPhase.DELIVER:
            if visible_chest:
                target = visible_chest
                target_name = "chest"

        elif state.phase == HarvestPhase.RECHARGE:
            if visible_charger:
                target = visible_charger
                target_name = "charger"

        # If we found a useful target, move toward it
        if target:
            target_r, target_c = target
            dr = target_r - obs_center
            dc = target_c - obs_center
            manhattan_dist = abs(dr) + abs(dc)

            # CRITICAL: If target is ADJACENT (distance 1), MOVE INTO IT to interact!
            # The assembler/chest/extractor onUse() is triggered when agent moves INTO the cell.
            if manhattan_dist == 1:
                # Determine direction to move into target
                if dr == -1:
                    direction = "move_north"
                elif dr == 1:
                    direction = "move_south"
                elif dc == -1:
                    direction = "move_west"
                else:
                    direction = "move_east"
                self._logger.info(
                    f"  👁️  OBS NAV: ADJACENT to {target_name} at obs{target}, moving {direction} INTO it to interact"
                )
                return direction, f"obs_nav_interact_{target_name}"

            # If target is at same position (distance 0), move off to re-approach
            if manhattan_dist == 0:
                self._logger.info(
                    f"  👁️  OBS NAV: ON {target_name} at obs{target}, moving north to step off and re-approach"
                )
                return "move_north", f"obs_nav_step_off_{target_name}"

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
            for direction, delta_r, delta_c in directions_to_try:
                if delta_r == 0 and delta_c == 0:
                    continue  # Skip if no movement in this direction

                # Check if target direction has a wall token
                check_r = obs_center + (1 if "south" in direction else (-1 if "north" in direction else 0))
                check_c = obs_center + (1 if "east" in direction else (-1 if "west" in direction else 0))

                # Look for wall tokens at this position
                is_blocked = False
                for tok in obs.tokens:
                    if tok.feature.name == "tag" and tok.location == (check_r, check_c):
                        tag_name = self.tag_names.get(tok.value, "").lower()
                        if "wall" in tag_name:
                            is_blocked = True
                            break

                if not is_blocked:
                    self._logger.info(
                        f"  👁️  OBS NAV: Moving {direction} toward visible {target_name} at obs{target} "
                        f"(distance={manhattan_dist})"
                    )
                    return direction, f"obs_nav_to_{target_name}"

            # Both directions blocked - try random
            self._logger.warning(
                f"  👁️  OBS NAV: Target {target_name} visible at obs{target} but all paths blocked, "
                "using random movement"
            )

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

        # Check if direction is blocked using observation
        check_r = obs_center + dr
        check_c = obs_center + dc
        is_blocked = False

        if obs.tokens:
            for tok in obs.tokens:
                if tok.feature.name == "tag" and tok.location == (check_r, check_c):
                    tag_name = self.tag_names.get(tok.value, "").lower()
                    if "wall" in tag_name:
                        is_blocked = True
                        break

        # If blocked, try alternative directions
        if is_blocked:
            self._logger.warning(
                f"  🔍 SEARCH PATTERN: {direction_name} blocked, trying alternatives"
            )
            # Try other directions in order
            for alt_idx in [(state.nav.search_pattern_direction_idx + 1) % 4,
                           (state.nav.search_pattern_direction_idx + 3) % 4,
                           (state.nav.search_pattern_direction_idx + 2) % 4]:
                alt_name = direction_names[alt_idx]
                alt_dr, alt_dc = direction_deltas[alt_idx]
                alt_check_r = obs_center + alt_dr
                alt_check_c = obs_center + alt_dc

                alt_blocked = False
                if obs.tokens:
                    for tok in obs.tokens:
                        if tok.feature.name == "tag" and tok.location == (alt_check_r, alt_check_c):
                            tag_name = self.tag_names.get(tok.value, "").lower()
                            if "wall" in tag_name:
                                alt_blocked = True
                                break

                if not alt_blocked:
                    direction_name = alt_name
                    self._logger.info(f"  🔍 SEARCH PATTERN: Using alternative direction {alt_name}")
                    # Don't update pattern state - just skip this step
                    return direction_name, f"{reason}_alt_{alt_name}"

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

        # Reset search pattern if we've searched too far (100 steps = 10×10 area)
        # At this point, try relocalization instead
        if state.nav.search_pattern_legs_completed >= 40:
            self._logger.warning(
                "  🔍 SEARCH PATTERN: Searched 100+ cells without finding assembler, "
                "resetting pattern and trying relocalization"
            )
            state.nav.search_pattern_active = False
            # Fall back to immediate observation move
            return self._immediate_observation_move(state, obs, f"{reason}_pattern_exhausted")

        self._logger.debug(
            f"  🔍 SEARCH PATTERN: Moving {direction_name} (leg {state.nav.search_pattern_legs_completed+1}, "
            f"step {state.nav.search_pattern_steps}/{state.nav.search_pattern_leg_length})"
        )

        return direction_name, f"{reason}_spiral_{direction_name}_leg{state.nav.search_pattern_legs_completed}"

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
        """IMMEDIATELY move using RAW observation when pathfinding fails.

        The agent can ALWAYS ATTEMPT to move. When world coordinates are unreliable,
        just try random directions and let the environment reject invalid moves.

        Philosophy: Trying to move (even if it fails) is better than sitting still.

        Args:
            state: Current state
            obs: Current observation (ground truth)
            reason: Why we're using this (for logging)

        Returns:
            Tuple of (action_name, reason)
        """
        self._logger.warning(f"  ⚡ IMMEDIATE: Attempting random movement ({reason})")

        # SIMPLIFIED: Just try random directions without checking maps
        # Why? When position tracking is wrong, ALL map checks are wrong too!
        # The environment will reject invalid moves, but at least we're TRYING
        directions = ["north", "south", "east", "west"]
        self._rng.shuffle(directions)

        chosen_direction = directions[0]
        self._logger.info(f"  🎲 Trying {chosen_direction} (letting environment validate)")
        return chosen_direction, f"obs_attempt_{reason}"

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
        # Update teammate observations before executing phase
        self.team_coordinator.update_teammate_observations(state, obs)

        # CRITICAL: When position tracking is LOW, abandon world-coordinate navigation
        # Switch to observation-driven navigation that only uses what's VISIBLE
        # Raised threshold from 0.01 to 0.30: even with conf=0.10, position is wrong enough
        # that pathfinding walks into walls repeatedly (82% move failure!)
        # Observation-driven nav checks for walls and avoids them
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.30:
            # Note: If position confidence improved, reset search pattern so we can use normal nav
            pass  # Logic below handles low confidence case
        else:
            # Position confidence is good - reset search pattern if active
            if state.nav.search_pattern_active:
                self._logger.info(
                    f"  🔍 SEARCH PATTERN: Position confidence improved to "
                    f"{belief_conf:.2f}, resetting pattern"
                )
                state.nav.search_pattern_active = False

        if belief_conf < 0.30:
            # SPECIAL CASE: In ASSEMBLE phase with all resources and known assembler,
            # try "blind navigation" toward assembler even with position lost
            # The stored position might be slightly wrong, but moving in the general direction
            # is better than random movement
            if (
                state.phase == HarvestPhase.ASSEMBLE
                and state.discovery.stations.assembler is not None
                and self._has_all_resources(state)
            ):
                # CRITICAL FIX: When belief_conf is VERY low (<0.10), BOTH state.row/col AND
                # stored assembler position are corrupted. Don't use blind navigation at all!
                # Previous bug: Agent at (249,248) with assembler at (246,246), but corrupted
                # state.row/col matched assembler position by chance, so blind nav used NOOP
                # thinking it was at assembler - but was actually at oxygen extractor!
                if belief_conf < 0.10:
                    self._logger.warning(
                        f"  🚨 POSITION COMPLETELY LOST (conf={belief_conf:.2f}), "
                        "using ONLY observation-based navigation to find assembler!"
                    )
                    # ONLY use observation - stored coordinates are meaningless
                    obs_nav_action = self._observation_driven_navigation(state, obs)
                    if obs_nav_action:
                        return obs_nav_action
                    # Assembler not visible - use SYSTEMATIC search pattern instead of random wandering
                    # On large maps, random wandering is catastrophically inefficient
                    self._logger.warning("  🔍 Assembler not visible, using systematic search pattern")
                    return self._systematic_search_pattern(state, obs, "searching_for_assembler")

                assembler_r, assembler_c = state.discovery.stations.assembler
                dr = assembler_r - state.row
                dc = assembler_c - state.col

                # Try observation-driven nav first in case assembler is visible
                obs_nav_action = self._observation_driven_navigation(state, obs)
                if obs_nav_action:
                    return obs_nav_action

                # Assembler not visible - use blind navigation toward stored position
                manhattan_dist = abs(dr) + abs(dc)

                # CRITICAL: If adjacent to assembler (distance 1), MOVE INTO IT to trigger crafting!
                # The assembler's onUse() is triggered when agent moves INTO the assembler cell.
                if manhattan_dist == 1:
                    assembler_r, assembler_c = state.discovery.stations.assembler
                    if dr == -1:
                        direction = "move_north"
                    elif dr == 1:
                        direction = "move_south"
                    elif dc == -1:
                        direction = "move_west"
                    else:
                        direction = "move_east"
                    self._logger.info(
                        f"  🎯 BLIND NAV: ADJACENT to assembler at {state.discovery.stations.assembler}, "
                        f"moving {direction} INTO it to craft!"
                    )
                    return direction, "blind_nav_craft_at_assembler"

                if manhattan_dist == 0:
                    # AT assembler - move off so we can move back in to trigger it
                    self._logger.info(
                        f"  🎯 BLIND NAV: ON assembler position {state.discovery.stations.assembler}, "
                        f"moving north to step off then re-approach"
                    )
                    return "move_north", "blind_nav_step_off_assembler"

                # IMPROVED: Alternate between moving on vertical and horizontal axes
                # This ensures progress on both axes instead of just one
                # Use step count to alternate for deterministic behavior
                prefer_vertical = (state.step_count % 2 == 0)

                # Try to move on preferred axis first
                if prefer_vertical and dr != 0:
                    direction = "south" if dr > 0 else "north"
                elif not prefer_vertical and dc != 0:
                    direction = "east" if dc > 0 else "west"
                elif dr != 0:  # Fallback to vertical if horizontal done
                    direction = "south" if dr > 0 else "north"
                else:  # Fallback to horizontal if vertical done
                    direction = "east" if dc > 0 else "west"

                self._logger.warning(
                    f"  🎯 BLIND NAV: Navigating {direction} toward assembler at {state.discovery.stations.assembler} "
                    f"(offset: dr={dr}, dc={dc}, dist={manhattan_dist})"
                )
                return direction, f"blind_nav_to_assembler_dist_{manhattan_dist}"

            # Not in special ASSEMBLE case - use normal observation-driven navigation
            obs_nav_action = self._observation_driven_navigation(state, obs)
            if obs_nav_action:
                return obs_nav_action
            # If observation-driven nav finds nothing useful, try random movement
            # Better than falling through to world-coordinate nav with wrong position
            return self._immediate_observation_move(state, obs, "position_lost_no_visible_targets")

        # POSITION DRIFT CORRECTION: If severe drift detected, force position reset
        # This helps recover from position tracking errors that cause cascading failures
        if state.nav.consecutive_failed_moves >= RecoveryThresholds.LEVEL_2_STEPS:
            # Clear position drift by forcing triangulation-only position update
            # This discards the potentially wrong dead-reckoning position
            state.nav.consecutive_failed_moves = 0
            state.nav.cached_path = None
            state.nav.cached_path_target = None
            # Note: Position will be updated by triangulation in next observation processing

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

            # Fall back to generic recovery
            recovery_action = self.recovery_manager.try_recovery_action(state)
            if recovery_action:
                return recovery_action

            # Log long recovery warnings
            self.recovery_manager.check_and_log_long_recovery(state)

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
                                DiscoveryStateManager.clear_extraction_attempts(
                                    state.discovery, extractor_pos
                                )
                                self._logger.info(
                                    f"  ✅ EXTRACTED: +{current_amount - last_amount} {resource_type} "
                                    f"from {extractor_pos}"
                                )
                                break

        # Update inventory snapshot for next step
        DiscoveryStateManager.update_inventory_snapshot(state.discovery, {
            "carbon": state.carbon,
            "oxygen": state.oxygen,
            "germanium": state.germanium,
            "silicon": state.silicon,
        })

        # Determine which resources we need (check ALL 4 resources)
        recipe_carbon = state.discovery.heart_recipe.get("carbon", 1) if state.discovery.heart_recipe else 1
        recipe_oxygen = state.discovery.heart_recipe.get("oxygen", 1) if state.discovery.heart_recipe else 1
        recipe_germanium = state.discovery.heart_recipe.get("germanium", 1) if state.discovery.heart_recipe else 1
        recipe_silicon = state.discovery.heart_recipe.get("silicon", 1) if state.discovery.heart_recipe else 1

        carbon_needed = state.carbon < recipe_carbon
        oxygen_needed = state.oxygen < recipe_oxygen
        germanium_needed = state.germanium < recipe_germanium
        silicon_needed = state.silicon < recipe_silicon

        # Check if ALL resources are collected
        if not carbon_needed and not oxygen_needed and not germanium_needed and not silicon_needed:
            # Should have already transitioned to ASSEMBLE phase
            self._logger.warning(
                f"  🎉 ALL RESOURCES GATHERED! C:{state.carbon}/{recipe_carbon} O:{state.oxygen}/{recipe_oxygen} "
                f"G:{state.germanium}/{recipe_germanium} Si:{state.silicon}/{recipe_silicon} - "
                f"Should transition to ASSEMBLE!"
            )
            return "noop", "gather_complete_but_phase_not_updated"

        # STUCK DETECTION: If agent has 3/4 resources but missing one for extended period, force exploration
        # IMPORTANT: Don't trigger if agent is actively working on a partial resource (e.g., Si:15/30)
        resources_complete = sum([not carbon_needed, not oxygen_needed, not germanium_needed, not silicon_needed])
        if resources_complete >= 3:
            # Check if agent has a valid claim for the incomplete resource
            # If so, agent is actively working on completion (multi-extraction) - don't interrupt!
            has_valid_claim_for_partial = False
            if carbon_needed:
                missing_resource = "carbon"
            elif oxygen_needed:
                missing_resource = "oxygen"
            elif germanium_needed:
                missing_resource = "germanium"
            else:  # silicon_needed
                missing_resource = "silicon"

            # Check if agent has a claim on an extractor for the missing resource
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
                # 100 steps allows for extractor cooldowns and multi-extraction resources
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

        # INTELLIGENT RESOURCE PRIORITIZATION:
        # 1. Resources we have ZERO of (critical - prevents getting stuck with unbalanced inventory)
        # 2. Resources we need more of (by deficit amount)
        # 3. Consider scarcity (prefer abundant resources to reduce agent conflicts)
        target_extractors = []

        # Calculate deficit for each resource
        resource_deficits = []
        if carbon_needed:
            deficit = recipe_carbon - state.carbon
            resource_deficits.append(("carbon", deficit, state.carbon))
        if oxygen_needed:
            deficit = recipe_oxygen - state.oxygen
            resource_deficits.append(("oxygen", deficit, state.oxygen))
        if germanium_needed:
            deficit = recipe_germanium - state.germanium
            resource_deficits.append(("germanium", deficit, state.germanium))
        if silicon_needed:
            deficit = recipe_silicon - state.silicon
            resource_deficits.append(("silicon", deficit, state.silicon))

        # SMART PRIORITY:
        # 1. HIGHEST: Resources partially gathered (have >0 but <needed) - finish these first!
        # 2. Resources we have ZERO of (critical - prevents getting stuck)
        # 3. Sort by deficit amount (how much we still need)
        partial_inventory = []  # Have some but not enough - finish these first!
        zero_inventory = []

        for resource_type, deficit, current in resource_deficits:
            if current > 0:
                # Already started gathering this resource - prioritize finishing it
                partial_inventory.append((resource_type, deficit, current))
            else:
                # Haven't started yet
                zero_inventory.append((resource_type, deficit, current))

        # Sort partial-inventory by what's closest to completion (smallest deficit first)
        # This ensures we finish resources we've started before switching to new ones
        partial_inventory.sort(key=lambda x: x[1])
        # Sort zero-inventory by largest deficit first (gather bulk resources first)
        zero_inventory.sort(key=lambda x: x[1], reverse=True)

        # Build final priority: finish partials first, then start new ones
        resource_priority = [r[0] for r in partial_inventory] + [r[0] for r in zero_inventory]

        self._logger.debug(
            f"  🎯 RESOURCE PRIORITY: {resource_priority} "
            f"(inventory: C:{state.carbon}/{recipe_carbon} O:{state.oxygen}/{recipe_oxygen} "
            f"G:{state.germanium}/{recipe_germanium} Si:{state.silicon}/{recipe_silicon})"
        )

        # Find unclaimed extractors for ALL needed resource types
        # Filter out recently blocked extractors (blocked within last 100 steps)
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
                                    f"ready after {state.step_count - revisit_info.revisit_after_step + 500} step cooldown"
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

                    # CRITICAL FIX: Don't skip extractors with cooldown!
                    # On machina_1, all extractors show cooldown=255 (likely initialization issue)
                    # Instead of skipping, just deprioritize them
                    # The environment will reject the use action if truly on cooldown
                    # Note: We log cooldown for debugging but still try to use the extractor
                    if extractor.cooldown_remaining > 100:
                        self._logger.debug(
                            f"  ⚠️  Extractor at {extractor.position} shows high "
                            f"cooldown={extractor.cooldown_remaining}, will try anyway"
                        )

                    # Extractors are non-traversable - agents use them from ADJACENT cells
                    # Don't block extractors near walls, they're valid targets

                    target_extractors.append(extractor)

        # If we found extractors for multiple resource types, prioritize by distance
        # This makes gathering adaptive: claim whatever we find first!

        # If we have a claimed extractor, check if we still need that resource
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
                # We have enough of this resource - let others claim it
                if my_claim.extractor_position in state.resource_claims:
                    del state.resource_claims[my_claim.extractor_position]
                self._logger.info(
                    f"  🤝 RELEASED: Extractor at {my_claim.extractor_position} ({claimed_resource}) "
                    f"- have {current_amount}/{needed_amount}, letting teammates use it"
                )
                my_claim = None

        if my_claim:
            # Navigate to our claimed extractor
            extractor_pos = my_claim.extractor_position
            current_pos = (state.row, state.col)

            # Calculate Manhattan distance to extractor
            distance = abs(current_pos[0] - extractor_pos[0]) + abs(current_pos[1] - extractor_pos[1])

            if distance == 0:
                # We're ON the extractor - NOOP to continue extraction cycle
                # INTELLIGENT EXTRACTION: Track attempts to detect exhausted extractors
                attempts = state.discovery.extraction_attempts.get(extractor_pos, 0)

                # IMPROVED: Be more patient with extractors - they have cooldowns between uses
                # Use 20 attempts instead of 5 to allow for cooldown periods
                # The inventory check at the start of do_gather() will reset this counter on success
                if attempts >= 20:
                    # Extractor has long cooldown or is temporarily exhausted
                    # Schedule for revisit after 500 steps instead of marking permanently used
                    resource_type = my_claim.resource_type.replace("_a", "") if my_claim else "unknown"
                    revisit_step = state.step_count + 500
                    DiscoveryStateManager.add_extractor_to_revisit(
                        state.discovery,
                        extractor_pos,
                        ExtractorRevisit(
                            position=extractor_pos,
                            resource_type=resource_type,
                            revisit_after_step=revisit_step,
                        ),
                    )
                    DiscoveryStateManager.mark_extractor_used(state.discovery, extractor_pos)
                    if extractor_pos in state.resource_claims:
                        del state.resource_claims[extractor_pos]
                    DiscoveryStateManager.clear_extraction_attempts(state.discovery, extractor_pos)
                    self._logger.warning(
                        f"  ⏰ COOLDOWN: Extractor at {extractor_pos} ({resource_type}) has long cooldown, "
                        f"scheduled for revisit in 500 steps (step {revisit_step})"
                    )
                    return "noop", f"released_exhausted_extractor_{extractor_pos}"

                # Increment attempt counter (will be reset on successful extraction)
                DiscoveryStateManager.record_extraction_attempt(state.discovery, extractor_pos)

                return (
                    "noop",
                    f"extracting_{my_claim.resource_type}_from_{extractor_pos}_attempt_{attempts + 1}",
                )
            elif distance == 1:
                # We're ADJACENT to the extractor - MOVE INTO it to extract
                # In cogames, you extract by walking into the extractor cell
                action = move_into_cell(state, extractor_pos, move_deltas=self.move_deltas)
                state.using_object_this_step = True  # Prevent position update
                return (
                    action.name,
                    f"moving_into_extractor_{extractor_pos}_to_extract_{my_claim.resource_type}",
                )
            else:
                # Navigate ADJACENT to the extractor (agents use extractors from adjacent cells)
                action = self.pathfinding_manager.navigate_to_position(state, extractor_pos, reach_adjacent=True)
                if action:
                    action_name = action.name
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
                    # Path blocked - track failures for THIS specific claim
                    # DEBUG: Log why pathfinding failed
                    import logging

                    logger = logging.getLogger("HarvestPolicy")
                    logger.info(
                        f"  ⚠️  PATH BLOCKED to {extractor_pos} from {current_pos}, "
                        f"distance={abs(extractor_pos[0] - current_pos[0]) + abs(extractor_pos[1] - current_pos[1])}"
                    )
                    # Check cells around target
                    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                        check_r, check_c = extractor_pos[0] + dr, extractor_pos[1] + dc
                        if 0 <= check_r < state.map_height and 0 <= check_c < state.map_width:
                            cell_type = self.map_manager.grid[check_r][check_c]
                            cell_name = cell_type.name if hasattr(cell_type, "name") else str(cell_type)
                            logger.info(f"    Adjacent ({check_r},{check_c}): {cell_name}")

                    if state.nav.last_claim_position != extractor_pos:
                        # New claim - reset counter
                        state.nav.current_claim_nav_failures = 0
                        state.nav.last_claim_position = extractor_pos

                    state.nav.current_claim_nav_failures += 1

                    # Only release claim after consecutive failures to avoid vibe thrashing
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
                            DiscoveryStateManager.mark_extractor_blocked(
                                state.discovery, extractor_pos, state.step_count
                            )
                            self._logger.warning(
                                f"  ⏸️  TEMP BLOCKED: Extractor at {extractor_pos} blocked (attempt {block_count}/3)"
                            )

                        state.nav.current_claim_nav_failures = 0
                        state.nav.last_claim_position = None
                        # Don't sit still - move using observation
                        action, reason = self._immediate_observation_move(
                            state, obs, f"released_claim_after_{failure_count}_failures"
                        )
                        return action, reason
                    else:
                        # Pathfinding failed - don't sit still, move using observation
                        # The agent can ALWAYS move - don't wait for counters
                        action, reason = self._immediate_observation_move(
                            state, obs, f"claimed_extractor_path_blocked_{state.nav.current_claim_nav_failures}"
                        )
                        return action, reason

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
                    action = self.pathfinding_manager.navigate_to_position(state, closest.position, reach_adjacent=True)
                    if action:
                        return (
                            action.name,
                            f"claimed_and_navigating_to_{closest.resource_type}",
                        )
                    else:
                        # Pathfinding failed - don't sit still, move using observation
                        action, reason = self._immediate_observation_move(state, obs, "claimed_but_path_blocked")
                        return action, reason
                else:
                    # Claim failed (someone else claimed it)
                    return "noop", "claim_failed_extractor_taken"

        # No unclaimed extractors available - check if exploration is necessary
        # EFFICIENCY FIX: Don't explore if we've already found extractors for all needed resources
        # This prevents excessive wandering and reduces "no landmarks visible" failures

        # Check if we have discovered ENOUGH extractors for all needed resource types
        # Don't explore if we have multiple extractors per resource (some will free up soon)
        need_to_explore = False

        # CRITICAL FIX: Check ALL resources, not just until we find one that needs exploration
        # Previous bug: break statement caused agent to skip checking later resources in priority list
        # Result: agents would collect silicon/carbon but never check if oxygen extractors were discovered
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
                        action = self.pathfinding_manager.navigate_to_position(state, last_crumb)
                        if action:
                            self._logger.warning(
                                f"  LOST NAV: Returning to breadcrumb {last_crumb} (dist={dist_from_last_crumb})"
                            )
                            return action.name, "lost_returning_to_last_breadcrumb"

                # Multiple extractors per resource - one will free up soon
                # Try recharging if energy is low, otherwise explore
                if state.energy < 150 and state.discovery.stations.charger:
                    # Navigate to charger to recharge while waiting
                    charger_pos = state.discovery.stations.charger
                    action = self.pathfinding_manager.navigate_to_position(state, charger_pos)
                    if action:
                        return action.name, "recharging_while_waiting_for_extractors"
                    else:
                        # Charger navigation failed - don't sit still
                        action, reason = self._immediate_observation_move(state, obs, "charger_blocked_while_waiting")
                        return action, reason

                # Don't just wait - explore while waiting for extractors to free up
                # The agent can always move, so sitting still is lazy coding
                action, reason = self._immediate_observation_move(
                    state, obs, f"exploring_while_waiting_step_{waiting_steps}"
                )
                return action, reason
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

        # OSCILLATION FIX: Check committed exploration strategy FIRST
        # before trying to find new frontier targets. This prevents rapid
        # switching between frontier and directional exploration.

        # CRITICAL: Abandon commitments if repeatedly failing to move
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
            action = self.pathfinding_manager.navigate_to_position(state, state.committed_frontier_target)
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
        # Try frontier-based exploration first
        target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
        if target:
            # Commit to this frontier target for multiple steps
            state.committed_frontier_target = target
            state.frontier_target_commitment_steps = 0
            action = self.pathfinding_manager.navigate_to_position(state, target)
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
        if carbon_needed or oxygen_needed or germanium_needed or silicon_needed:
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
        # Check if we're in the craft queue
        in_queue = any(entry.agent_id == state.agent_id for entry in state.craft_queue)

        if not in_queue:
            # Enter the queue
            recipe_carbon = state.discovery.heart_recipe.get("carbon", 1) if state.discovery.heart_recipe else 1
            recipe_oxygen = state.discovery.heart_recipe.get("oxygen", 1) if state.discovery.heart_recipe else 1
            has_all_resources = state.carbon >= recipe_carbon and state.oxygen >= recipe_oxygen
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
                    action = self.pathfinding_manager.navigate_to_position(state, assembler_pos, reach_adjacent=True)
                    if action:
                        return action.name, "waiting_in_queue_moving_closer"
                    else:
                        # Pathfinding failed - don't sit still
                        action, reason = self._immediate_observation_move(state, obs, "queue_wait_path_blocked")
                        return action, reason

                # Close enough to assembler - explore while waiting
                action, reason = self._immediate_observation_move(
                    state, obs, f"queue_wait_exploring_position_{self._get_queue_position(state)}"
                )
                return action, reason
            else:
                # Can't find assembler - explore
                target = self.pathfinding_manager.find_exploration_target(
                    state, self.map_manager, self.exploration_manager
                )
                if target:
                    action = self.pathfinding_manager.navigate_to_position(state, target)
                    if action:
                        return action.name, "exploring_for_assembler"
                    else:
                        # Exploration pathfinding failed - use immediate observation move
                        action, reason = self._immediate_observation_move(state, obs, "queue_wait_exploration_blocked")
                        return action, reason
                # No exploration target - move anyway
                action, reason = self._immediate_observation_move(state, obs, "queue_wait_no_assembler")
                return action, reason

        # It's our turn - navigate to assembler and craft
        current_pos = (state.row, state.col)

        # CRITICAL FIX: ALWAYS check observation for assembler position first
        # Position drift means discovered position may be wrong. Observation is ground truth.
        assembler_pos = self.station_finder.find_assembler_in_observation(obs, self.tag_names, current_pos)

        if assembler_pos:
            self._logger.debug(f"  ASSEMBLER DEBUG: Using observation position: {assembler_pos}")
            # Update discovered position if different (correct drift)
            stored_pos = state.discovery.stations.assembler
            if stored_pos and stored_pos != assembler_pos:
                distance = abs(stored_pos[0] - assembler_pos[0]) + abs(stored_pos[1] - assembler_pos[1])
                if distance > 0:
                    self._logger.info(
                        f"  🔧 CORRECTED: Assembler position {stored_pos} → {assembler_pos} (drift: {distance} cells)"
                    )
                    DiscoveryStateManager.set_station(state.discovery, "assembler", assembler_pos)
        else:
            # Use stored position if not visible
            assembler_pos = state.discovery.stations.assembler
            if assembler_pos:
                # Trust the stored position - it was recorded when belief was high
                # Don't clear it just because we can't see it right now (walls may block view)
                self._logger.debug(
                    f"  ASSEMBLER: Using stored position: {assembler_pos} (not in observation)"
                )

        if assembler_pos:
            # Check distance to assembler
            manhattan_dist = abs(current_pos[0] - assembler_pos[0]) + abs(current_pos[1] - assembler_pos[1])

            # CRITICAL: Handle case where we're ON the assembler (distance == 0)
            # IMPORTANT: The assembler's onUse() only works when the agent is in a SURROUNDING position
            # (manhattan_dist == 1), NOT when standing ON the assembler itself. The assembler checks
            # get_surrounding_agents() which looks at the 8 adjacent cells, not the center cell.
            # If we're ON the assembler, we must move off to an adjacent cell first.
            #
            # POSITION TRUST CHECK: Only trust manhattan_dist==0 if belief confidence is reasonable.
            position_confidence = state.belief.position.confidence if state.belief else 0.0
            if manhattan_dist == 0 and position_confidence >= 0.3:
                # Move off the assembler to an adjacent position so we can interact with it
                self._logger.info(
                    f"  🔧 ON ASSEMBLER: At {assembler_pos}, moving off to adjacent cell to craft "
                    f"(belief_conf={position_confidence:.2f})"
                )
                # Try to move in any valid direction to get adjacent
                return "move_north", f"moving_off_assembler_to_craft_{assembler_pos}"
            elif manhattan_dist == 0 and position_confidence < 0.3:
                # Position unreliable - DON'T trust the "on assembler" calculation!
                # Force navigation to re-establish position confidence
                self._logger.warning(
                    f"  ⚠️ POSITION UNTRUSTED: manhattan_dist=0 but belief_conf={position_confidence:.2f} is too low. "
                    f"Forcing navigation to assembler {assembler_pos} to verify position."
                )
                # Fall through to navigation logic below

            # If we're adjacent (distance == 1), try direct move into assembler
            # POSITION TRUST CHECK: Only use direct move if we trust our position
            if manhattan_dist == 1 and position_confidence >= 0.3:
                # VIBE COORDINATION: Check if we need teammates with matching vibes
                # This is required for missions like vibe_check where protocols need ≥2 matching vibes
                # IMPORTANT: Only enforce coordination if we have teammates (don't block solo missions)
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

                # Adjacent to assembler - move into it to trigger crafting protocol
                dr = assembler_pos[0] - current_pos[0]
                dc = assembler_pos[1] - current_pos[1]

                if dr == -1:
                    return "move_north", f"crafting_at_assembler_{assembler_pos}"
                elif dr == 1:
                    return "move_south", f"crafting_at_assembler_{assembler_pos}"
                elif dc == -1:
                    return "move_west", f"crafting_at_assembler_{assembler_pos}"
                elif dc == 1:
                    return "move_east", f"crafting_at_assembler_{assembler_pos}"

            # Not adjacent yet - navigate to assembler
            # The game will intercept the move INTO assembler and craft
            action = self.pathfinding_manager.navigate_to_position(
                state,
                assembler_pos,
                reach_adjacent=False,  # Move INTO assembler
            )
            if action:
                action_name = action.name
                # Check for collision
                target_pos = self._get_target_pos(current_pos, action_name)
                if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                    alt_action = self._get_alternative_direction(state, assembler_pos, action_name)
                    if alt_action:
                        return alt_action, "navigate_to_assembler_avoiding_teammate"
                return action_name, f"navigate_to_assembler_{assembler_pos}"
            else:
                # CRITICAL: Pathfinding failed to assembler
                # DON'T clear assembler - it's real! The map is corrupted, not the assembler position
                # IMMEDIATELY move using observation - don't wait for counters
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
                action, reason = self._immediate_observation_move(state, obs, "assembler_path_blocked")
                return action, reason
        else:
            # Can't find assembler - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action = self.pathfinding_manager.navigate_to_position(state, target)
                if action:
                    return action.name, "exploring_for_assembler"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action, reason = self._immediate_observation_move(state, obs, "assembler_exploration_blocked")
                    return action, reason
            # No exploration target - move anyway to find assembler
            action, reason = self._immediate_observation_move(state, obs, "assembler_not_found")
            return action, reason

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

        # CRITICAL FIX: ALWAYS check observation for chest position first
        # Position drift means discovered position may be wrong. Observation is ground truth.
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
                    return "move_north", f"depositing_at_chest_{chest_pos}"
                elif dr == 1:
                    return "move_south", f"depositing_at_chest_{chest_pos}"
                elif dc == -1:
                    return "move_west", f"depositing_at_chest_{chest_pos}"
                elif dc == 1:
                    return "move_east", f"depositing_at_chest_{chest_pos}"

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
                action = self.pathfinding_manager.navigate_to_position(
                    state,
                    chest_pos,
                    reach_adjacent=False,  # Try to reach chest itself
                )
                if action:
                    action_name = action.name
                    # Check for collision
                    target_pos = self._get_target_pos(current_pos, action_name)
                    if target_pos and self.team_coordinator.will_collide_with_teammate(state, target_pos, 1):
                        alt_action = self._get_alternative_direction(state, chest_pos, action_name)
                        if alt_action:
                            return alt_action, "navigate_to_chest_avoiding_teammate"
                    return action_name, f"navigate_to_chest_{chest_pos}"
                else:
                    # DELIVERY PATHFINDING FAILED: Don't wait for counters - immediately move
                    # Clear map around chest and agent, then use observation to move
                    self._logger.warning(f"  🚨 DELIVERY PATH BLOCKED: Chest at {chest_pos} unreachable")

                    # Clear dead-ends in radius around chest to help future pathfinding
                    for dr in range(-10, 11):
                        for dc in range(-10, 11):
                            pos = (chest_pos[0] + dr, chest_pos[1] + dc)
                            state.nav.dead_end_positions.discard(pos)

                    # IMMEDIATELY move using observation - don't sit still waiting for counters
                    # The agent can ALWAYS move - sitting still is lazy coding
                    action, reason = self._immediate_observation_move(state, obs, "chest_path_blocked")
                    return action, reason
        else:
            # Can't find chest - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action = self.pathfinding_manager.navigate_to_position(state, target)
                if action:
                    return action.name, "exploring_for_chest"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action, reason = self._immediate_observation_move(state, obs, "chest_exploration_blocked")
                    return action, reason
            # No exploration target - move anyway to find chest
            action, reason = self._immediate_observation_move(state, obs, "chest_not_found")
            return action, reason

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

        # CRITICAL FIX: ALWAYS check observation first to handle position drift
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
            # CRITICAL: Check observation to see if we're ACTUALLY on/near a charger
            # When position is lost (belief_conf=0.00), current_pos is wrong, so we can't rely on it
            # Instead, check if charger is visible in observation at agent's position or adjacent
            obs_center = 5  # Agent is always at (5,5) in 11×11 observation
            charger_at_or_near_agent_in_obs = False

            if obs.tokens:
                for tok in obs.tokens:
                    if tok.feature.name == "tag":
                        tag_name = self.tag_names.get(tok.value, "").lower()
                        if "charger" in tag_name:
                            obs_r, obs_c = tok.location
                            # Check if charger is at agent position or adjacent (distance ≤ 1)
                            distance = abs(obs_r - obs_center) + abs(obs_c - obs_center)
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
                action = self.pathfinding_manager.navigate_to_position(state, charger_pos, reach_adjacent=True)
                if action:
                    action_name = action.name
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
                    action, reason = self._immediate_observation_move(state, obs, "charger_path_blocked")
                    return action, reason
        else:
            # Can't find charger - explore
            target = self.pathfinding_manager.find_exploration_target(state, self.map_manager, self.exploration_manager)
            if target:
                action = self.pathfinding_manager.navigate_to_position(state, target)
                if action:
                    return action.name, "exploring_for_charger"
                else:
                    # Exploration pathfinding failed - use immediate observation move
                    action, reason = self._immediate_observation_move(state, obs, "charger_exploration_blocked")
                    return action, reason
            # No exploration target - move anyway to find charger
            action, reason = self._immediate_observation_move(state, obs, "charger_not_found")
            return action, reason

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
            self._logger.debug(
                f"  🧠 SMART GATHER RECOVERY: Skipping - belief_conf={belief_conf:.2f} too low"
            )
            return None  # Let agent explore and re-localize

        # CRITICAL: If agent has been stuck in recovery for 20+ steps with high confidence,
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
        action = self.pathfinding_manager.navigate_to_position(state, target_pos, reach_adjacent=True)
        if action:
            # DON'T end recovery yet - let the agent actually move first
            # Recovery will end naturally when agent makes progress
            return action.name, f"smart_recovery_to_{resource_type}_at_{target_pos}"

        # Navigation failed - try next closest extractor
        if len(candidate_extractors) > 1:
            for pos, resource_type, _ in candidate_extractors[1:4]:  # Try up to 3 more
                action = self.pathfinding_manager.navigate_to_position(state, pos, reach_adjacent=True)
                if action:
                    self._logger.info(f"  🧠 SMART RECOVERY: Alternative path to {resource_type} at {pos}")
                    return action.name, f"smart_recovery_alt_to_{resource_type}_at_{pos}"

        # ALL pathfinding failed - try observation-driven navigation first
        # This will look for extractors in observation window and navigate to them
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
        # DON'T USE SMART RECOVERY when belief confidence is too low
        # Position estimate is unreliable, so navigation will fail
        belief_conf = state.belief.position.confidence if state.belief else 0.0
        if belief_conf < 0.3:
            self._logger.debug(
                f"  🧠 SMART ASSEMBLE RECOVERY: Skipping - belief_conf={belief_conf:.2f} too low"
            )
            return None  # Let agent explore and re-localize

        # CRITICAL: If agent has been stuck in recovery for 20+ steps with high confidence,
        # pathfinding-based recovery is FAILING (blocked path, wrong position, etc.)
        # Fall back to observation-based movement immediately
        if state.nav.nav_failure_recovery_active:
            recovery_duration = state.step_count - state.nav.nav_failure_recovery_start_step
            if recovery_duration >= 20:
                self._logger.warning(
                    f"  🧠 SMART ASSEMBLE RECOVERY: Stuck for {recovery_duration} steps despite high confidence, "
                    "using observation-based movement"
                )
                return self._immediate_observation_move(state, obs, f"smart_assemble_recovery_stuck_{recovery_duration}s")

        # CRITICAL: Check observation for assembler FIRST - there may be multiple assemblers
        # and we might be at a different one than the stored position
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
                self._logger.debug(
                    f"  🧠 SMART ASSEMBLE RECOVERY: Using stored assembler position {assembler_pos}"
                )
            else:
                return None  # Assembler not discovered

        manhattan_dist = abs(current_pos[0] - assembler_pos[0]) + abs(current_pos[1] - assembler_pos[1])

        # If we're ON the assembler, we need to move off to an adjacent cell
        # The assembler's onUse() only works from surrounding positions, not from ON the assembler
        if manhattan_dist == 0:
            self._logger.info(
                f"  🧠 SMART ASSEMBLE RECOVERY: ON assembler at {assembler_pos}, moving off to adjacent cell"
            )
            return "move_north", f"smart_recovery_moving_off_assembler_{assembler_pos}"

        # If we're adjacent to assembler, move into it
        if manhattan_dist == 1:
            dr = assembler_pos[0] - current_pos[0]
            dc = assembler_pos[1] - current_pos[1]

            if dr == -1:
                direction = "move_north"
            elif dr == 1:
                direction = "move_south"
            elif dc == -1:
                direction = "move_west"
            else:
                direction = "move_east"

            self._logger.info(
                f"  🧠 SMART ASSEMBLE RECOVERY: Adjacent to assembler at {assembler_pos}, "
                f"moving {direction.replace('move_', '')}"
            )
            return direction, f"smart_recovery_crafting_at_assembler_{assembler_pos}"

        # Navigate to assembler
        self._logger.info(
            f"  🧠 SMART ASSEMBLE RECOVERY: Navigating to assembler at {assembler_pos} "
            f"(distance={manhattan_dist})"
        )

        action = self.pathfinding_manager.navigate_to_position(state, assembler_pos, reach_adjacent=False)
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

        # COOLDOWN-AWARE FILTERING: Track unavailable extractors for revisit
        available_scarce = []
        available_abundant = []
        unavailable_for_revisit = []

        for extractor in scarce_extractors:
            if extractor.cooldown_remaining > 0:
                # Scarce resource on cooldown - schedule revisit
                revisit_step = state.step_count + extractor.cooldown_remaining
                DiscoveryStateManager.add_extractor_to_revisit(
                    state.discovery,
                    extractor.position,
                    ExtractorRevisit(
                        position=extractor.position,
                        resource_type=extractor.resource_type,
                        revisit_after_step=revisit_step,
                    ),
                )
                unavailable_for_revisit.append(extractor)
            else:
                available_scarce.append(extractor)

        for extractor in abundant_extractors:
            if extractor.cooldown_remaining <= 0:
                available_abundant.append(extractor)

        # Log revisit scheduling
        if unavailable_for_revisit:
            for ext in unavailable_for_revisit:
                resource = ext.resource_type.replace("_a", "")
                self._logger.info(
                    f"  ⏰ Scheduled {resource} extractor at {ext.position} "
                    f"for revisit in {ext.cooldown_remaining} steps"
                )

        # PRIORITY SELECTION: Scarce available > Abundant available > Explore
        candidates = available_scarce if available_scarce else available_abundant

        if not candidates:
            # No extractors available now - check if we should wait for scarce resource
            if unavailable_for_revisit:
                # We have scarce resources coming off cooldown - decide wait vs explore
                min_cooldown = min(ext.cooldown_remaining for ext in unavailable_for_revisit)
                if min_cooldown <= 20:  # Worth waiting if <20 steps
                    self._logger.info(f"  ⏳ WAITING: Scarce resource available in {min_cooldown} steps")
                    return None  # Signal to wait
            return None  # Signal to explore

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

        # Check if target cell has a wall
        for tok in obs.tokens:
            if tok.feature.name == "tag" and tok.location == (target_r, target_c):
                tag_name = self.tag_names.get(tok.value, "").lower()
                if "wall" in tag_name:
                    return False  # Wall detected!
        return True  # No wall found, move is safe

    def _find_safe_direction_in_observation(self, obs: "AgentObservation") -> Optional[str]:
        """Find any safe direction to move by checking observation.

        Args:
            obs: Current observation

        Returns:
            Safe direction, or None if all blocked
        """
        import random
        directions = ["north", "south", "east", "west"]
        self._rng.shuffle(directions)

        for direction in directions:
            if self._is_move_safe_in_observation(direction, obs):
                return direction

        return None  # All directions blocked
