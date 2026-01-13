#!/usr/bin/env python3
"""Comprehensive test of harvest policy across all available maps using parallel execution."""

import logging
import sys

from parallel_eval import (
    EvalTask,
    aggregate_results_by_mission,
    compute_mission_stats,
    parallel_evaluate,
)
from rich.console import Console
from rich.table import Table

# Quiet logs
logging.basicConfig(level=logging.WARNING)

console = Console()

# All harvest-compatible missions to test
MISSIONS_TO_TEST = [
    # Training Facility missions
    ("training_facility.harvest", "Training Facility - Harvest"),
    (
        "training_facility.easy_hearts_training_facility",
        "Training Facility - Easy Hearts",
    ),
    # Hello World missions
    ("hello_world.open_world", "Hello World - Open World"),
    ("hello_world.easy_hearts_hello_world", "Hello World - Easy Hearts"),
    # Machina 1 missions
    ("machina_1.open_world", "Machina 1 - Open World"),
]

NUM_SEEDS = 3
SEEDS = [100, 200, 300]  # Seeds to test


def main():
    console.print("[bold]=" * 40)
    console.print("[bold cyan]COMPREHENSIVE HARVEST POLICY TEST (Parallel)[/bold cyan]")
    console.print("[bold]=" * 40)

    total_tasks = len(MISSIONS_TO_TEST) * NUM_SEEDS
    console.print(
        f"\n[yellow]Testing {len(MISSIONS_TO_TEST)} missions × {NUM_SEEDS} seeds "
        f"= {total_tasks} parallel tasks[/yellow]\n"
    )

    # Create all tasks upfront for maximum parallelism
    tasks = []
    for mission_name, display_name in MISSIONS_TO_TEST:
        for seed in SEEDS:
            tasks.append(
                EvalTask(
                    mission_name=mission_name,
                    display_name=display_name,
                    seed=seed,
                    episodes=1,
                    policy_class_path="harvest.harvest_policy.HarvestPolicy",
                    action_timeout_ms=1000,
                )
            )

    # Run all evaluations in parallel
    results = parallel_evaluate(tasks, console=console, show_progress=True)

    # Aggregate results by mission
    by_mission = aggregate_results_by_mission(results)

    # Compute stats for each mission
    all_stats = []
    for mission_name, display_name in MISSIONS_TO_TEST:
        mission_results = by_mission.get(mission_name, [])
        if mission_results:
            stats = compute_mission_stats(mission_name, mission_results)
            # Use the display name from the mission config
            stats.display_name = display_name
            all_stats.append(stats)
        else:
            # Create error stats for missions that failed to load
            from parallel_eval import MissionStats

            all_stats.append(
                MissionStats(
                    mission_name=mission_name,
                    display_name=display_name,
                    seeds_tested=0,
                    successful_seeds=0,
                    success_rate=0.0,
                    avg_hearts=0.0,
                    avg_reward=0.0,
                    hearts_per_seed=[],
                    errors=["Mission not found in results"],
                )
            )

    # Summary table
    console.print("\n\n[bold cyan]SUMMARY - ALL MAPS[/bold cyan]")
    console.print("=" * 80)

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Map", style="dim", width=35)
    table.add_column("Success Rate", justify="right")
    table.add_column("Avg Hearts", justify="right")
    table.add_column("Status", justify="center")

    for stats in all_stats:
        if stats.errors and not stats.seeds_tested:
            table.add_row(stats.display_name, "N/A", "N/A", "[red]ERROR[/red]")
        else:
            success_pct = f"{stats.success_rate * 100:.0f}%"
            avg_hearts = f"{stats.avg_hearts:.2f}"

            if stats.success_rate >= 0.67:
                status = "[green]✓ GOOD[/green]"
            elif stats.success_rate > 0:
                status = "[yellow]⚠ PARTIAL[/yellow]"
            else:
                status = "[red]✗ FAIL[/red]"

            table.add_row(stats.display_name, success_pct, avg_hearts, status)

    console.print(table)

    # Overall statistics
    valid_stats = [s for s in all_stats if s.seeds_tested > 0]
    if valid_stats:
        overall_success = sum(s.success_rate for s in valid_stats) / len(valid_stats)
        overall_hearts = sum(s.avg_hearts for s in valid_stats) / len(valid_stats)

        console.print("\n[bold]Overall Statistics:[/bold]")
        console.print(f"  Average success rate: {overall_success * 100:.1f}%")
        console.print(f"  Average hearts per episode: {overall_hearts:.2f}")

        # Recommendations
        console.print("\n[bold cyan]FAILURE ANALYSIS & RECOMMENDATIONS:[/bold cyan]")
        console.print("=" * 80)

        failing_maps = [s for s in valid_stats if s.success_rate < 0.67]
        if failing_maps:
            console.print("\n[bold red]Maps with <67% success rate:[/bold red]")
            for stats in failing_maps:
                console.print(
                    f"  • {stats.display_name}: "
                    f"{stats.success_rate * 100:.0f}% ({stats.avg_hearts:.2f} hearts)"
                )

        partial_maps = [s for s in valid_stats if 0 < s.success_rate < 0.67]
        if partial_maps:
            console.print("\n[bold yellow]Maps with partial success:[/bold yellow]")
            for stats in partial_maps:
                console.print(
                    f"  • {stats.display_name}: "
                    f"{stats.success_rate * 100:.0f}% ({stats.avg_hearts:.2f} hearts)"
                )

        good_maps = [s for s in valid_stats if s.success_rate >= 0.67]
        if good_maps:
            console.print("\n[bold green]Maps with good performance:[/bold green]")
            for stats in good_maps:
                console.print(
                    f"  • {stats.display_name}: "
                    f"{stats.success_rate * 100:.0f}% ({stats.avg_hearts:.2f} hearts)"
                )

        return 0 if overall_success >= 0.5 else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
