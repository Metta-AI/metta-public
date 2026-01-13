#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on key ALB missions using parallel execution."""

from parallel_eval import (
    EvalTask,
    aggregate_results_by_mission,
    compute_mission_stats,
    parallel_evaluate,
)
from rich.console import Console

# Key representative missions from ALB
KEY_MISSIONS = [
    "training_facility.harvest",
    "training_facility.vibe_check",
    "training_facility.repair",
    "machina_1.open_world",
]

EPISODES = 3
SEED = 42


def main():
    console = Console()

    console.print(
        "[bold cyan]HarvestPolicy Quick ALB Evaluation (Parallel)[/bold cyan]"
    )
    console.print(
        f"[yellow]Testing {len(KEY_MISSIONS)} missions × {EPISODES} episodes "
        f"= {len(KEY_MISSIONS) * EPISODES} parallel tasks[/yellow]\n"
    )

    # Create one task per mission-episode combination for maximum parallelism
    tasks = []
    for mission_name in KEY_MISSIONS:
        for ep in range(EPISODES):
            tasks.append(
                EvalTask(
                    mission_name=mission_name,
                    display_name=mission_name,
                    seed=SEED + ep * 100,  # Different seed per episode
                    episodes=1,
                    policy_class_path="harvest.harvest_policy.HarvestPolicy",
                    action_timeout_ms=1000,
                )
            )

    # Run all evaluations in parallel
    results = parallel_evaluate(tasks, console=console, show_progress=True)

    # Aggregate results by mission
    by_mission = aggregate_results_by_mission(results)

    console.print("\n[bold cyan]Results Summary:[/bold cyan]")
    total_reward = 0.0
    for mission_name in KEY_MISSIONS:
        mission_results = by_mission.get(mission_name, [])
        stats = compute_mission_stats(mission_name, mission_results)

        console.print(f"\n[bold]{mission_name}[/bold]")
        console.print(f"  Reward: {stats.avg_reward:.2f}")
        console.print(f"  Hearts gained: {stats.avg_hearts:.1f}")

        # Get deposited hearts from successful results
        deposited = [r.hearts_deposited for r in mission_results if r.success]
        avg_deposited = sum(deposited) / len(deposited) if deposited else 0
        console.print(f"  Hearts deposited: {avg_deposited:.1f}")

        total_reward += stats.avg_reward

    avg_score = total_reward / len(KEY_MISSIONS) if KEY_MISSIONS else 0
    console.print(f"\n[bold]Average Score: {avg_score:.2f}[/bold]")


if __name__ == "__main__":
    main()
