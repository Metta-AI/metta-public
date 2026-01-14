"""Task and Method base classes for HTN planning.

Provides the foundational abstractions for hierarchical task decomposition.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from harvest.state import HarvestState


class TaskStatus(Enum):
    """Status of a task in the plan."""

    PENDING = auto()  # Not yet started
    RUNNING = auto()  # Currently executing
    SUCCEEDED = auto()  # Completed successfully
    FAILED = auto()  # Failed (may retry or replan)
    BLOCKED = auto()  # Cannot proceed (precondition not met)


@dataclass
class TaskContext:
    """Context passed to tasks during execution.

    Contains everything a task needs to make decisions and take actions.
    """

    state: HarvestState
    step_count: int = 0

    # Cached world knowledge (updated by planner)
    known_extractors: dict[str, list[tuple[int, int]]] = field(default_factory=dict)
    station_positions: dict[str, tuple[int, int] | None] = field(default_factory=dict)

    # Execution hints
    allow_replan: bool = True
    max_retries: int = 3


class Task(ABC):
    """Base class for all tasks in the HTN hierarchy.

    Tasks can be either primitive (directly executable) or compound
    (must be decomposed into subtasks).
    """

    def __init__(self, name: str, priority: int = 0):
        """Initialize task.

        Args:
            name: Human-readable task name
            priority: Higher priority tasks are executed first
        """
        self.name = name
        self.priority = priority
        self.status = TaskStatus.PENDING
        self.retries = 0

    @abstractmethod
    def is_primitive(self) -> bool:
        """Return True if this task can be directly executed."""
        pass

    @abstractmethod
    def is_applicable(self, context: TaskContext) -> bool:
        """Check if this task can be attempted in current state.

        Args:
            context: Current execution context

        Returns:
            True if preconditions are met
        """
        pass

    def reset(self) -> None:
        """Reset task to initial state for retry."""
        self.status = TaskStatus.PENDING
        self.retries = 0

    def __repr__(self) -> str:
        return f"{self.__class__.__name__}({self.name}, status={self.status.name})"


class PrimitiveTask(Task):
    """A task that can be directly executed as a single action.

    Primitive tasks are the leaves of the task hierarchy.
    They produce actual game actions (move, use, noop).
    """

    def is_primitive(self) -> bool:
        return True

    @abstractmethod
    def execute(self, context: TaskContext) -> tuple[str, TaskStatus]:
        """Execute this primitive task.

        Args:
            context: Current execution context

        Returns:
            Tuple of (action_name, new_status)
            action_name is like "north", "south", "noop", etc.
        """
        pass

    def is_complete(self, context: TaskContext) -> bool:
        """Check if this task has achieved its goal.

        For most primitives, execution == completion.
        Override for tasks that span multiple steps.

        Args:
            context: Current execution context

        Returns:
            True if task goal is achieved
        """
        return self.status == TaskStatus.SUCCEEDED


class CompoundTask(Task):
    """A task that must be decomposed into subtasks.

    Compound tasks have one or more methods (ways to achieve the goal).
    The planner selects the best applicable method.
    """

    def __init__(self, name: str, priority: int = 0):
        super().__init__(name, priority)
        self._methods: list[Method] = []

    def is_primitive(self) -> bool:
        return False

    def add_method(self, method: Method) -> None:
        """Add a decomposition method.

        Args:
            method: Method to add
        """
        self._methods.append(method)

    def get_methods(self) -> list[Method]:
        """Get all registered methods."""
        return self._methods

    def get_applicable_methods(self, context: TaskContext) -> list[Method]:
        """Get methods whose preconditions are satisfied.

        Args:
            context: Current execution context

        Returns:
            List of applicable methods, sorted by priority
        """
        applicable = [m for m in self._methods if m.is_applicable(context)]
        applicable.sort(key=lambda m: -m.priority)
        return applicable


@dataclass
class Method:
    """A way to decompose a compound task into subtasks.

    Each method has:
    - Preconditions (when it's applicable)
    - Subtasks (how to achieve the parent task)
    - Priority (which method to prefer when multiple apply)
    """

    name: str
    priority: int = 0

    def is_applicable(self, context: TaskContext) -> bool:
        """Check if this method's preconditions are met.

        Override in subclasses for specific preconditions.

        Args:
            context: Current execution context

        Returns:
            True if method can be used
        """
        return True

    def decompose(self, context: TaskContext) -> list[Task]:
        """Decompose into subtasks.

        Override in subclasses to provide actual decomposition.

        Args:
            context: Current execution context

        Returns:
            List of subtasks to achieve parent task
        """
        return []


# ============================================================================
# Concrete Primitive Tasks
# ============================================================================


class MoveTask(PrimitiveTask):
    """Move in a specific direction."""

    def __init__(self, direction: str):
        """Initialize move task.

        Args:
            direction: "north", "south", "east", or "west"
        """
        super().__init__(f"move_{direction}")
        self.direction = direction

    def is_applicable(self, context: TaskContext) -> bool:
        # Can always attempt to move (may fail if blocked)
        return True

    def execute(self, context: TaskContext) -> tuple[str, TaskStatus]:
        self.status = TaskStatus.SUCCEEDED
        return self.direction, TaskStatus.SUCCEEDED


class UseObjectTask(PrimitiveTask):
    """Use an object at the current position."""

    def __init__(self, object_type: str = "any"):
        """Initialize use task.

        Args:
            object_type: Type of object to use (for logging)
        """
        super().__init__(f"use_{object_type}")
        self.object_type = object_type

    def is_applicable(self, context: TaskContext) -> bool:
        # Should be at an object to use it
        # Actual check happens in higher-level task
        return True

    def execute(self, context: TaskContext) -> tuple[str, TaskStatus]:
        self.status = TaskStatus.SUCCEEDED
        return "noop", TaskStatus.SUCCEEDED  # Using is automatic when adjacent


class WaitTask(PrimitiveTask):
    """Wait one step (noop)."""

    def __init__(self, reason: str = ""):
        super().__init__("wait" + (f"_{reason}" if reason else ""))
        self.reason = reason

    def is_applicable(self, context: TaskContext) -> bool:
        return True

    def execute(self, context: TaskContext) -> tuple[str, TaskStatus]:
        self.status = TaskStatus.SUCCEEDED
        return "noop", TaskStatus.SUCCEEDED


# ============================================================================
# Navigation Tasks
# ============================================================================


class NavigateToTask(CompoundTask):
    """Navigate to a specific position."""

    def __init__(self, target: tuple[int, int], target_name: str = "target"):
        """Initialize navigation task.

        Args:
            target: (row, col) destination
            target_name: Human-readable name for logging
        """
        super().__init__(f"navigate_to_{target_name}")
        self.target = target
        self.target_name = target_name

        # Add default method
        self.add_method(PathFollowMethod(target))

    def is_applicable(self, context: TaskContext) -> bool:
        # Can always attempt navigation
        return True


class PathFollowMethod(Method):
    """Navigate by following a path from pathfinder."""

    def __init__(self, target: tuple[int, int]):
        super().__init__("path_follow", priority=10)
        self.target = target
        self._path: list[str] | None = None

    def is_applicable(self, context: TaskContext) -> bool:
        # Need to know current position
        return context.state is not None

    def decompose(self, context: TaskContext) -> list[Task]:
        """Decompose into sequence of move tasks.

        Note: Actual pathfinding happens in the planner, not here.
        This method assumes a path will be computed externally.
        """
        # Return empty - planner will compute path and inject moves
        return []


# ============================================================================
# Resource Gathering Tasks
# ============================================================================


class GatherResourceTask(CompoundTask):
    """Gather a specific resource type."""

    def __init__(self, resource_type: str, amount: int = 1):
        """Initialize gather task.

        Args:
            resource_type: "carbon", "oxygen", "germanium", or "silicon"
            amount: Amount to gather
        """
        super().__init__(f"gather_{resource_type}")
        self.resource_type = resource_type
        self.amount = amount

        # Add methods for different gathering strategies
        self.add_method(NearestExtractorMethod(resource_type))

    def is_applicable(self, context: TaskContext) -> bool:
        # Check if we still need this resource
        state = context.state
        if state.discovery.heart_recipe is None:
            return True  # Don't know recipe yet, gather anything

        needed = state.discovery.heart_recipe.get(self.resource_type, 0)
        current = getattr(state, self.resource_type, 0)
        return current < needed


class NearestExtractorMethod(Method):
    """Gather by going to nearest known extractor."""

    def __init__(self, resource_type: str):
        super().__init__(f"nearest_{resource_type}_extractor", priority=10)
        self.resource_type = resource_type

    def is_applicable(self, context: TaskContext) -> bool:
        # Need to know at least one extractor
        extractors = context.state.discovery.extractors.get(self.resource_type, [])
        return len(extractors) > 0

    def decompose(self, context: TaskContext) -> list[Task]:
        """Decompose into navigate + use."""
        extractors = context.state.discovery.extractors.get(self.resource_type, [])
        if not extractors:
            return []

        # Find nearest extractor
        current_pos = (context.state.row, context.state.col)
        nearest = min(
            extractors,
            key=lambda e: abs(e.position[0] - current_pos[0]) + abs(e.position[1] - current_pos[1]),
        )

        return [
            NavigateToTask(nearest.position, f"{self.resource_type}_extractor"),
            UseObjectTask(f"{self.resource_type}_extractor"),
        ]
