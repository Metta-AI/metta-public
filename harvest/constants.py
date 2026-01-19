"""Centralized constants for harvest policy.

This module provides a single source of truth for:
- Direction mappings (north/south/east/west to row/col deltas)
- Navigation failure detection thresholds
- Energy management thresholds
- Phase timeout values

All magic numbers should be defined here, not scattered across files.
"""

from __future__ import annotations

from typing import Final

# =============================================================================
# DIRECTION SYSTEM
# =============================================================================

# Cardinal directions
DIRECTIONS: Final[tuple[str, str, str, str]] = ("north", "south", "east", "west")

# Direction to (row_delta, col_delta) mapping
# North = row decreases, South = row increases
# West = col decreases, East = col increases
DIRECTION_DELTAS: Final[dict[str, tuple[int, int]]] = {
    "north": (-1, 0),
    "south": (1, 0),
    "east": (0, 1),
    "west": (0, -1),
}

# Opposite direction lookup
OPPOSITE_DIRECTIONS: Final[dict[str, str]] = {
    "north": "south",
    "south": "north",
    "east": "west",
    "west": "east",
}


# =============================================================================
# NAVIGATION FAILURE DETECTION THRESHOLDS
# =============================================================================


class NavFailureThresholds:
    """Thresholds for detecting navigation failures.

    Navigation failures occur when the agent's pathfinding or exploration
    strategy is ineffective, NOT when the agent is physically trapped
    (agents cannot be physically trapped in cogames).
    """

    # Minimum position history needed for reliable detection
    HISTORY_MIN_LENGTH: Final[int] = 40

    # Position loop detection (oscillation between same positions)
    # "True oscillation": agent bouncing between 2 positions
    TRUE_OSCILLATION_WINDOW: Final[int] = 24
    TRUE_OSCILLATION_MAX_UNIQUE: Final[int] = 2

    # "Moderate oscillation": agent cycling through 3 positions
    MODERATE_OSCILLATION_WINDOW: Final[int] = 30
    MODERATE_OSCILLATION_MAX_UNIQUE: Final[int] = 3

    # "Light oscillation": agent in small loop (allows corridor nav)
    LIGHT_OSCILLATION_WINDOW: Final[int] = 40
    LIGHT_OSCILLATION_MAX_UNIQUE: Final[int] = 5

    # Small area detection
    SMALL_AREA_CHECK_WINDOW: Final[int] = 50
    SMALL_AREA_MAX_SIZE: Final[int] = 10  # 10x10 bounding box

    # Stationary detection (agent not moving at all)
    STATIONARY_THRESHOLD: Final[int] = 10

    # Exploration progress detection
    EXPLORATION_PROGRESS_WINDOW: Final[int] = 50

    # Progress check threshold (steps since motion to consider "making progress")
    PROGRESS_CHECK_WINDOW: Final[int] = 20


# =============================================================================
# NAVIGATION FAILURE RECOVERY
# =============================================================================


class RecoveryThresholds:
    """Thresholds for escalating navigation failure recovery."""

    # Steps without motion before activating recovery
    LEVEL_1_STEPS: Final[int] = 50  # Light recovery: try exploration
    LEVEL_2_STEPS: Final[int] = 100  # Medium recovery: try random moves
    LEVEL_3_STEPS: Final[int] = 150  # Heavy recovery: return to base

    # Warning threshold for very long recovery
    LONG_RECOVERY_WARNING: Final[int] = 500

    # Consecutive failed moves before concern
    FAILED_MOVES_CONCERN: Final[int] = 5
    FAILED_MOVES_SEVERE: Final[int] = 10

    # Position-based navigation failure detection
    SAME_POSITION_THRESHOLD: Final[int] = 8  # Same position count to trigger failure detection
    GOOD_MOVEMENT_THRESHOLD: Final[int] = 2  # Same position count to consider "making progress"
    RECOVERY_EXIT_DURATION: Final[int] = 20  # Steps in recovery before allowed to exit


# =============================================================================
# ENERGY THRESHOLDS
# =============================================================================


class EnergyThresholds:
    """Energy management thresholds by map size.

    These are used by MissionProfile to determine when to recharge.
    """

    # Critical threshold - MUST recharge immediately (all map sizes)
    CRITICAL: Final[int] = 10

    # Small maps (< 10 cells between stations)
    SMALL_LOW: Final[int] = 30
    SMALL_HIGH: Final[int] = 60

    # Medium maps (10-40 cells between stations)
    MEDIUM_LOW: Final[int] = 40
    MEDIUM_HIGH: Final[int] = 70

    # Large maps (> 40 cells between stations)
    LARGE_LOW: Final[int] = 50
    LARGE_HIGH: Final[int] = 80


# =============================================================================
# PHASE TIMEOUTS
# =============================================================================


class PhaseTimeouts:
    """Timeout values for phase-specific operations."""

    # Max steps to spend in ASSEMBLE phase before giving up
    # Increased from 100 to 1000 for large 500x500 maps where compass navigation from corners to center takes longer
    ASSEMBLE_TIMEOUT: Final[int] = 1000

    # Max steps to spend in RECHARGE phase before giving up
    RECHARGE_TIMEOUT: Final[int] = 100

    # How long to wait for an extractor to free up
    EXTRACTOR_WAIT_TIMEOUT: Final[int] = 10

    # Cooldown before forcing exploration again
    FORCED_EXPLORATION_COOLDOWN: Final[int] = 50

    # How long to blacklist an unreachable target
    # Increased from 20 to 200 to give agent time to gather resources
    # when stuck in recharge loop with unreachable charger
    BLACKLIST_DURATION: Final[int] = 200

    # Assembler blacklist duration after timeout
    ASSEMBLER_BLACKLIST_DURATION: Final[int] = 50


# =============================================================================
# MAP CLASSIFICATION
# =============================================================================


class MapSizeThresholds:
    """Thresholds for classifying map size."""

    # Max station distance for "small" classification
    SMALL_MAX_STATION_DISTANCE: Final[int] = 10

    # Max station distance for "medium" classification
    MEDIUM_MAX_STATION_DISTANCE: Final[int] = 40

    # Explored cells thresholds (fallback when stations unknown)
    SMALL_MAX_EXPLORED: Final[int] = 900  # ~30x30
    MEDIUM_MAX_EXPLORED: Final[int] = 10000  # ~100x100


# =============================================================================
# EXPLORATION
# =============================================================================


class ExplorationThresholds:
    """Thresholds for exploration behavior."""

    # Minimum search radius for frontier detection
    MIN_SEARCH_RADIUS: Final[int] = 200

    # Frontier cache rebuild interval (steps)
    FRONTIER_CACHE_REBUILD_INTERVAL: Final[int] = 50

    # Anti-oscillation penalty for direction reversal
    DIRECTION_REVERSAL_PENALTY: Final[int] = 10

    # Exploration score bonuses/penalties
    UNEXPLORED_BONUS: Final[int] = 100
    TOO_FAR_FROM_CHARGER_PENALTY: Final[int] = 1000
    CORRIDOR_BACKTRACK_BONUS: Final[int] = 50
    CORRIDOR_DEEPER_PENALTY: Final[int] = 30


# =============================================================================
# POSITION TRACKING
# =============================================================================


class PositionTrackingThresholds:
    """Thresholds for position tracking and triangulation."""

    # Steps between triangulation attempts
    TRIANGULATION_INTERVAL: Final[int] = 10

    # Drift distance that triggers concern
    DRIFT_CONCERN: Final[int] = 1
    DRIFT_SEVERE: Final[int] = 10

    # Triangulation failure detection
    TRIANGULATION_FAILURE_THRESHOLD: Final[int] = 20

    # Triangulation success required before position is considered stable
    TRIANGULATION_SUCCESS_REQUIRED: Final[int] = 3

    # Max landmark distance to store (cells from observation center)
    MAX_LANDMARK_DISTANCE: Final[int] = 3

    # Position history length to maintain
    POSITION_HISTORY_LENGTH: Final[int] = 10

    # Max breadcrumbs to maintain
    MAX_BREADCRUMBS: Final[int] = 30
    BREADCRUMB_PROXIMITY: Final[int] = 3

    # Particle filter drift threshold before reset
    PARTICLE_FILTER_DRIFT_THRESHOLD: Final[int] = 3


# =============================================================================
# PARTICLE FILTER
# =============================================================================


class ParticleFilterParams:
    """Parameters for the particle filter position tracker."""

    NUM_PARTICLES: Final[int] = 100
    MOTION_NOISE_STD: Final[float] = 0.3
    SENSOR_NOISE_STD: Final[float] = 2.0

    # Resampling threshold (effective sample size ratio)
    RESAMPLE_THRESHOLD: Final[float] = 0.5


# =============================================================================
# DEAD END DETECTION
# =============================================================================


class DeadEndThresholds:
    """Thresholds for dead-end detection and escape."""

    # Minimum passable neighbors to NOT be a dead-end
    MIN_PASSABLE_NEIGHBORS: Final[int] = 2

    # Junction detection (3+ passable neighbors)
    JUNCTION_MIN_NEIGHBORS: Final[int] = 3

    # Number of recent positions to mark as dead-end when trapped
    MARK_HISTORY_DEPTH: Final[int] = 5

    # Dead-end clear interval (steps)
    CLEAR_INTERVAL: Final[int] = 100


# =============================================================================
# POSITION VALIDATION
# =============================================================================


class PositionValidationThresholds:
    """Thresholds for validating believed position against observation reality."""

    # Mismatch ratios for position confidence adjustment
    MISMATCH_RATIO_SEVERE: Final[float] = 0.5  # >= 50% walls don't match
    MISMATCH_RATIO_CONCERNING: Final[float] = 0.25  # >= 25% walls don't match

    # Confidence adjustments when mismatches detected
    CONFIDENCE_PENALTY_SEVERE: Final[float] = 0.1  # Multiply by 0.1
    CONFIDENCE_PENALTY_MODERATE: Final[float] = 0.5  # Multiply by 0.5
    CONFIDENCE_BOOST: Final[float] = 1.05  # Multiply by 1.05 when matches

    # Out-of-bounds penalty for wall checking
    OUT_OF_BOUNDS_PENALTY: Final[int] = 10

    # Minimum walls to check before validating
    MIN_WALLS_TO_CHECK: Final[int] = 3


# =============================================================================
# FEATURE NAMES (Observation Parsing)
# =============================================================================


class FeatureNames:
    """Standard feature names used in observation tokens."""

    # Tag feature
    TAG: Final[str] = "tag"

    # Inventory features
    INV_CARBON: Final[str] = "inv:carbon"
    INV_OXYGEN: Final[str] = "inv:oxygen"
    INV_GERMANIUM: Final[str] = "inv:germanium"
    INV_SILICON: Final[str] = "inv:silicon"
    INV_HEART: Final[str] = "inv:heart"
    INV_DECODER: Final[str] = "inv:decoder"
    INV_MODULATOR: Final[str] = "inv:modulator"
    INV_RESONATOR: Final[str] = "inv:resonator"
    INV_SCRAMBLER: Final[str] = "inv:scrambler"

    # Extractor/station state features
    COOLDOWN_REMAINING: Final[str] = "cooldown_remaining"
    CLIPPED: Final[str] = "clipped"
    REMAINING_USES: Final[str] = "remaining_uses"

    # Agent features
    AGENT_GROUP: Final[str] = "agent:group"
    AGENT_FROZEN: Final[str] = "agent:frozen"
    AGENT_ENERGY: Final[str] = "agent:energy"

    # Protocol features (for recipes)
    PROTOCOL_INPUT_PREFIX: Final[str] = "protocol_input:"
    PROTOCOL_OUTPUT_PREFIX: Final[str] = "protocol_output:"


# =============================================================================
# CONFIGURATION DEFAULTS
# =============================================================================


class ConfigurationDefaults:
    """Default configuration values for harvest policy."""

    # Map dimensions
    DEFAULT_MAP_SIZE: Final[int] = 500

    # Logging configuration
    LOG_FILE_NAME: Final[str] = "harvest_detailed.log"
    LOG_FILE_MODE: Final[str] = "w"
    LOG_EVERY_N_STEPS: Final[int] = 100

    # Observation grid dimensions
    OBS_HEIGHT: Final[int] = 11
    OBS_WIDTH: Final[int] = 11
