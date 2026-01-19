"""Pathfinding and navigation manager for harvest agents.

Manages pathfinding, exploration, and navigation to goals.
Handles path caching, frontier exploration, and nav failure recovery.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from mettagrid.simulator import Action

from .map import MapCellType
from .nav_state_manager import NavigationStateManager
from .pathfinding import shortest_path
from .pathfinding_fast import compute_goal_cells_fast
from .types import CellType

if TYPE_CHECKING:
    from .state import HarvestState


class PathfindingManager:
    """Manages pathfinding and navigation.

    Responsibilities:
    - Find paths to goals using A* pathfinding
    - Manage path caching for efficiency
    - Execute frontier-based exploration
    - Handle nav failure recovery and alternative routes
    """

    def __init__(
        self,
        logger,
        move_deltas: dict[str, tuple[int, int]],
        tag_names: dict[int, str] | None = None,
    ):
        """Initialize pathfinding manager.

        Args:
            logger: Logger instance
            move_deltas: Direction to (row, col) delta mapping
            tag_names: Mapping of tag IDs to tag names (for obstacle detection)
        """
        self._logger = logger
        self._move_deltas = move_deltas
        self._tag_names = tag_names or {}

    def find_path_to_goal(
        self,
        state: HarvestState,
        goal: tuple[int, int],
        reach_adjacent: bool = False,
        use_cache: bool = True,
    ) -> Optional[list[tuple[int, int]]]:
        """Find path to goal using A* pathfinding.

        Args:
            state: Agent state
            goal: Goal position
            reach_adjacent: If True, path to adjacent cell instead of goal itself
            use_cache: If True, use cached path if available

        Returns:
            Path as list of positions, or None if no path found
        """
        current_pos = (state.row, state.col)

        # Check cache first
        if use_cache and self._is_path_cached(state, goal, reach_adjacent):
            path = state.nav.cached_path
            if path and len(path) > 0:
                self._logger.debug(f"  PATH: Using cached path to {goal} (len={len(path)})")
                return path

        # Import pathfinding functions

        # Compute path
        if state.path_cache is not None:
            # Use fast pathfinding with cache

            goal_cells = compute_goal_cells_fast(
                state.occupancy,
                state.map_height,
                state.map_width,
                state.agent_occupancy,
                goal,
                reach_adjacent,
                CellType,
            )

            if goal_cells:
                # Use fast pathfinding
                path = state.path_cache.shortest_path_fast(
                    current_pos,
                    goal_cells,
                    state.occupancy,
                    CellType,
                    state.agent_occupancy,
                    allow_goal_block=False,
                )

                # Cache the path
                if use_cache and path:
                    self._cache_path(state, goal, path, reach_adjacent)

                return path if path else None
        else:
            # Fall back to basic pathfinding

            # Compute goal cells based on reach_adjacent
            if reach_adjacent:
                goal_cells = []
                for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                    gr, gc = goal[0] + dr, goal[1] + dc
                    if 0 <= gr < state.map_height and 0 <= gc < state.map_width:
                        goal_cells.append((gr, gc))
            else:
                goal_cells = [goal]

            path = shortest_path(
                state,
                current_pos,
                goal_cells,
                allow_goal_block=False,
                cell_type=CellType,
            )

            # Cache the path
            if use_cache and path:
                self._cache_path(state, goal, path, reach_adjacent)

            return path

        return None

    def _is_path_cached(self, state: HarvestState, goal: tuple[int, int], reach_adjacent: bool) -> bool:
        """Check if we have a cached path to this goal.

        Args:
            state: Agent state
            goal: Goal position
            reach_adjacent: Whether path should stop adjacent

        Returns:
            True if cached path is valid
        """
        if state.nav.cached_path is None:
            return False

        if state.nav.cached_path_target != goal:
            return False

        if state.nav.cached_path_reach_adjacent != reach_adjacent:
            return False

        # Check if cached path is still valid
        if len(state.nav.cached_path) == 0:
            return False

        current_pos = (state.row, state.col)

        # Path is valid if:
        # 1. We're on the path, OR
        # 2. We're adjacent to any position on the path (allows for minor deviations), OR
        # 3. We're within 1 step of the path start (tightened from 2 for better accuracy)
        # Reduced tolerance from 2 to 1 to prevent using stale paths
        # when position drifts due to dead reckoning errors
        if current_pos in state.nav.cached_path:
            return True

        # Check if immediately adjacent to path start
        for path_pos in state.nav.cached_path[:2]:  # Check first 2 steps of path only
            manhattan = abs(path_pos[0] - current_pos[0]) + abs(path_pos[1] - current_pos[1])
            if manhattan <= 1:  # Immediately adjacent only (tightened from 2)
                return True

        return False

    def _cache_path(
        self,
        state: HarvestState,
        goal: tuple[int, int],
        path: list[tuple[int, int]],
        reach_adjacent: bool,
    ):
        """Cache a path for reuse.

        Args:
            state: Agent state
            goal: Goal position
            path: Path to cache
            reach_adjacent: Whether path stops adjacent
        """
        NavigationStateManager.set_cached_path(state.nav, path, goal, reach_adjacent)

    def get_next_move_from_path(self, state: HarvestState, path: list[tuple[int, int]]) -> Optional[Action]:
        """Get next move action from a path.

        Args:
            state: Agent state
            path: Path to follow

        Returns:
            Next move action, or None
        """
        if not path:
            return None

        current_pos = (state.row, state.col)

        # Find current position in path
        try:
            current_idx = path.index(current_pos)
            next_idx = current_idx + 1
        except ValueError:
            # Not on path - take first step
            next_idx = 0

        if next_idx >= len(path):
            return None  # Reached end of path

        next_pos = path[next_idx]

        # Determine direction
        dr = next_pos[0] - current_pos[0]
        dc = next_pos[1] - current_pos[1]

        direction = self._delta_to_direction(dr, dc)

        if direction is None:
            return None

        return Action(name=f"move_{direction}")

    def _delta_to_direction(self, dr: int, dc: int) -> Optional[str]:
        """Convert position delta to direction name.

        Args:
            dr: Row delta
            dc: Column delta

        Returns:
            Direction name, or None
        """
        for direction, (delta_row, delta_col) in self._move_deltas.items():
            if dr == delta_row and dc == delta_col:
                return direction

        return None

    def find_exploration_target(
        self, state: HarvestState, map_manager, exploration_manager
    ) -> Optional[tuple[int, int]]:
        """Find a good exploration target.

        Uses frontier-based exploration to find unexplored areas.

        Args:
            state: Agent state
            map_manager: Map manager
            exploration_manager: Exploration manager

        Returns:
            Exploration target position, or None
        """
        # Check if we have a committed frontier target
        if state.committed_frontier_target is not None:
            if state.frontier_target_commitment_steps > 0:
                # Still committed to this target
                state.frontier_target_commitment_steps -= 1
                return state.committed_frontier_target

        # Find new frontier target
        target = exploration_manager.find_nearest_frontier_cell(state, map_manager)

        if target:
            # Commit to this target for longer to avoid oscillation
            state.committed_frontier_target = target
            state.frontier_target_commitment_steps = 30  # Increased from 10 to reduce direction changes

            self._logger.debug(f"  EXPLORE: New frontier target {target}")
            return target

        return None

    def explore_in_direction(self, state: HarvestState, direction: str, map_manager) -> Optional[Action]:
        """Explore in a specific direction.

        Moves in the given direction as long as path is clear.

        Args:
            state: Agent state
            direction: Direction to explore ("north", "south", "east", "west")
            map_manager: Map manager

        Returns:
            Move action, or None if blocked
        """
        dr, dc = self._move_deltas.get(direction, (0, 0))

        target_r = state.row + dr
        target_c = state.col + dc

        # Check if target is traversable
        if map_manager.is_traversable(target_r, target_c):
            return Action(name=f"move_{direction}")

        return None

    def navigate_to_position(
        self, state: HarvestState, target: tuple[int, int], reach_adjacent: bool = False, obs=None
    ) -> Optional[Action]:
        """Navigate to a position using pathfinding + observation.

        HYBRID APPROACH:
        - Pathfinding: Identifies target and computes ideal route
        - Observation: Chooses immediate move based on what agent can SEE
        - Trust observation completely for walls and obstacles

        Args:
            state: Agent state
            target: Target position
            reach_adjacent: If True, stop adjacent to target
            obs: Observation for determining safe moves

        Returns:
            Next move action, or None if no safe path available
        """
        current_pos = (state.row, state.col)

        # Check if we're already at target
        if reach_adjacent:
            manhattan = abs(current_pos[0] - target[0]) + abs(current_pos[1] - target[1])
            if manhattan == 1:
                return None  # Already adjacent
        elif current_pos == target:
            return None  # Already at target

        # Use pathfinding to determine TARGET and ideal direction
        path = self.find_path_to_goal(state, target, reach_adjacent=reach_adjacent)

        if not path:
            # No path found - can't navigate
            return None

        self._logger.debug(f"  🗺️  PATHFINDING: Target {target}, path length={len(path)}")

        # Determine PREFERRED direction from pathfinding
        preferred_direction = None
        if path:
            next_pos_from_path = path[0] if current_pos not in path else (path[path.index(current_pos) + 1] if path.index(current_pos) + 1 < len(path) else None)
            if next_pos_from_path:
                dr = next_pos_from_path[0] - current_pos[0]
                dc = next_pos_from_path[1] - current_pos[1]
                preferred_direction = self._delta_to_direction(dr, dc)

        # Use OBSERVATION to pick safe move towards target
        if obs:
            safe_directions = self._get_safe_directions_from_obs(obs, self._tag_names)

            if not any(safe_directions.values()):
                self._logger.debug(f"  🚫 NAV: No safe directions in observation")
                return None

            # Pick best safe direction that moves towards target
            chosen_direction = self._pick_best_direction_towards_target(
                current_pos, target, safe_directions, preferred_direction
            )

            if chosen_direction:
                self._logger.debug(f"  🧭 OBS-GUIDED NAV: Moving {chosen_direction} towards {target}")
                return Action(name=f"move_{chosen_direction}")
            else:
                self._logger.debug(f"  🚫 NAV: No safe direction towards target")
                return None
        else:
            # No observation - fall back to path-based move (less safe)
            if preferred_direction and self._is_direction_safe(preferred_direction, obs, getattr(state, 'tag_names', {})):
                return Action(name=f"move_{preferred_direction}")
            return None

    def _get_safe_directions_from_obs(self, obs, tag_names: dict) -> dict[str, bool]:
        """Get safe directions based on observation.

        Walls, extractors, and stations ALL block movement.
        You interact with extractors/stations by being ADJACENT, not by moving into them.

        Args:
            obs: Agent observation
            tag_names: Tag name mapping

        Returns:
            Dict of {direction: is_safe}
        """
        safe = {"north": True, "south": True, "east": True, "west": True}
        offsets = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}

        for direction, (dr, dc) in offsets.items():
            target_r, target_c = 5 + dr, 5 + dc  # Agent at obs center (5,5)

            # Check for obstacles at target cell
            for tok in obs.tokens:
                if tok.feature.name == "tag":
                    # CRITICAL: Despite tok.location being (col, row), unpacking as
                    # row, col and comparing row==target_r, col==target_c works correctly.
                    # This suggests target_r/target_c naming is backwards, but changing
                    # either breaks navigation. DO NOT CHANGE THIS.
                    row, col = tok.location
                    if row == target_r and col == target_c:
                        tag = tag_names.get(tok.value, "").lower()
                        # Walls block movement
                        if "wall" in tag:
                            safe[direction] = False
                            break
                        # Other agents block movement (collision)
                        if "agent" in tag:
                            safe[direction] = False
                            break
                        # Extractors and stations block movement
                        # You can move into them to USE them, but they're still obstacles
                        if any(word in tag for word in ["extractor", "assembler", "chest", "charger"]):
                            safe[direction] = False
                            break

        return safe

    def _pick_best_direction_towards_target(
        self,
        current_pos: tuple[int, int],
        target: tuple[int, int],
        safe_directions: dict[str, bool],
        preferred_direction: Optional[str] = None
    ) -> Optional[str]:
        """Pick best safe direction that moves towards target.

        Strategy:
        1. If pathfinding's preferred direction is safe, use it
        2. Otherwise, pick safe direction that reduces Manhattan distance
        3. Prioritize directions that move closer to target

        Args:
            current_pos: Current position
            target: Target position
            safe_directions: Which directions are safe from observation
            preferred_direction: Preferred direction from pathfinding

        Returns:
            Best direction, or None if no safe direction moves towards target
        """
        # If preferred direction is safe, use it
        if preferred_direction and safe_directions.get(preferred_direction, False):
            return preferred_direction

        # Calculate deltas to target
        dr_to_target = target[0] - current_pos[0]
        dc_to_target = target[1] - current_pos[1]

        # Build list of directions sorted by how much they help reach target
        direction_scores = []

        offsets = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}

        for direction, (dr, dc) in offsets.items():
            if not safe_directions.get(direction, False):
                continue  # Skip unsafe directions

            # Score: how much does this direction reduce Manhattan distance?
            # Higher score = better alignment with target
            score = 0

            # Moving in right vertical direction?
            if dr_to_target < 0 and dr < 0:  # Need north, moving north
                score += 2
            elif dr_to_target > 0 and dr > 0:  # Need south, moving south
                score += 2

            # Moving in right horizontal direction?
            if dc_to_target < 0 and dc < 0:  # Need west, moving west
                score += 2
            elif dc_to_target > 0 and dc > 0:  # Need east, moving east
                score += 2

            # Moving away from target in either axis? Penalize
            if (dr_to_target < 0 and dr > 0) or (dr_to_target > 0 and dr < 0):
                score -= 1
            if (dc_to_target < 0 and dc > 0) or (dc_to_target > 0 and dc < 0):
                score -= 1

            direction_scores.append((score, direction))

        if not direction_scores:
            return None  # No safe directions

        # Sort by score (highest first) and return best
        direction_scores.sort(reverse=True, key=lambda x: x[0])
        return direction_scores[0][1]

    def _is_direction_safe(self, direction: str, obs, tag_names: dict) -> bool:
        """Check if moving in direction is safe (not blocked by obstacle).

        Walls, extractors, and stations ALL block movement.

        Args:
            direction: Direction to move
            obs: Agent observation
            tag_names: Tag name mapping

        Returns:
            True if safe (no obstacle), False if blocked
        """
        if not obs:
            return True  # No obs, assume safe

        offsets = {"north": (-1, 0), "south": (1, 0), "east": (0, 1), "west": (0, -1)}

        if direction not in offsets:
            return False

        dr, dc = offsets[direction]
        target_r, target_c = 5 + dr, 5 + dc  # Agent at obs center (5,5)

        # Check for obstacles at target cell
        for tok in obs.tokens:
            if tok.feature.name == "tag":
                col, row = tok.location
                if row == target_r and col == target_c:
                    tag = tag_names.get(tok.value, "").lower()
                    # Walls block
                    if "wall" in tag:
                        return False
                    # Extractors and stations also block
                    if any(word in tag for word in ["extractor", "assembler", "chest", "charger"]):
                        return False

        return True  # Safe to move

    def is_at_position(self, state: HarvestState, target: tuple[int, int], reach_adjacent: bool = False) -> bool:
        """Check if at target position.

        Args:
            state: Agent state
            target: Target position
            reach_adjacent: If True, check if adjacent

        Returns:
            True if at target (or adjacent if reach_adjacent)
        """
        current_pos = (state.row, state.col)

        if reach_adjacent:
            dr = abs(current_pos[0] - target[0])
            dc = abs(current_pos[1] - target[1])
            return dr + dc == 1
        else:
            return current_pos == target

    def clear_path_cache(self, state: HarvestState):
        """Clear cached path.

        Args:
            state: Agent state
        """
        NavigationStateManager.clear_cached_path(state.nav)

    def estimate_distance(self, pos1: tuple[int, int], pos2: tuple[int, int]) -> int:
        """Estimate distance between two positions (Manhattan distance).

        Args:
            pos1: First position
            pos2: Second position

        Returns:
            Manhattan distance
        """
        return abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])

    def choose_exploration_direction(self, state: HarvestState, map_manager, deadend_manager=None) -> Optional[str]:
        """Choose a direction for exploration with comprehensive dead-end escape.

        Args:
            state: Agent state
            map_manager: Map manager
            deadend_manager: Optional dead-end escape manager

        Returns:
            Direction to explore, or None
        """
        current_pos = (state.row, state.col)

        # PHASE 1: Update junction map (if manager provided)
        if deadend_manager:
            deadend_manager.update_junction_map(state, map_manager)

        # PHASE 2: Check if we need to backtrack to a junction
        if state.nav.backtrack_target_junction and state.nav.backtrack_path:
            # Check if we're oscillating (nav failure) - if so, abandon backtracking
            if len(state.nav.position_history) >= 5:
                recent_positions = state.nav.position_history[-5:]
                if len(set(recent_positions)) <= 2:  # Oscillating between 2 or fewer positions
                    self._logger.warning("  🚫 BACKTRACK: Abandoned due to oscillation, clearing target")
                    NavigationStateManager.clear_dead_end_state(state.nav)
                else:
                    self._logger.debug(
                        f"  🔙 BACKTRACK MODE: Navigating to junction {state.nav.backtrack_target_junction}"
                    )
                    action = (
                        deadend_manager.execute_backtrack(
                            state, state.nav.backtrack_target_junction, state.nav.backtrack_path
                        )
                        if deadend_manager
                        else None
                    )
                    if action:
                        return action.name.replace("move_", "")
            # Arrived at junction or backtrack failed - continue to normal exploration

        # PHASE 3: Check if we're at a junction with untried directions
        if deadend_manager:
            exits = deadend_manager._count_exits(current_pos, map_manager)
            if exits >= 3:
                untried_dir = deadend_manager.choose_untried_direction_from_junction(state, map_manager)
                if untried_dir:
                    return untried_dir

        # PHASE 4: Detect if we're in a dead-end corridor
        if deadend_manager and deadend_manager.is_in_dead_end_corridor(state, map_manager):
            self._logger.info(f"  🚨 DEAD-END CORRIDOR: Detected at {current_pos}")
            NavigationStateManager.enter_dead_end_corridor(state.nav)

            # Find escape route to nearest junction
            escape_result = deadend_manager.find_escape_route(state, map_manager)
            if escape_result:
                junction, path = escape_result
                NavigationStateManager.set_backtrack_target(state.nav, junction, path if path else None)
                self._logger.info(f"  🔙 INITIATING BACKTRACK: To junction {junction}")

                # If we have a path, start backtracking
                if path:
                    action = deadend_manager.execute_backtrack(state, junction, path)
                    if action:
                        return action.name.replace("move_", "")
                # If no path (junction not in history), return None to trigger normal pathfinding
                return None

        # PHASE 5: Normal exploration (existing logic)

        # Check committed direction first
        if state.committed_exploration_direction is not None:
            if state.committed_direction_steps > 0:
                direction = state.committed_exploration_direction
                state.committed_direction_steps -= 1

                # Check if still valid
                dr, dc = self._move_deltas[direction]
                target = (current_pos[0] + dr, current_pos[1] + dc)

                if map_manager.is_traversable(target[0], target[1]):
                    return direction

        # Find new direction
        # Try all directions, prefer ones that lead to unexplored areas

        # Define opposite directions for anti-oscillation
        opposite_dirs = {
            "north": "south",
            "south": "north",
            "east": "west",
            "west": "east",
        }

        best_direction = None
        best_score = -float("inf")

        for direction, (dr, dc) in self._move_deltas.items():
            target_r = current_pos[0] + dr
            target_c = current_pos[1] + dc

            if not map_manager.is_traversable(target_r, target_c):
                continue

            # Check if this direction leads to a dead end (1x1 trap)
            traversable_neighbors = 0
            for check_dr, check_dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                check_r = target_r + check_dr
                check_c = target_c + check_dc
                if map_manager.is_traversable(check_r, check_c):
                    traversable_neighbors += 1

            # If target has 0 or 1 traversable neighbors, it's a dead end!
            # (1 neighbor = the cell we came from, 0 = completely surrounded)
            if traversable_neighbors <= 1:
                self._logger.debug(
                    f"    {direction} -> ({target_r},{target_c}): DEAD END (only {traversable_neighbors} exits)"
                )
                continue  # Skip this direction entirely

            # BOLD EXPLORATION: Look far ahead (5 cells = edge of 11x11 vision)
            # Count unknown cells in a cone extending in this direction
            score = 0
            vision_range = 5  # Agent can see 5 cells in each direction (11x11 grid)

            # Look along the direction for up to vision_range cells
            for distance in range(1, vision_range + 1):
                # Position along the main direction axis
                look_r = target_r + (dr * distance)
                look_c = target_c + (dc * distance)

                if not (0 <= look_r < map_manager.map_height and 0 <= look_c < map_manager.map_width):
                    break  # Out of bounds

                cell_type = map_manager.grid[look_r][look_c]

                # Stop at walls (can't explore beyond them)
                if cell_type == MapCellType.WALL:
                    break

                # Count unknown cells - weight closer cells more heavily
                if cell_type == MapCellType.UNKNOWN:
                    # Closer unknown cells are more valuable (inverse distance weighting)
                    weight = (vision_range - distance + 1) * 10
                    score += weight

                # Also check cells perpendicular to direction (cone shape)
                # This gives bonus for directions with more frontier area
                cone_width = min(2, distance)  # Cone widens as we look further
                for perp_offset in range(-cone_width, cone_width + 1):
                    if dr != 0:  # Moving vertically, check horizontal offsets
                        perp_r = look_r
                        perp_c = look_c + perp_offset
                    else:  # Moving horizontally, check vertical offsets
                        perp_r = look_r + perp_offset
                        perp_c = look_c

                    if (perp_r, perp_c) == (look_r, look_c):
                        continue  # Already counted center cell

                    if 0 <= perp_r < map_manager.map_height and 0 <= perp_c < map_manager.map_width:
                        if map_manager.grid[perp_r][perp_c] == MapCellType.UNKNOWN:
                            # Perpendicular cells get half weight
                            score += (vision_range - distance + 1) * 5

            # ANTI-OSCILLATION: Penalize direction reversal, but not too heavily
            # Check both last_exploration_direction (from exploration manager)
            # and committed_exploration_direction (from pathfinding manager)
            last_dir = getattr(state, "last_exploration_direction", None)
            if last_dir and direction == opposite_dirs.get(last_dir):
                score -= 50  # Moderate penalty to discourage but not block reversal

            # Also check committed direction that just expired
            committed_dir = getattr(state, "committed_exploration_direction", None)
            if committed_dir and direction == opposite_dirs.get(committed_dir):
                score -= 50  # Moderate penalty

            if score > best_score:
                best_score = score
                best_direction = direction

        # Always return a direction even if all are penalized
        if not best_direction:
            # Pick first traversable direction as fallback
            for direction, (dr, dc) in self._move_deltas.items():
                target_r = current_pos[0] + dr
                target_c = current_pos[1] + dc
                if map_manager.is_traversable(target_r, target_c):
                    best_direction = direction
                    break

        # DEAD END ESCAPE: If still no direction (completely trapped), backtrack
        if not best_direction and len(state.nav.position_history) > 1:
            self._logger.info(f"  🚪 DEAD END: All directions blocked at {current_pos}, backtracking...")

            # Don't mark positions with extractors/stations as dead-ends
            if not self._has_important_object(current_pos, map_manager):
                # Mark current position as dead end
                map_manager.mark_dead_end(current_pos[0], current_pos[1])
                state.nav.dead_end_positions.add(current_pos)
            else:
                self._logger.info(f"  🎯 DEAD END: NOT marking {current_pos} (has important object)")

            # Find the direction to the most recent position in history
            # that is NOT the current position and IS traversable
            for i in range(len(state.nav.position_history) - 2, -1, -1):
                prev_pos = state.nav.position_history[i]
                if prev_pos == current_pos:
                    continue  # Skip current position

                # Calculate direction to this previous position
                dr = prev_pos[0] - current_pos[0]
                dc = prev_pos[1] - current_pos[1]

                # Normalize to a single step (handle diagonal or multi-step gaps)
                if dr != 0:
                    dr = 1 if dr > 0 else -1
                if dc != 0:
                    dc = 1 if dc > 0 else -1

                # Check if this direction is valid
                backtrack_r = current_pos[0] + dr
                backtrack_c = current_pos[1] + dc

                # Only backtrack if the next cell is traversable
                # Dead-ends are OK to traverse - they just mean we explored that area before
                if map_manager.is_traversable(backtrack_r, backtrack_c):
                    # Found a backtrack direction!
                    best_direction = self._delta_to_direction(dr, dc)
                    if best_direction:
                        self._logger.info(
                            f"  ↩️  BACKTRACK: Moving {best_direction} "
                            f"to ({backtrack_r},{backtrack_c}), toward {prev_pos}"
                        )
                        break

        # LAST RESORT: If even backtracking failed, try ANY reachable direction
        # Use is_reachable_adjacent() instead of is_traversable() because stations ARE reachable
        if not best_direction:
            self._logger.info(
                f"  🚨 DESPERATE: Backtracking failed at {current_pos}, trying any reachable direction..."
            )

            # DIAGNOSTIC: Check map grid state to understand the trapping
            self._logger.info(f"  🔍 MAP GRID DIAGNOSTIC at {current_pos}:")
            for direction, (dr, dc) in self._move_deltas.items():
                test_r = current_pos[0] + dr
                test_c = current_pos[1] + dc

                # Check if position is valid
                if 0 <= test_r < map_manager.map_height and 0 <= test_c < map_manager.map_width:
                    cell_type = map_manager.grid[test_r][test_c]
                    cell_name = cell_type.name if hasattr(cell_type, "name") else str(cell_type)
                    is_reach = map_manager.is_reachable_adjacent(test_r, test_c)
                    self._logger.info(f"    {direction} -> ({test_r},{test_c}): type={cell_name}, reachable={is_reach}")
                else:
                    self._logger.info(f"    {direction} -> ({test_r},{test_c}): OUT OF BOUNDS")

            # Debug: check what's blocking us
            for direction, (dr, dc) in self._move_deltas.items():
                test_r = current_pos[0] + dr
                test_c = current_pos[1] + dc
                # Use is_traversable() for movement - can't move onto extractors/stations
                # is_reachable_adjacent() is only for dead-end detection, not movement
                is_reach = map_manager.is_traversable(test_r, test_c)

                if is_reach:
                    best_direction = direction
                    self._logger.info(f"  🎲 RANDOM MOVE: Going {best_direction} to ({test_r},{test_c})")
                    # Clear dead-end markers near this position to allow re-exploration
                    state.nav.dead_end_positions.discard((test_r, test_c))
                    break

            if not best_direction:
                self._logger.error(f"  💀 COMPLETELY TRAPPED: No reachable directions at {current_pos}!")
                # Additional diagnostic: check if we've been incorrectly marking cells as DEAD_END
                self._logger.error(f"  Dead-end positions count: {len(state.nav.dead_end_positions)}")
                self._logger.error(f"  Recent position history: {state.nav.position_history[-10:]}")

                # ESCAPE: When completely trapped, clear dead-end markers and try backtracking
                if len(state.nav.position_history) >= 3:
                    # Clear dead-end positions - we may have incorrectly marked cells
                    state.nav.dead_end_positions.clear()
                    self._logger.warning("  🧹 ESCAPE: Cleared all dead-end markers")

                    # Try to backtrack to a previous position
                    for i in range(min(5, len(state.nav.position_history) - 1)):
                        prev_pos = state.nav.position_history[-(i + 2)]  # Skip current position
                        if prev_pos != current_pos:
                            # Calculate direction to previous position
                            dr = prev_pos[0] - current_pos[0]
                            dc = prev_pos[1] - current_pos[1]

                            # Find matching direction
                            for direction, (
                                delta_row,
                                delta_col,
                            ) in self._move_deltas.items():
                                if delta_row == dr and delta_col == dc:
                                    # Check if we can actually move there
                                    if map_manager.is_traversable(prev_pos[0], prev_pos[1]):
                                        best_direction = direction
                                        self._logger.warning(f"  🔙 ESCAPE: Backtracking to {prev_pos} via {direction}")
                                        break

                            if best_direction:
                                break

                # LAST RESORT: If still trapped, try ANY direction to force movement
                if not best_direction:
                    self._logger.warning("  ⚠️ LAST RESORT: Trying any direction to escape")
                    for direction in ["north", "south", "east", "west"]:
                        best_direction = direction
                        self._logger.warning(f"  🎲 DESPERATE MOVE: Attempting {direction}")
                        break

        if best_direction:
            # BOLD EXPLORATION: Commit for 8 steps to reach edge of 11x11 vision (5 cells)
            # Agent can see 5 cells ahead, so walking 8 steps ensures it explores the full visible range
            # before re-evaluating (accounts for obstacles requiring slight detours)
            state.committed_exploration_direction = best_direction
            state.committed_direction_steps = 8  # Increased from 5 to encourage bold exploration
            # Track for anti-oscillation in future direction choices
            state.last_exploration_direction = best_direction

        return best_direction

    def _has_important_object(self, position: tuple[int, int], map_manager) -> bool:
        """Check if position contains an important object (extractor, station).

        Args:
            position: Position to check
            map_manager: Map manager

        Returns:
            True if position has extractor or station
        """

        # Check if out of bounds
        row, col = position
        if not (0 <= row < map_manager.map_height and 0 <= col < map_manager.map_width):
            return False

        cell_type = map_manager.grid[row][col]

        # These cell types are important and should not be marked as dead-ends
        important_types = {
            MapCellType.CHARGER,
            MapCellType.ASSEMBLER,
            MapCellType.CHEST,
            MapCellType.CARBON_EXTRACTOR,
            MapCellType.OXYGEN_EXTRACTOR,
            MapCellType.GERMANIUM_EXTRACTOR,
            MapCellType.SILICON_EXTRACTOR,
        }

        return cell_type in important_types
