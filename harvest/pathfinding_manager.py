"""Pathfinding and navigation manager for harvest agents.

Manages pathfinding, exploration, and navigation to goals.
Handles path caching, frontier exploration, and stuck recovery.
"""
from __future__ import annotations

from typing import Optional, TYPE_CHECKING

if TYPE_CHECKING:
    from .harvest_policy import HarvestState
    from mettagrid.simulator import Action


class PathfindingManager:
    """Manages pathfinding and navigation.

    Responsibilities:
    - Find paths to goals using A* pathfinding
    - Manage path caching for efficiency
    - Execute frontier-based exploration
    - Handle stuck recovery and alternative routes
    """

    def __init__(self, logger, actions: dict[str, Action], move_deltas: dict[str, tuple[int, int]]):
        """Initialize pathfinding manager.

        Args:
            logger: Logger instance
            actions: Action lookup dict
            move_deltas: Direction to (row, col) delta mapping
        """
        self._logger = logger
        self._actions = actions
        self._move_deltas = move_deltas

    def find_path_to_goal(
        self,
        state: HarvestState,
        goal: tuple[int, int],
        reach_adjacent: bool = False,
        use_cache: bool = True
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
            path = state.cached_path
            if path and len(path) > 0:
                self._logger.debug(f"  PATH: Using cached path to {goal} (len={len(path)})")
                return path

        # Import pathfinding functions
        from .pathfinding_fast import compute_goal_cells_fast

        # Compute path
        if state.path_cache is not None:
            # Use fast pathfinding with cache
            goal_cells = compute_goal_cells_fast(
                state.path_cache,
                goal,
                reach_adjacent=reach_adjacent
            )

            if goal_cells:
                path = self._reconstruct_path_from_goal_cells(state, goal_cells, current_pos)

                # Cache the path
                if use_cache:
                    self._cache_path(state, goal, path, reach_adjacent)

                return path
        else:
            # Fall back to basic pathfinding
            from .pathfinding import shortest_path

            path = shortest_path(
                current_pos,
                goal,
                state.occupancy,
                reach_adjacent=reach_adjacent
            )

            # Cache the path
            if use_cache and path:
                self._cache_path(state, goal, path, reach_adjacent)

            return path

        return None

    def _is_path_cached(
        self,
        state: HarvestState,
        goal: tuple[int, int],
        reach_adjacent: bool
    ) -> bool:
        """Check if we have a cached path to this goal.

        Args:
            state: Agent state
            goal: Goal position
            reach_adjacent: Whether path should stop adjacent

        Returns:
            True if cached path is valid
        """
        if state.cached_path is None:
            return False

        if state.cached_path_target != goal:
            return False

        if state.cached_path_reach_adjacent != reach_adjacent:
            return False

        # Check if cached path is still valid (starts from current position)
        if len(state.cached_path) == 0:
            return False

        current_pos = (state.row, state.col)

        # Path should start near current position
        if len(state.cached_path) > 0:
            # If we're still on the path, it's valid
            if current_pos in state.cached_path:
                return True

            # If we're very close to path start, it's valid
            path_start = state.cached_path[0]
            if abs(path_start[0] - current_pos[0]) + abs(path_start[1] - current_pos[1]) <= 1:
                return True

        return False

    def _cache_path(
        self,
        state: HarvestState,
        goal: tuple[int, int],
        path: list[tuple[int, int]],
        reach_adjacent: bool
    ):
        """Cache a path for reuse.

        Args:
            state: Agent state
            goal: Goal position
            path: Path to cache
            reach_adjacent: Whether path stops adjacent
        """
        state.cached_path = path
        state.cached_path_target = goal
        state.cached_path_reach_adjacent = reach_adjacent

    def _reconstruct_path_from_goal_cells(
        self,
        state: HarvestState,
        goal_cells: dict,
        start: tuple[int, int]
    ) -> list[tuple[int, int]]:
        """Reconstruct path from goal cells dict.

        Args:
            state: Agent state
            goal_cells: Goal cells from pathfinding
            start: Start position

        Returns:
            Path as list of positions
        """
        path = []
        current = start

        # Follow the path by finding next cell with decreasing distance
        max_steps = 500  # Prevent infinite loops
        steps = 0

        while current in goal_cells and goal_cells[current] > 0 and steps < max_steps:
            # Find best neighbor (with lowest distance to goal)
            best_neighbor = None
            best_distance = goal_cells[current]

            for direction, (dr, dc) in self._move_deltas.items():
                neighbor = (current[0] + dr, current[1] + dc)

                if neighbor in goal_cells and goal_cells[neighbor] < best_distance:
                    best_neighbor = neighbor
                    best_distance = goal_cells[neighbor]

            if best_neighbor is None:
                break  # Reached goal

            path.append(best_neighbor)
            current = best_neighbor
            steps += 1

        return path

    def get_next_move_from_path(
        self,
        state: HarvestState,
        path: list[tuple[int, int]]
    ) -> Optional[Action]:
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

        return self._actions[direction]

    def _delta_to_direction(self, dr: int, dc: int) -> Optional[str]:
        """Convert position delta to direction name.

        Args:
            dr: Row delta
            dc: Column delta

        Returns:
            Direction name, or None
        """
        for direction, (delta_r, delta_c) in self._move_deltas.items():
            if dr == delta_r and dc == delta_c:
                return direction

        return None

    def find_exploration_target(
        self,
        state: HarvestState,
        map_manager,
        exploration_manager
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
        current_pos = (state.row, state.col)

        # Check if we have a committed frontier target
        if state.committed_frontier_target is not None:
            if state.frontier_target_commitment_steps > 0:
                # Still committed to this target
                state.frontier_target_commitment_steps -= 1
                return state.committed_frontier_target

        # Find new frontier target
        frontier_cells = exploration_manager.find_frontier_cells(
            state,
            map_manager,
            current_pos
        )

        if frontier_cells:
            # Choose frontier cell
            target = exploration_manager.choose_frontier_target(
                frontier_cells,
                current_pos,
                state
            )

            if target:
                # Commit to this target for a few steps
                state.committed_frontier_target = target
                state.frontier_target_commitment_steps = 10

                self._logger.debug(f"  EXPLORE: New frontier target {target}")
                return target

        return None

    def explore_in_direction(
        self,
        state: HarvestState,
        direction: str,
        map_manager
    ) -> Optional[Action]:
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
            return self._actions[direction]

        return None

    def navigate_to_position(
        self,
        state: HarvestState,
        target: tuple[int, int],
        reach_adjacent: bool = False
    ) -> Optional[Action]:
        """Navigate to a position.

        Finds path and returns next move action.

        Args:
            state: Agent state
            target: Target position
            reach_adjacent: If True, stop adjacent to target

        Returns:
            Next move action, or None
        """
        path = self.find_path_to_goal(state, target, reach_adjacent=reach_adjacent)

        if path:
            action = self.get_next_move_from_path(state, path)
            return action

        return None

    def is_at_position(
        self,
        state: HarvestState,
        target: tuple[int, int],
        reach_adjacent: bool = False
    ) -> bool:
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
        state.cached_path = None
        state.cached_path_target = None
        state.cached_path_reach_adjacent = False

    def estimate_distance(
        self,
        pos1: tuple[int, int],
        pos2: tuple[int, int]
    ) -> int:
        """Estimate distance between two positions (Manhattan distance).

        Args:
            pos1: First position
            pos2: Second position

        Returns:
            Manhattan distance
        """
        return abs(pos1[0] - pos2[0]) + abs(pos1[1] - pos2[1])

    def choose_exploration_direction(
        self,
        state: HarvestState,
        map_manager
    ) -> Optional[str]:
        """Choose a direction for exploration.

        Args:
            state: Agent state
            map_manager: Map manager

        Returns:
            Direction to explore, or None
        """
        current_pos = (state.row, state.col)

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
        from .map import MapCellType

        best_direction = None
        best_score = -1

        for direction, (dr, dc) in self._move_deltas.items():
            target_r = current_pos[0] + dr
            target_c = current_pos[1] + dc

            if not map_manager.is_traversable(target_r, target_c):
                continue

            # Score based on adjacent unknown cells
            score = 0
            for look_dr in [-1, 0, 1]:
                for look_dc in [-1, 0, 1]:
                    look_r = target_r + look_dr
                    look_c = target_c + look_dc

                    if 0 <= look_r < map_manager.map_height and 0 <= look_c < map_manager.map_width:
                        if map_manager.grid[look_r][look_c] == MapCellType.UNKNOWN:
                            score += 1

            if score > best_score:
                best_score = score
                best_direction = direction

        if best_direction:
            # Commit to this direction
            state.committed_exploration_direction = best_direction
            state.committed_direction_steps = 5

        return best_direction
