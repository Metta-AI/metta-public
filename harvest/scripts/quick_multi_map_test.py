#!/usr/bin/env python3
"""Quick test across multiple maps using parallel execution."""

import logging

from parallel_eval import create_results_table, quick_eval
from rich.console import Console

logging.basicConfig(level=logging.ERROR)

# Core maps to test
MAPS_TO_TEST = [
    "training_facility.harvest",
    "hello_world.open_world",
    "machina_1.open_world",
]

DISPLAY_NAMES = {
    "training_facility.harvest": "Training Facility",
    "hello_world.open_world": "Hello World",
    "machina_1.open_world": "Machina 1",
}


def main():
    console = Console()

    console.print("[bold cyan]QUICK MULTI-MAP TEST (Parallel)[/bold cyan]")
    console.print(f"[yellow]Testing {len(MAPS_TO_TEST)} maps in parallel[/yellow]\n")

    # Run parallel evaluation
    _, stats = quick_eval(
        mission_names=MAPS_TO_TEST,
        seeds=[100],
        console=console,
    )

    # Build results table
    console.print("\n[bold cyan]RESULTS:[/bold cyan]")

    table = create_results_table(
        [
            ("Map", "left", ""),
            ("Hearts", "right", "yellow"),
            ("Status", "center", ""),
        ]
    )

    for mission_name in MAPS_TO_TEST:
        display_name = DISPLAY_NAMES.get(mission_name, mission_name)
        mission_stats = stats.get(mission_name)

        if mission_stats:
            hearts = f"{mission_stats.avg_hearts:.0f}"
            status = (
                "[green]✓ PASS[/green]"
                if mission_stats.avg_hearts > 0
                else "[red]✗ FAIL[/red]"
            )
        else:
            hearts = "0"
            status = "[red]✗ FAIL[/red]"

        table.add_row(display_name, hearts, status)

    console.print(table)

    # Summary
    successes = sum(1 for s in stats.values() if s.avg_hearts > 0)
    pct = 100 * successes / len(MAPS_TO_TEST)
    console.print(
        f"\n[bold]Success rate: {successes}/{len(MAPS_TO_TEST)} maps ({pct:.0f}%)[/bold]"
    )

    # Failure analysis
    failing = [
        DISPLAY_NAMES.get(name, name) for name, s in stats.items() if s.avg_hearts == 0
    ]
    if failing:
        console.print("\n[bold cyan]FAILURE ANALYSIS:[/bold cyan]")
        console.print("[red]Maps that failed to score hearts:[/red]")
        for name in failing:
            console.print(f"  • {name}")


if __name__ == "__main__":
    main()
