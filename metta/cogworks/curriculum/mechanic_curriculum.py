"""Mechanic-based curriculum algorithm.

Promotes game mechanics until graduation, then removes scaffolding.
"""

from __future__ import annotations

import logging
import random
from copy import deepcopy
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import ConfigDict, Field

from metta.cogworks.curriculum.curriculum import (
    CurriculumAlgorithm,
    CurriculumAlgorithmConfig,
    CurriculumTask,
)
from metta.cogworks.curriculum.mechanics import GameMechanic, get_mechanics

if TYPE_CHECKING:
    from mettagrid.config.mettagrid_config import MettaGridConfig

logger = logging.getLogger(__name__)


@dataclass
class MechanicState:
    """Tracks the state of a single mechanic.

    Attributes:
        graduated: Whether the mechanic has been learned
        active: Whether the mechanic is currently being promoted
        recent_usage: EMA of use_amount values
    """

    graduated: bool = False
    active: bool = False
    recent_usage: float = 0.0


class MechanicCurriculumConfig(CurriculumAlgorithmConfig):
    """Configuration for mechanic-based curriculum.

    Attributes:
        batch_size: How many mechanics to promote simultaneously
        ema_alpha: Smoothing factor for usage tracking (0-1)
    """

    type: str = "mechanic_curriculum"
    batch_size: int = Field(default=1, ge=1, description="Number of mechanics to promote at once")
    ema_alpha: float = Field(default=0.1, ge=0, le=1, description="EMA smoothing for usage tracking")

    # Note: mechanics list is set at algorithm creation time, not in config
    # This avoids serialization issues with callable functions

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )

    def algorithm_type(self) -> str:
        return "mechanic_curriculum"

    def create(self, num_tasks: int) -> "MechanicCurriculumAlgorithm":
        return MechanicCurriculumAlgorithm(num_tasks, self)


class MechanicCurriculumAlgorithm(CurriculumAlgorithm):
    """Curriculum algorithm that promotes game mechanics until graduation.

    Flow:
    1. Select batch_size mechanics to promote from ungraduated pool
    2. Apply use_more() to base config for active mechanics
    3. Track usage via update_task_performance()
    4. Graduate mechanics when usage exceeds threshold
    5. Remove scaffolding (use_more modifications) on graduation
    6. Select new mechanics to promote

    When all mechanics graduate, the algorithm continues with the unmodified base config.
    """

    def __init__(
        self,
        num_tasks: int,
        hypers: MechanicCurriculumConfig,
        base_config: "MettaGridConfig | None" = None,
        mechanics: list[GameMechanic] | None = None,
    ):
        super().__init__(num_tasks, hypers)
        self.hypers: MechanicCurriculumConfig = hypers

        # Store base config - will be set by curriculum if not provided
        self._base_config = base_config

        # Use provided mechanics or defaults
        self._mechanics = mechanics if mechanics is not None else get_mechanics()

        # Initialize state for each mechanic
        self._states: dict[str, MechanicState] = {m.name: MechanicState() for m in self._mechanics}

        # Track current generated config
        self._current_config: MettaGridConfig | None = None
        self._config_dirty = True

        # Select initial batch
        self._select_next_batch()

    def set_base_config(self, config: "MettaGridConfig") -> None:
        """Set the base configuration to modify.

        Called by Curriculum when integrating the algorithm.

        Args:
            config: Base environment configuration
        """
        self._base_config = config
        self._config_dirty = True

    def _select_next_batch(self) -> None:
        """Randomly select next mechanics to promote."""
        # Find available (ungraduated, inactive) mechanics
        available = [
            m for m in self._mechanics if not self._states[m.name].graduated and not self._states[m.name].active
        ]

        if not available:
            logger.info("All mechanics graduated or active")
            return

        # Calculate how many we need
        current_active = sum(1 for s in self._states.values() if s.active)
        needed = self.hypers.batch_size - current_active

        if needed <= 0:
            return

        # Randomly select
        selected = random.sample(available, min(needed, len(available)))

        for m in selected:
            self._states[m.name].active = True
            logger.info(f"Promoting mechanic: {m.name} (threshold={m.threshold})")

        self._config_dirty = True

    def _build_config(self) -> "MettaGridConfig":
        """Build config with active mechanics' use_more applied."""
        if self._base_config is None:
            raise RuntimeError("Base config not set. Call set_base_config() first.")

        cfg = deepcopy(self._base_config)

        for m in self._mechanics:
            if self._states[m.name].active:
                cfg = m.use_more(cfg)

        return cfg

    def get_current_config(self) -> "MettaGridConfig":
        """Get the current environment config with active mechanics applied.

        Returns:
            Modified MettaGridConfig
        """
        if self._config_dirty or self._current_config is None:
            self._current_config = self._build_config()
            self._config_dirty = False
        return self._current_config

    # === CurriculumAlgorithm interface ===

    def score_tasks(self, task_ids: list[int]) -> dict[int, float]:
        """Score tasks - all equal since we generate a single config."""
        return {task_id: 1.0 for task_id in task_ids}

    def recommend_eviction(self, task_ids: list[int]) -> int | None:
        """No preference for eviction."""
        return None

    def on_task_evicted(self, task_id: int) -> None:
        """No action needed on eviction."""
        pass

    def update_task_performance(self, task_id: int, score: float, stats: dict[str, Any] | None = None) -> None:
        """Update mechanic tracking based on episode stats.

        Args:
            task_id: Task identifier
            score: Episode score (not used directly)
            stats: Episode stats dictionary containing mechanic usage info
        """
        if stats is None:
            return

        graduated_this_update = []

        for m in self._mechanics:
            state = self._states[m.name]
            if not state.active:
                continue

            # Measure usage
            usage = m.use_amount(stats)

            # Update EMA
            state.recent_usage = (1 - self.hypers.ema_alpha) * state.recent_usage + self.hypers.ema_alpha * usage

            # Check graduation
            if state.recent_usage >= m.threshold:
                state.graduated = True
                state.active = False
                graduated_this_update.append(m.name)
                logger.info(f"Mechanic graduated: {m.name} (usage={state.recent_usage:.3f} >= threshold={m.threshold})")

        # Refill batch if needed
        if graduated_this_update:
            self._config_dirty = True
            self._select_next_batch()

    def on_task_created(self, task: CurriculumTask) -> None:
        """Handle task creation."""
        pass

    # === Stats and state ===

    def get_base_stats(self) -> dict[str, float]:
        """Get basic statistics."""
        graduated_count = sum(1 for s in self._states.values() if s.graduated)
        active_count = sum(1 for s in self._states.values() if s.active)

        return {
            "num_tasks": self.num_tasks,
            "mechanic/graduated_count": float(graduated_count),
            "mechanic/active_count": float(active_count),
            "mechanic/total_count": float(len(self._mechanics)),
        }

    def stats(self, prefix: str = "") -> dict[str, float]:
        """Return statistics for logging."""
        base = self.get_base_stats()

        # Add per-mechanic stats
        for name, state in self._states.items():
            base[f"mechanic/usage/{name}"] = state.recent_usage
            base[f"mechanic/graduated/{name}"] = float(state.graduated)
            base[f"mechanic/active/{name}"] = float(state.active)

        if prefix:
            base = {f"{prefix}{k}": v for k, v in base.items()}

        return base

    def get_state(self) -> dict[str, Any]:
        """Get algorithm state for checkpointing."""
        return {
            "type": self.hypers.algorithm_type(),
            "states": {
                name: {
                    "graduated": state.graduated,
                    "active": state.active,
                    "recent_usage": state.recent_usage,
                }
                for name, state in self._states.items()
            },
        }

    def load_state(self, state: dict[str, Any]) -> None:
        """Load algorithm state from checkpoint."""
        if "states" in state:
            for name, saved_state in state["states"].items():
                if name in self._states:
                    self._states[name].graduated = saved_state.get("graduated", False)
                    self._states[name].active = saved_state.get("active", False)
                    self._states[name].recent_usage = saved_state.get("recent_usage", 0.0)
            self._config_dirty = True

    # === Helper properties ===

    @property
    def graduated_mechanics(self) -> list[str]:
        """Get names of graduated mechanics."""
        return [name for name, state in self._states.items() if state.graduated]

    @property
    def active_mechanics(self) -> list[str]:
        """Get names of active mechanics."""
        return [name for name, state in self._states.items() if state.active]

    @property
    def all_graduated(self) -> bool:
        """Check if all mechanics have graduated."""
        return all(state.graduated for state in self._states.values())
