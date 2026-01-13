"""HTN (Hierarchical Task Network) planning for harvest agents.

This module provides structured task decomposition for the harvest mission,
replacing implicit phase-based logic with explicit task hierarchies.

Key concepts:
- Task: A goal to achieve (primitive or compound)
- Method: A way to decompose a compound task into subtasks
- Operator: A primitive action that changes world state
- Plan: A sequence of primitive tasks to execute

Task Hierarchy for Harvest:
    complete_mission
    ├── gather_all_resources
    │   ├── gather_resource(carbon)
    │   ├── gather_resource(oxygen)
    │   ├── gather_resource(germanium)
    │   └── gather_resource(silicon)
    ├── craft_heart
    │   ├── navigate_to(assembler)
    │   └── use_assembler
    ├── deliver_heart
    │   ├── navigate_to(chest)
    │   └── deposit
    └── recharge_energy (inserted when energy low)
        ├── navigate_to(charger)
        └── use_charger

Benefits over phase-based approach:
- Explicit task structure (easier to debug and extend)
- Plan caching (reuse plans when state is similar)
- Interruptible (can pause mid-plan for urgent tasks)
- Composable (methods can be mixed and matched)
"""

from .planner import HTNPlanner, Plan, PlanStatus
from .task import CompoundTask, Method, PrimitiveTask, Task, TaskStatus

__all__ = [
    "HTNPlanner",
    "Plan",
    "PlanStatus",
    "Task",
    "TaskStatus",
    "PrimitiveTask",
    "CompoundTask",
    "Method",
]
