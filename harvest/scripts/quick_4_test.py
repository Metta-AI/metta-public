#!/usr/bin/env python3
"""Quick test of 4 key missions - 1 episode each using parallel execution."""

import logging

from parallel_eval import create_results_table, quick_eval
from rich.console import Console

logging.basicConfig(level=logging.WARNING)

MISSIONS = [
    "training_facility.harvest",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    "machina_1.open_world",
]


def main():
    console = Console()

    console.print("[bold cyan]Quick Test - 4 Key Missions (Parallel)[/bold cyan]")
    console.print(
        f"[yellow]{len(MISSIONS)} missions × 1 episode = {len(MISSIONS)} parallel tasks[/yellow]\n"
    )

    # Run parallel evaluation
    _, stats = quick_eval(
        mission_names=MISSIONS,
        seeds=[42],
        console=console,
    )

    # Results table
    console.print("\n[bold cyan]═══ RESULTS ═══[/bold cyan]\n")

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
            hearts = mission_stats.avg_hearts

            if hearts >= 1.0:
                status = "[green]✓ PASS[/green]"
            elif hearts > 0:
                status = "[yellow]~ PARTIAL[/yellow]"
            else:
                status = "[red]✗ FAIL[/red]"

            table.add_row(mission_name, f"{hearts:.1f}", status)
        else:
            table.add_row(mission_name, "N/A", "[red]✗ ERROR[/red]")

    console.print(table)
    console.print()

    return 0


if __name__ == "__main__":
    exit(main())
