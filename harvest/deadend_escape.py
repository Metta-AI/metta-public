"""Comprehensive dead-end escape system with junction-based backtracking.

This module provides intelligent escape from dead-end corridors by:
1. Detecting junctions (cells with 3+ exits)
2. Identifying dead-end corridors
3. Backtracking to nearest junction
4. Trying untried directions from junctions
"""

from __future__ import annotations

from collections import deque
from typing import TYPE_CHECKING, Optional

from .map import MapCellType

if TYPE_CHECKING:
    from mettagrid.simulator import Action

    from .map import MapManager
    from .state import HarvestState


class DeadEndEscapeManager:
    """Manages comprehensive dead-end escape with junction-based backtracking."""

    def __init__(
        self,
        logger,
        actions: dict[str, "Action"],
        move_deltas: dict[str, tuple[int, int]],
    ):
        """Initialize dead-end escape manager.

        Args:
            logger: Logger instance
            actions: Action lookup dict
            move_deltas: Direction to (row, col) delta mapping
        """
        self._logger = logger
        self._actions = actions
        self._move_deltas = move_deltas

    def update_junction_map(self, state: HarvestState, map_manager: MapManager) -> None:
        """Update junction positions as we explore.

        A junction is any cell with 3 or more traversable neighbors.
        We track junctions so we can backtrack to them when nav is failing.

        Args:
            state: Agent state
            map_manager: Map manager
        """
        current_pos = (state.row, state.col)

        # Count traversable neighbors
        exits = self._count_exits(current_pos, map_manager)

        # Update junction map
        if exits >= 3:
            if current_pos not in state.nav.junction_positions:
                state.nav.junction_positions[current_pos] = exits
                self._logger.debug(
                    f"  JUNCTION: Discovered at {current_pos} with {exits} exits"
                )
        elif current_pos in state.nav.junction_positions:
            # Re-check in case walls were discovered
            state.nav.junction_positions[current_pos] = exits
            if exits < 3:
                self._logger.debug(
                    f"  JUNCTION: {current_pos} no longer a junction (only {exits} exits)"
                )

    def is_in_dead_end_corridor(
        self, state: HarvestState, map_manager: MapManager
    ) -> bool:
        """Check if we're currently in a dead-end corridor.

        A dead-end corridor is a position with:
        - 2 or fewer exits (not a junction)
        - All forward paths lead to dead ends or have been tried

        Args:
            state: Agent state
            map_manager: Map manager

        Returns:
            True if in dead-end corridor
        """
        current_pos = (state.row, state.col)

        # Count exits
        exits = self._count_exits(current_pos, map_manager)

        # If we have 3+ exits, we're at a junction (not a dead end)
        if exits >= 3:
            return False

        # If we have 0-1 exits, we're definitely at a dead end
        if exits <= 1:
            return True

        # We have exactly 2 exits - check if all forward directions lead to dead ends
        # "Forward" means any direction except where we came from
        forward_blocked = True
        for _direction, (dr, dc) in self._move_deltas.items():
            target_r = current_pos[0] + dr
            target_c = current_pos[1] + dc

            if not map_manager.is_traversable(target_r, target_c):
                continue

            # Check if this direction is in our position history (came from there)
            if len(state.nav.position_history) >= 2:
                prev_pos = state.nav.position_history[-2]
                if (target_r, target_c) == prev_pos:
                    continue  # This is where we came from, skip

            # Check if target leads to more exploration opportunities
            target_exits = self._count_exits((target_r, target_c), map_manager)
            if target_exits > 1 or (target_r, target_c) not in state.nav.dead_end_positions:
                forward_blocked = False
                break

        return forward_blocked

    def find_escape_route(
        self, state: HarvestState, map_manager: MapManager
    ) -> Optional[tuple[tuple[int, int], list[tuple[int, int]]]]:
        """Find escape route to nearest junction with untried directions.

        Search through position history to find the nearest junction that still
        has unexplored directions, then compute a path back to it.

        Args:
            state: Agent state
            map_manager: Map manager

        Returns:
            Tuple of (junction_position, path_to_junction) or None if no escape route
        """
        current_pos = (state.row, state.col)

        # Don't mark positions with extractors/stations as dead-ends
        has_important_object = self._has_important_object(current_pos, map_manager)

        if not has_important_object:
            # Mark current position as dead end only if it doesn't contain valuable objects
            state.nav.dead_end_positions.add(current_pos)
        else:
            self._logger.debug(
                f"  🎯 DEADEND: NOT marking {current_pos} as dead-end (contains important object)"
            )

        # Search backwards through position history for junctions
        for i in range(len(state.nav.position_history) - 1, -1, -1):
            hist_pos = state.nav.position_history[i]

            # Skip if this is current position
            if hist_pos == current_pos:
                continue

            # Check if this is a junction (3+ exits)
            # Dead-ends are OK to check - we might have incorrectly marked them
            exits = self._count_exits(hist_pos, map_manager)
            if exits < 3:
                continue

            # Found a junction! Check if it has untried directions
            tried_dirs = state.nav.tried_directions_from_junction.get(hist_pos, set())
            available_dirs = self._get_available_directions(
                hist_pos, map_manager, state
            )

            # Filter out already-tried directions
            untried_dirs = [d for d in available_dirs if d not in tried_dirs]

            if untried_dirs:
                # This junction has untried directions - compute path to it
                path = self._compute_backtrack_path(current_pos, hist_pos, state)
                if path:
                    self._logger.info(
                        f"  🔙 ESCAPE ROUTE: Found junction at {hist_pos} with {len(untried_dirs)} untried directions, "
                        f"{len(path)} steps away"
                    )
                    return (hist_pos, path)

        # No suitable junction found in history - look for ANY junction we can reach
        self._logger.info(
            "  🔍 SEARCHING: No junction in history, looking for any reachable junction..."
        )
        nearest_junction = self._find_nearest_reachable_junction(
            current_pos, map_manager, state
        )
        if nearest_junction:
            # For junctions not in history, we can't use history-based backtracking
            # Just mark it as a target and use normal pathfinding
            self._logger.info(
                f"  🔙 ESCAPE ROUTE: Found reachable junction at {nearest_junction}, use pathfinding"
            )
            return (nearest_junction, [])

        return None

    def execute_backtrack(
        self,
        state: HarvestState,
        target_junction: tuple[int, int],
        backtrack_path: list[tuple[int, int]],
    ) -> Optional["Action"]:
        """Execute one step of backtracking to target junction.

        Args:
            state: Agent state
            target_junction: Target junction position
            backtrack_path: Path to follow

        Returns:
            Next move action, or None if arrived
        """
        current_pos = (state.row, state.col)

        # Check if we've arrived at the junction (with tolerance for position drift)
        distance_to_junction = abs(current_pos[0] - target_junction[0]) + abs(
            current_pos[1] - target_junction[1]
        )
        if distance_to_junction == 0:
            self._logger.info(f"  ✅ ARRIVED: Reached junction {target_junction}")
            state.nav.backtrack_target_junction = None
            state.nav.backtrack_path = None
            state.nav.in_dead_end_corridor = False
            return None
        elif distance_to_junction <= 2:
            # Close enough - move directly toward junction
            dr = (
                0
                if target_junction[0] == current_pos[0]
                else (1 if target_junction[0] > current_pos[0] else -1)
            )
            dc = (
                0
                if target_junction[1] == current_pos[1]
                else (1 if target_junction[1] > current_pos[1] else -1)
            )
            direction = self._delta_to_direction(dr, dc)
            if direction:
                self._logger.debug(
                    f"  ⬅️  BACKTRACK: Moving {direction} toward junction "
                    f"{target_junction} (distance: {distance_to_junction})"
                )
                return self._actions[direction]

        # Try to follow precomputed path
        if current_pos in backtrack_path:
            idx = backtrack_path.index(current_pos)
            if idx + 1 < len(backtrack_path):
                next_pos = backtrack_path[idx + 1]
                # Calculate direction
                dr = next_pos[0] - current_pos[0]
                dc = next_pos[1] - current_pos[1]
                direction = self._delta_to_direction(dr, dc)
                if direction:
                    self._logger.debug(
                        f"  ⬅️  BACKTRACK: Moving {direction} toward junction {target_junction}"
                    )
                    return self._actions[direction]

        # Position drift detected - move toward junction using Manhattan distance
        # This handles the case where triangulation corrects position mid-backtrack
        if distance_to_junction <= 10:
            # Move in direction that reduces distance to junction
            dr = (
                0
                if target_junction[0] == current_pos[0]
                else (1 if target_junction[0] > current_pos[0] else -1)
            )
            dc = (
                0
                if target_junction[1] == current_pos[1]
                else (1 if target_junction[1] > current_pos[1] else -1)
            )
            direction = self._delta_to_direction(dr, dc)
            if direction:
                self._logger.info(
                    f"  🔄 BACKTRACK: Position drift detected, moving {direction} "
                    f"toward junction {target_junction} (distance: {distance_to_junction})"
                )
                return self._actions[direction]

        # Too far from junction - give up and let regular navigation take over
        self._logger.warning(
            f"  ⚠️  BACKTRACK: Too far from junction ({distance_to_junction} cells), "
            "clearing backtrack state"
        )
        state.nav.backtrack_target_junction = None
        state.nav.backtrack_path = None
        return None

    def choose_untried_direction_from_junction(
        self, state: HarvestState, map_manager: MapManager
    ) -> Optional[str]:
        """Choose an untried direction from current junction.

        Args:
            state: Agent state
            map_manager: Map manager

        Returns:
            Direction to try, or None
        """
        current_pos = (state.row, state.col)

        # Get tried directions
        tried_dirs = state.nav.tried_directions_from_junction.get(current_pos, set())

        # Get available directions (not blocked, not leading to dead ends)
        available_dirs = self._get_available_directions(current_pos, map_manager, state)

        # Filter out tried directions
        untried_dirs = [d for d in available_dirs if d not in tried_dirs]

        if not untried_dirs:
            self._logger.warning(
                f"  ⚠️  JUNCTION: No untried directions at {current_pos}"
            )
            return None

        # Pick the first untried direction
        direction = untried_dirs[0]

        # Mark as tried
        if current_pos not in state.nav.tried_directions_from_junction:
            state.nav.tried_directions_from_junction[current_pos] = set()
        state.nav.tried_directions_from_junction[current_pos].add(direction)

        self._logger.info(
            f"  🧭 JUNCTION: Trying {direction} from {current_pos} "
            f"({len(untried_dirs)} untried, {len(tried_dirs)} tried)"
        )

        return direction

    def _count_exits(self, position: tuple[int, int], map_manager: MapManager) -> int:
        """Count number of traversable exits from position.

        Args:
            position: Position to check
            map_manager: Map manager

        Returns:
            Number of traversable neighbors
        """
        count = 0
        for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
            nr, nc = position[0] + dr, position[1] + dc
            if map_manager.is_traversable(nr, nc):
                count += 1
        return count

    def _get_available_directions(
        self, position: tuple[int, int], map_manager: MapManager, state: HarvestState
    ) -> list[str]:
        """Get list of available (not blocked, not dead-end) directions from position.

        Args:
            position: Position to check
            map_manager: Map manager
            state: Agent state

        Returns:
            List of available direction names
        """
        available = []
        for direction, (dr, dc) in self._move_deltas.items():
            target_r = position[0] + dr
            target_c = position[1] + dc

            # Must be traversable
            if not map_manager.is_traversable(target_r, target_c):
                continue

            # Dead-ends are OK - they're just areas we explored before
            # We can still walk through them
            available.append(direction)

        return available

    def _compute_backtrack_path(
        self, start: tuple[int, int], goal: tuple[int, int], state: HarvestState
    ) -> Optional[list[tuple[int, int]]]:
        """Compute backtrack path using position history.

        Simply extract the path from position history since we've already been there.

        Args:
            start: Starting position
            goal: Goal position
            state: Agent state

        Returns:
            Path from start to goal, or None
        """
        # Find goal in history
        try:
            goal_idx = state.nav.position_history.index(goal)
        except ValueError:
            return None

        # Find start in history (should be near the end)
        try:
            start_idx = (
                len(state.nav.position_history)
                - 1
                - state.nav.position_history[::-1].index(start)
            )
        except ValueError:
            return None

        # Extract path from history
        if start_idx > goal_idx:
            # We need to go backwards in history
            path = state.nav.position_history[goal_idx : start_idx + 1]
            path.reverse()
            return path

        return None

    def _find_nearest_reachable_junction(
        self, current_pos: tuple[int, int], map_manager: MapManager, state: HarvestState
    ) -> Optional[tuple[int, int]]:
        """Find nearest reachable junction using BFS.

        Args:
            current_pos: Current position
            map_manager: Map manager
            state: Agent state

        Returns:
            Nearest junction position, or None
        """

        visited = {current_pos}
        queue = deque([current_pos])

        while queue:
            pos = queue.popleft()

            # Check if this is a junction
            exits = self._count_exits(pos, map_manager)
            if exits >= 3 and pos != current_pos:
                return pos

            # Expand neighbors
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1)]:
                nr, nc = pos[0] + dr, pos[1] + dc
                neighbor = (nr, nc)

                if neighbor in visited:
                    continue

                if not map_manager.is_traversable(nr, nc):
                    continue

                # Dead-ends are OK to traverse - they're just explored areas
                # We can walk through them when searching for paths

                visited.add(neighbor)
                queue.append(neighbor)

        return None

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

    def _has_important_object(
        self, position: tuple[int, int], map_manager: MapManager
    ) -> bool:
        """Check if position contains an important object (extractor, station).

        This prevents marking corners with extractors as dead-ends before the
        extractor is discovered.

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
