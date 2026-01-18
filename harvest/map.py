"""Map management for harvest policy.

Builds and maintains a complete map representation as the agent explores.
Tracks all discovered objects (chargers, extractors, assemblers, chests, walls).
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .state import HarvestState


class MapCellType(Enum):
    """Types of cells in the explored map."""

    UNKNOWN = 0  # Not yet explored
    FREE = 1  # Empty walkable space
    WALL = 2  # Impassable wall
    CHARGER = 3  # Energy charger station
    ASSEMBLER = 4  # Heart crafting station
    CHEST = 5  # Heart deposit location
    CARBON_EXTRACTOR = 6  # Carbon resource extractor
    OXYGEN_EXTRACTOR = 7  # Oxygen resource extractor
    GERMANIUM_EXTRACTOR = 8  # Germanium resource extractor
    SILICON_EXTRACTOR = 9  # Silicon resource extractor
    DEAD_END = 10  # Marked dead-end (explored but leads nowhere)


class MapManager:
    """Manages the agent's understanding of the map.

    Builds a complete 2D grid representation as the agent explores.
    Updates map cells based on observations and tracks all discovered objects.
    """

    def __init__(
        self,
        map_height: int,
        map_width: int,
        obs_hr: int,
        obs_wr: int,
        tag_names: dict,
        logger,
    ):
        """Initialize map manager.

        Args:
            map_height: Height of the map
            map_width: Width of the map
            obs_hr: Observation half-height radius
            obs_wr: Observation half-width radius
            tag_names: Mapping of tag IDs to names
            logger: Logger instance
        """
        self.map_height = map_height
        self.map_width = map_width
        self._obs_hr = obs_hr
        self._obs_wr = obs_wr
        self._tag_names = tag_names
        self._logger = logger

        # DEBUG: Log instance ID
        self._instance_id = id(self)
        logger.info(f"  MAP INIT: Created MapManager instance {self._instance_id}")

        # Initialize map grid - all cells start as UNKNOWN
        self.grid: list[list[MapCellType]] = [
            [MapCellType.UNKNOWN for _ in range(map_width)] for _ in range(map_height)
        ]

        # Track object positions by type (for quick lookup)
        self.chargers: set[tuple[int, int]] = set()
        self.assemblers: set[tuple[int, int]] = set()
        self.chests: set[tuple[int, int]] = set()
        self.carbon_extractors: set[tuple[int, int]] = set()
        self.oxygen_extractors: set[tuple[int, int]] = set()
        self.germanium_extractors: set[tuple[int, int]] = set()
        self.silicon_extractors: set[tuple[int, int]] = set()
        self.dead_ends: set[tuple[int, int]] = set()

        # PERFORMANCE: Track which cells were updated this step for incremental sync
        # Only these cells need to be copied to state.occupancy
        self.updated_cells: set[tuple[int, int]] = set()

        # PERFORMANCE: Incremental explored count - avoid O(N²) full scan
        self._explored_count: int = 0

    def update_from_observation(self, state: HarvestState):
        """Update map based on current observation.

        Processes all tokens in observation and updates corresponding map cells.
        Uses pre-parsed tokens for O(1) access to categorized data.

        Args:
            state: Current agent state with observation
        """
        if state.current_obs is None or not state.current_obs.tokens:
            return

        # Use pre-parsed tokens if available (PERFORMANCE: single-pass parsing)
        if state.parsed_tokens is not None:
            # Process all pre-parsed tags with pre-computed world coordinates
            for token_info in state.parsed_tokens.all_tags:
                if not self._is_valid_position(token_info.world_row, token_info.world_col):
                    continue
                self._update_cell(token_info.world_row, token_info.world_col, token_info.tag_name)
        else:
            # Fallback: iterate raw tokens (only if parsed_tokens not available)
            for tok in state.current_obs.tokens:
                if tok.feature.name != "tag":
                    continue

                tag_name = self._tag_names.get(tok.value, "").lower()

                # Convert observation position to world position
                obs_col, obs_row = tok.location
                world_row = obs_row - self._obs_hr + state.row
                world_col = obs_col - self._obs_wr + state.col

                # Check bounds
                if not self._is_valid_position(world_row, world_col):
                    continue

                # Update map cell based on tag type
                self._update_cell(world_row, world_col, tag_name)

        # Also mark all visible cells as explored (FREE if no object)
        self._mark_visible_cells_as_explored(state)

    def _update_cell(self, row: int, col: int, tag_name: str):
        """Update a single map cell based on tag name.

        Safety notes:
        - Don't overwrite cells learned as WALL from failed moves
        - Don't mark cells as WALL if they're near extractors/stations
        - Position tracking errors can cause walls to be mapped incorrectly

        Args:
            row: Cell row
            col: Cell column
            tag_name: Name of the tag at this position
        """
        pos = (row, col)
        was_unknown = self.grid[row][col] == MapCellType.UNKNOWN

        # Don't overwrite walls learned from failed moves - game state is truth
        if self.grid[row][col] == MapCellType.WALL:
            return

        # SAFETY: Don't mark cells as WALL if they're adjacent to extractors or stations
        # Position tracking errors can cause walls to be mapped 1-2 cells off from actual position
        # This prevents extractors/stations from becoming unreachable due to map corruption
        if "wall" in tag_name:
            # Check if any adjacent cell is an extractor or station
            for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1), (0, 0)]:
                check_r, check_c = row + dr, col + dc
                if self._is_valid_position(check_r, check_c):
                    cell_type = self.grid[check_r][check_c]
                    # Skip marking as wall if near important objects
                    if cell_type in (
                        MapCellType.CHARGER,
                        MapCellType.ASSEMBLER,
                        MapCellType.CHEST,
                        MapCellType.CARBON_EXTRACTOR,
                        MapCellType.OXYGEN_EXTRACTOR,
                        MapCellType.GERMANIUM_EXTRACTOR,
                        MapCellType.SILICON_EXTRACTOR,
                    ):
                        return  # Don't mark as wall - too close to important object

        # Charger
        if "charger" in tag_name:
            self.grid[row][col] = MapCellType.CHARGER
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.chargers:
                self.chargers.add(pos)
                self._logger.info(f"  MAP: Charger at {pos}")

        # Wall
        elif "wall" in tag_name:
            self.grid[row][col] = MapCellType.WALL
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1

        # Assembler
        elif "assembler" in tag_name:
            self.grid[row][col] = MapCellType.ASSEMBLER
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.assemblers:
                self.assemblers.add(pos)
                self._logger.info(f"  MAP: Assembler at {pos}")

        # Chest
        elif "chest" in tag_name:
            self.grid[row][col] = MapCellType.CHEST
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.chests:
                self.chests.add(pos)
                self._logger.info(f"  MAP: Chest at {pos}")

        # Extractors
        elif "carbon_extractor" in tag_name:
            self.grid[row][col] = MapCellType.CARBON_EXTRACTOR
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.carbon_extractors:
                self.carbon_extractors.add(pos)
                self._logger.info(f"  MAP: Carbon extractor at {pos}")

        elif "oxygen_extractor" in tag_name:
            self.grid[row][col] = MapCellType.OXYGEN_EXTRACTOR
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.oxygen_extractors:
                self.oxygen_extractors.add(pos)
                self._logger.info(f"  MAP: Oxygen extractor at {pos}")

        elif "germanium_extractor" in tag_name:
            self.grid[row][col] = MapCellType.GERMANIUM_EXTRACTOR
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.germanium_extractors:
                self.germanium_extractors.add(pos)
                self._logger.info(f"  MAP: Germanium extractor at {pos}")

        elif "silicon_extractor" in tag_name:
            self.grid[row][col] = MapCellType.SILICON_EXTRACTOR
            self.updated_cells.add(pos)
            if was_unknown:
                self._explored_count += 1
            if pos not in self.silicon_extractors:
                self.silicon_extractors.add(pos)
                self._logger.info(
                    f"  MAP: Silicon extractor at {pos} "
                    f"(instance {self._instance_id}, total={len(self.silicon_extractors)})"
                )

    def _mark_visible_cells_as_explored(self, state: HarvestState):
        """Mark all cells in observation window as explored (if not already marked).

        Args:
            state: Current agent state
        """
        for obs_r in range(2 * self._obs_hr + 1):
            for obs_c in range(2 * self._obs_wr + 1):
                world_row = obs_r - self._obs_hr + state.row
                world_col = obs_c - self._obs_wr + state.col

                if not self._is_valid_position(world_row, world_col):
                    continue

                # If cell is UNKNOWN, mark as FREE (no objects seen there)
                if self.grid[world_row][world_col] == MapCellType.UNKNOWN:
                    self.grid[world_row][world_col] = MapCellType.FREE
                    self.updated_cells.add((world_row, world_col))
                    self._explored_count += 1

    def mark_dead_end(self, row: int, col: int):
        """Mark a position as a dead-end for pathfinding purposes.

        IMPORTANT: We track dead-ends in self.dead_ends set for routing decisions,
        but we DON'T mark them as DEAD_END in the grid. The grid should only
        contain physical reality (walls, objects). Dead-ends are navigation metadata
        that pathfinding can check separately. If we mark them in the grid as DEAD_END,
        the agent can't traverse back through them and traps itself.

        Args:
            row: Cell row
            col: Cell column
        """
        if self._is_valid_position(row, col):
            # DON'T modify grid - keep it as whatever it actually is (FREE, WALL, etc.)
            # Only track in the dead_ends set for pathfinding to avoid
            self.dead_ends.add((row, col))

    def mark_wall(self, row: int, col: int):
        """Mark a position as a wall (impassable obstacle).

        Called when agent tries to move to a cell but the move fails,
        indicating the cell is actually blocked even if not observed as a wall.

        Game state is the source of truth. If a move fails, the cell IS blocked,
        regardless of what observations claimed.

        Args:
            row: Cell row
            col: Cell column
        """
        if self._is_valid_position(row, col):
            current_type = self.grid[row][col]
            # Mark as wall ONLY for UNKNOWN and FREE cells
            # DON'T overwrite stations (chargers/assemblers/chests) or extractors - they are valid targets!
            if current_type in (MapCellType.UNKNOWN, MapCellType.FREE):
                was_unknown = current_type == MapCellType.UNKNOWN
                old_type = current_type.name
                self.grid[row][col] = MapCellType.WALL
                self.updated_cells.add((row, col))
                if was_unknown:
                    self._explored_count += 1
                self._logger.debug(f"  MAP: Marked ({row}, {col}) as WALL due to failed move (was {old_type})")

    def is_traversable(self, row: int, col: int) -> bool:
        """Check if a cell is traversable for pathfinding.

        Only explored cells are traversable. UNKNOWN cells are NOT traversable
        because we don't know if they contain walls.

        Args:
            row: Cell row
            col: Column column

        Returns:
            True if traversable, False otherwise
        """
        if not self._is_valid_position(row, col):
            return False

        cell_type = self.grid[row][col]

        # DEAD_END is just a marker, NOT a physical obstacle!
        # The bug: Agent marks cells as DEAD_END, then can't walk back = fake "trapped"
        # In a static map, if agent walked TO a position, it can walk BACK!
        #
        # Non-traversable cells:
        # - UNKNOWN: Can't path through unexplored territory
        # - WALL: Physical obstacle
        # - Stations (assembler/chest/charger): Can only interact from ADJACENT
        # - EXTRACTORS: Agent uses from ADJACENT cells (like stations)
        #
        # TRAVERSABLE cells include:
        # - FREE: Regular walkable cells
        # - DEAD_END: Just a marker, not a physical obstacle
        return cell_type not in (
            MapCellType.UNKNOWN,
            MapCellType.WALL,
            # MapCellType.DEAD_END,  # REMOVED - agent needs to walk back through marked dead-ends!
            MapCellType.CHARGER,  # Stand ADJACENT to use
            MapCellType.ASSEMBLER,  # Stand ADJACENT to use
            MapCellType.CHEST,  # Stand ADJACENT to use
            MapCellType.CARBON_EXTRACTOR,  # Stand ADJACENT to use
            MapCellType.OXYGEN_EXTRACTOR,  # Stand ADJACENT to use
            MapCellType.GERMANIUM_EXTRACTOR,  # Stand ADJACENT to use
            MapCellType.SILICON_EXTRACTOR,  # Stand ADJACENT to use
        )

    def is_reachable_adjacent(self, row: int, col: int) -> bool:
        """Check if a cell is reachable as an adjacent cell (for dead-end detection).

        This is MORE PERMISSIVE than is_traversable() because it includes stations/extractors
        AND unknown cells (we can try to move into unexplored areas).

        Use this for:
        - Dead-end detection (checking if agent has ANY valid adjacent moves)
        - Move validation (checking if a move is possible)

        Use is_traversable() for:
        - Pathfinding (routing paths through the map)

        Args:
            row: Cell row
            col: Cell column

        Returns:
            True if agent can move to this cell, False otherwise
        """
        if not self._is_valid_position(row, col):
            return False

        cell_type = self.grid[row][col]

        # Only WALL and DEAD_END are truly unreachable
        # UNKNOWN cells ARE reachable (we can explore them)
        # Stations/extractors ARE reachable (you move TO them to use them)
        # FREE cells are obviously reachable
        return cell_type not in (MapCellType.WALL, MapCellType.DEAD_END)

    def get_nearest_object(self, current_pos: tuple[int, int], object_type: str) -> Optional[tuple[int, int]]:
        """Find nearest object of specified type.

        Args:
            current_pos: Current agent position
            object_type: Type of object ("charger", "carbon_extractor", etc.)

        Returns:
            Position of nearest object, or None if none found
        """
        object_set_map = {
            "charger": self.chargers,
            "assembler": self.assemblers,
            "chest": self.chests,
            "carbon_extractor": self.carbon_extractors,
            "oxygen_extractor": self.oxygen_extractors,
            "germanium_extractor": self.germanium_extractors,
            "silicon_extractor": self.silicon_extractors,
        }

        object_set = object_set_map.get(object_type)
        if not object_set:
            return None

        if not object_set:
            return None

        # Find nearest using Manhattan distance
        nearest = min(
            object_set,
            key=lambda pos: abs(pos[0] - current_pos[0]) + abs(pos[1] - current_pos[1]),
            default=None,
        )
        return nearest

    def get_explored_cell_count(self) -> int:
        """Count how many cells have been explored.

        PERFORMANCE: Returns cached count instead of O(N²) full scan.

        Returns:
            Number of explored cells
        """
        return self._explored_count

    def heal_map_around_position(self, center_row: int, center_col: int, radius: int = 5):
        """Clear map cells in a radius around a position back to UNKNOWN.

        Used when agent is trapped by false walls to allow fresh observations
        to rebuild an accurate local map. Preserves stations and extractors.

        Args:
            center_row: Center position row
            center_col: Center position column
            radius: Radius to clear (default 5)
        """
        cleared_count = 0
        for dr in range(-radius, radius + 1):
            for dc in range(-radius, radius + 1):
                r = center_row + dr
                c = center_col + dc

                if not self._is_valid_position(r, c):
                    continue

                cell_type = self.grid[r][c]

                # Clear WALL and FREE cells back to UNKNOWN
                # Preserve stations and extractors (they're real, verified objects)
                if cell_type in (MapCellType.WALL, MapCellType.FREE):
                    self.grid[r][c] = MapCellType.UNKNOWN
                    self.updated_cells.add((r, c))
                    cleared_count += 1
                    self._explored_count -= 1

        if cleared_count > 0:
            self._logger.warning(
                f"  MAP HEAL: Cleared {cleared_count} cells in radius {radius} around ({center_row}, {center_col})"
            )

    def reset_to_unknown(self):
        """Reset entire map to UNKNOWN state.

        PERFORMANCE: Uses batch allocation instead of O(N²) nested loops.
        This is much faster than iterating and setting each cell individually.
        """
        # Batch allocation - much faster than nested loops
        self.grid = [[MapCellType.UNKNOWN for _ in range(self.map_width)] for _ in range(self.map_height)]

        # Reset all tracking
        self.chargers.clear()
        self.assemblers.clear()
        self.chests.clear()
        self.carbon_extractors.clear()
        self.oxygen_extractors.clear()
        self.germanium_extractors.clear()
        self.silicon_extractors.clear()
        self.dead_ends.clear()
        self.updated_cells.clear()
        self._explored_count = 0

        self._logger.info("  MAP: Reset to UNKNOWN (batch allocation)")

    def _is_valid_position(self, row: int, col: int) -> bool:
        """Check if position is within map bounds.

        Args:
            row: Cell row
            col: Cell column

        Returns:
            True if valid, False otherwise
        """
        return 0 <= row < self.map_height and 0 <= col < self.map_width
