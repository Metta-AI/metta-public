#!/usr/bin/env python3
"""Test the 4 key missions for harvest policy fixes using parallel execution."""

from parallel_eval import create_results_table, quick_eval
from rich.console import Console

# The 4 missions we care about
MISSIONS = [
    "training_facility.harvest",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    "machina_1.open_world",
]

EPISODES = 3
SEED = 42


def main():
    console = Console()

    total_tasks = len(MISSIONS) * EPISODES
    console.print("[bold cyan]Testing 4 Key Harvest Missions (Parallel)[/bold cyan]")
    console.print(
        f"[yellow]{len(MISSIONS)} missions × {EPISODES} episodes = {total_tasks} parallel tasks[/yellow]\n"
    )

    # Run parallel evaluation with multiple seeds (simulating episodes)
    seeds = [SEED + i * 100 for i in range(EPISODES)]
    _, stats = quick_eval(
        mission_names=MISSIONS,
        seeds=seeds,
        console=console,
    )

    # Results table
    console.print("\n[bold cyan]Results:[/bold cyan]\n")

    table = create_results_table(
        [
            ("Mission", "left", "cyan"),
            ("Hearts", "right", "yellow"),
            ("Status", "center", ""),
        ]
    )

    for mission_name in MISSIONS:
        mission_stats = stats.get(mission_name)

        if mission_stats:
            # Use hearts deposited as success metric
            avg_deposited = mission_stats.avg_hearts  # avg_hearts tracks heart.gained

            if avg_deposited >= 2.0:
                status = "[green]✓ PASS[/green]"
            elif avg_deposited > 0:
                status = "[yellow]~ PARTIAL[/yellow]"
            else:
                status = "[red]✗ FAIL[/red]"

            table.add_row(mission_name, f"{avg_deposited:.1f}", status)
        else:
            table.add_row(mission_name, "N/A", "[red]✗ ERROR[/red]")

    console.print(table)

    return 0


if __name__ == "__main__":
    exit(main())
