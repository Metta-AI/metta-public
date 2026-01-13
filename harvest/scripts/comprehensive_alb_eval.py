#!/usr/bin/env python3
"""Comprehensive evaluation of HarvestPolicy across all major ALB missions using parallel execution."""

from parallel_eval import (
    HARVEST_POLICY_CLASS,
    EvalTask,
    aggregate_results_by_mission,
    compute_mission_stats,
    create_results_table,
    parallel_evaluate,
    print_failure_analysis,
)
from rich.console import Console

# Comprehensive mission list across all ALB sites
MISSION_LIST = [
    # Training Facility (13x13, 1-4 agents)
    "training_facility.harvest",
    "training_facility.vibe_check",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    # Machina 1 (88x88, 1-20 agents)
    "machina_1.open_world",
    "machina_1.open_world_with_chests",
    "machina_1.balanced_corners",
    "machina_1.open_world_shared_rewards",
    # Hello World (100x100, 1-20 agents)
    "hello_world.open_world",
    "hello_world.easy_hearts_hello_world",
    "hello_world.hello_world_unclip",
]

EPISODES = 3
SEED = 42


def main():
    console = Console()

    total_tasks = len(MISSION_LIST) * EPISODES
    console.print(
        "[bold cyan]HarvestPolicy Comprehensive ALB Evaluation (Parallel)[/bold cyan]"
    )
    console.print(
        f"[yellow]Testing {len(MISSION_LIST)} missions × {EPISODES} episodes "
        f"= {total_tasks} parallel tasks[/yellow]\n"
    )

    # Create tasks for all mission-episode combinations
    tasks = []
    for mission_name in MISSION_LIST:
        for ep in range(EPISODES):
            tasks.append(
                EvalTask(
                    mission_name=mission_name,
                    display_name=mission_name,
                    seed=SEED + ep * 100,
                    episodes=1,
                    policy_class_path=HARVEST_POLICY_CLASS,
                )
            )

    # Run all evaluations in parallel
    results = parallel_evaluate(tasks, console=console, show_progress=True)

    # Aggregate results by mission
    by_mission = aggregate_results_by_mission(results)

    # Compute stats and build table
    console.print("\n[bold cyan]Results Summary:[/bold cyan]\n")

    table = create_results_table(
        [
            ("Mission", "left", "cyan"),
            ("Reward", "right", "green"),
            ("Hearts", "right", "yellow"),
            ("Success", "center", ""),
        ]
    )

    all_stats = []
    total_reward = 0.0
    successful_missions = 0

    for mission_name in MISSION_LIST:
        mission_results = by_mission.get(mission_name, [])
        if not mission_results:
            table.add_row(mission_name, "N/A", "N/A", "[red]ERROR[/red]")
            continue

        stats = compute_mission_stats(mission_name, mission_results)
        all_stats.append(stats)

        # Calculate success (reward > 0 and hearts deposited > 0)
        deposited = [r.hearts_deposited for r in mission_results if r.success]
        avg_deposited = sum(deposited) / len(deposited) if deposited else 0

        success = stats.avg_reward > 0 and avg_deposited > 0
        if success:
            successful_missions += 1

        total_reward += stats.avg_reward

        table.add_row(
            mission_name,
            f"{stats.avg_reward:.2f}",
            f"{avg_deposited:.1f}",
            "[green]✓[/green]" if success else "[red]✗[/red]",
        )

    console.print(table)

    # Summary statistics
    avg_reward = total_reward / len(MISSION_LIST) if MISSION_LIST else 0
    success_rate = (
        (successful_missions / len(MISSION_LIST) * 100) if MISSION_LIST else 0
    )

    console.print("\n[bold]Overall Performance:[/bold]")
    console.print(f"  Average Reward: {avg_reward:.2f}")
    console.print(
        f"  Success Rate: {success_rate:.1f}% ({successful_missions}/{len(MISSION_LIST)} missions)"
    )

    # Failure analysis
    print_failure_analysis(all_stats, console)


if __name__ == "__main__":
    main()
