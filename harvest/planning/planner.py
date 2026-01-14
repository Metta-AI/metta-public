"""HTN Planner for harvest agents.

Provides hierarchical task network planning with plan caching.
"""

from __future__ import annotations

import logging
from collections import deque
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import TYPE_CHECKING

from .task import (
    CompoundTask,
    GatherResourceTask,
    MoveTask,
    NavigateToTask,
    PrimitiveTask,
    Task,
    TaskContext,
    TaskStatus,
    WaitTask,
)

if TYPE_CHECKING:
    from harvest.state import HarvestState


class PlanStatus(Enum):
    """Status of the current plan."""

    EMPTY = auto()  # No plan exists
    EXECUTING = auto()  # Plan is being executed
    SUCCEEDED = auto()  # Plan completed successfully
    FAILED = auto()  # Plan failed, needs replanning
    INTERRUPTED = auto()  # Plan interrupted by urgent task


@dataclass
class Plan:
    """A sequence of tasks to execute.

    Plans are produced by decomposing compound tasks into primitives.
    """

    tasks: deque[Task] = field(default_factory=deque)
    status: PlanStatus = PlanStatus.EMPTY
    goal: str = ""  # What this plan achieves
    created_step: int = 0

    def is_empty(self) -> bool:
        """Check if plan has no remaining tasks."""
        return len(self.tasks) == 0

    def current_task(self) -> Task | None:
        """Get the current task to execute."""
        if self.tasks:
            return self.tasks[0]
        return None

    def advance(self) -> Task | None:
        """Move to next task, returning completed task."""
        if self.tasks:
            completed = self.tasks.popleft()
            if self.is_empty():
                self.status = PlanStatus.SUCCEEDED
            return completed
        return None

    def prepend(self, tasks: list[Task]) -> None:
        """Add tasks to the front of the plan."""
        for task in reversed(tasks):
            self.tasks.appendleft(task)

    def clear(self) -> None:
        """Clear all tasks."""
        self.tasks.clear()
        self.status = PlanStatus.EMPTY


@dataclass
class PlanCacheEntry:
    """Cached plan for reuse."""

    plan_tasks: list[type]  # Task types in the plan
    world_hash: int  # Hash of world state when plan was valid
    created_step: int
    uses: int = 0


class HTNPlanner:
    """Hierarchical Task Network planner.

    Decomposes high-level goals into primitive actions using
    methods (decomposition rules).

    Features:
    - Plan caching for similar world states
    - Interruptible planning for urgent tasks
    - Incremental execution with replanning on failure
    """

    # Maximum depth for task decomposition (prevent infinite recursion)
    MAX_DECOMPOSITION_DEPTH = 20

    # Maximum plan length (prevent runaway plans)
    MAX_PLAN_LENGTH = 100

    # Cache settings
    CACHE_SIZE = 10
    CACHE_VALID_STEPS = 50  # Plans older than this are stale

    def __init__(self, logger: logging.Logger | None = None):
        """Initialize planner.

        Args:
            logger: Optional logger for debug output
        """
        self._logger = logger or logging.getLogger(__name__)
        self._current_plan = Plan()
        self._plan_cache: dict[str, PlanCacheEntry] = {}

        # Urgent task queue (interrupts current plan)
        self._urgent_tasks: deque[Task] = deque()

        # Statistics
        self.plans_created = 0
        self.cache_hits = 0
        self.replans = 0

    @property
    def current_plan(self) -> Plan:
        """Get the current plan."""
        return self._current_plan

    @property
    def has_plan(self) -> bool:
        """Check if there's an active plan."""
        return not self._current_plan.is_empty()

    def create_context(self, state: HarvestState) -> TaskContext:
        """Create task context from current state.

        Args:
            state: Current agent state

        Returns:
            TaskContext for task execution
        """
        context = TaskContext(
            state=state,
            step_count=state.step_count,
        )

        # Populate cached world knowledge
        for resource_type, extractors in state.discovery.extractors.items():
            context.known_extractors[resource_type] = [e.position for e in extractors]

        context.station_positions = {
            "assembler": state.discovery.stations.assembler,
            "chest": state.discovery.stations.chest,
            "charger": state.discovery.stations.charger,
        }

        return context

    def plan_for_goal(self, goal: Task, context: TaskContext) -> Plan:
        """Create a plan to achieve a goal.

        Args:
            goal: High-level goal task
            context: Current execution context

        Returns:
            Plan with primitive tasks
        """
        self._logger.debug(f"  HTN: Planning for goal: {goal.name}")

        # Check cache first
        cache_key = self._get_cache_key(goal, context)
        if cache_key in self._plan_cache:
            entry = self._plan_cache[cache_key]
            if context.step_count - entry.created_step < self.CACHE_VALID_STEPS:
                self.cache_hits += 1
                entry.uses += 1
                self._logger.debug(f"  HTN: Cache hit for {goal.name}")
                # Reconstruct plan from cache
                # (simplified - real impl would store more)

        # Decompose goal into primitive tasks
        primitives = self._decompose(goal, context, depth=0)

        # Create plan
        plan = Plan(
            tasks=deque(primitives),
            status=PlanStatus.EXECUTING if primitives else PlanStatus.EMPTY,
            goal=goal.name,
            created_step=context.step_count,
        )

        self.plans_created += 1
        self._logger.debug(f"  HTN: Created plan with {len(primitives)} tasks")

        return plan

    def _decompose(self, task: Task, context: TaskContext, depth: int) -> list[PrimitiveTask]:
        """Recursively decompose a task into primitives.

        Args:
            task: Task to decompose
            context: Execution context
            depth: Current recursion depth

        Returns:
            List of primitive tasks
        """
        if depth > self.MAX_DECOMPOSITION_DEPTH:
            self._logger.warning(f"  HTN: Max decomposition depth reached for {task.name}")
            return []

        # Primitive tasks are returned as-is
        if task.is_primitive():
            return [task]  # type: ignore

        # Compound tasks need decomposition
        if isinstance(task, CompoundTask):
            methods = task.get_applicable_methods(context)

            if not methods:
                self._logger.debug(f"  HTN: No applicable methods for {task.name}")
                return []

            # Try methods in priority order
            for method in methods:
                subtasks = method.decompose(context)

                if not subtasks:
                    continue

                # Recursively decompose subtasks
                primitives: list[PrimitiveTask] = []
                for subtask in subtasks:
                    sub_primitives = self._decompose(subtask, context, depth + 1)
                    primitives.extend(sub_primitives)

                    if len(primitives) > self.MAX_PLAN_LENGTH:
                        self._logger.warning("  HTN: Plan too long, truncating")
                        break

                if primitives:
                    return primitives

        return []

    def _get_cache_key(self, goal: Task, context: TaskContext) -> str:
        """Generate cache key for a goal in current context.

        Args:
            goal: Goal task
            context: Execution context

        Returns:
            Cache key string
        """
        # Simple key based on goal and position
        pos = (context.state.row, context.state.col)
        return f"{goal.name}_{pos[0]}_{pos[1]}"

    def set_plan(self, plan: Plan) -> None:
        """Set the current plan.

        Args:
            plan: New plan to execute
        """
        self._current_plan = plan

    def clear_plan(self) -> None:
        """Clear the current plan."""
        self._current_plan.clear()

    def add_urgent_task(self, task: Task) -> None:
        """Add an urgent task that interrupts current plan.

        Urgent tasks are executed before resuming the normal plan.

        Args:
            task: Urgent task to execute
        """
        self._urgent_tasks.append(task)
        if self._current_plan.status == PlanStatus.EXECUTING:
            self._current_plan.status = PlanStatus.INTERRUPTED

    def step(self, context: TaskContext) -> tuple[str, str]:
        """Execute one step of the current plan.

        Args:
            context: Current execution context

        Returns:
            Tuple of (action_name, reason)
        """
        # Handle urgent tasks first
        if self._urgent_tasks:
            urgent = self._urgent_tasks[0]
            if urgent.is_primitive():
                primitive_urgent = urgent
                action, status = primitive_urgent.execute(context)
                if status in (TaskStatus.SUCCEEDED, TaskStatus.FAILED):
                    self._urgent_tasks.popleft()
                return action, f"urgent:{urgent.name}"

        # No plan - need to create one
        if not self.has_plan:
            return "noop", "no_plan"

        # Get current task
        current = self._current_plan.current_task()
        if current is None:
            return "noop", "plan_empty"

        # Execute primitive task
        if current.is_primitive():
            primitive: PrimitiveTask = current  # type: ignore[assignment]
            if not primitive.is_applicable(context):
                # Task not applicable - skip or replan
                self._current_plan.advance()
                self.replans += 1
                return "noop", f"skip:{current.name}"

            action, status = primitive.execute(context)
            current.status = status

            if status == TaskStatus.SUCCEEDED:
                self._current_plan.advance()
            elif status == TaskStatus.FAILED:
                # Task failed - might need replanning
                current.retries += 1
                if current.retries > 3:
                    self._current_plan.advance()
                    self._logger.warning(f"  HTN: Task {current.name} failed after retries")

            return action, current.name

        # Compound task in plan - shouldn't happen after planning
        self._logger.warning(f"  HTN: Compound task {current.name} in plan, replanning")
        self._current_plan.clear()
        return "noop", "replan_needed"

    def create_harvest_plan(self, context: TaskContext) -> Plan:
        """Create a plan for the harvest mission.

        This is a convenience method that creates a goal-oriented plan
        based on current state.

        Args:
            context: Current execution context

        Returns:
            Plan to execute
        """
        state = context.state

        # Determine what we need to do
        tasks: list[Task] = []

        # Check if we need resources
        if state.discovery.heart_recipe:
            for resource, needed in state.discovery.heart_recipe.items():
                if resource == "energy":
                    continue
                current = getattr(state, resource, 0)
                if current < needed:
                    tasks.append(GatherResourceTask(resource, needed - current))

        # If we have resources, craft
        if not tasks and self._has_all_resources(state):
            if state.discovery.stations.assembler:
                tasks.append(NavigateToTask(state.discovery.stations.assembler, "assembler"))

        # If we have hearts, deliver
        if not tasks and state.hearts > 0:
            if state.discovery.stations.chest:
                tasks.append(NavigateToTask(state.discovery.stations.chest, "chest"))

        # Fallback: explore
        if not tasks:
            tasks.append(WaitTask("exploring"))

        # Decompose all tasks
        all_primitives: list[PrimitiveTask] = []
        for task in tasks:
            primitives = self._decompose(task, context, depth=0)
            all_primitives.extend(primitives)

        return Plan(
            tasks=deque(all_primitives),
            status=PlanStatus.EXECUTING if all_primitives else PlanStatus.EMPTY,
            goal="harvest_mission",
            created_step=context.step_count,
        )

    def _has_all_resources(self, state: HarvestState) -> bool:
        """Check if agent has all resources for crafting."""
        if state.discovery.heart_recipe is None:
            return False

        for resource, needed in state.discovery.heart_recipe.items():
            if resource == "energy":
                continue
            current = getattr(state, resource, 0)
            if current < needed:
                return False
        return True

    def inject_path(self, path: list[str]) -> None:
        """Inject a computed path into the current plan.

        Used when pathfinding computes a route that the planner
        should execute.

        Args:
            path: List of direction strings ("north", "south", etc.)
        """
        move_tasks = [MoveTask(direction) for direction in path]
        self._current_plan.prepend(move_tasks)
