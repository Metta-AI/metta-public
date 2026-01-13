#!/usr/bin/env python3
"""Test if harvest policy can score at least one heart using parallel execution."""

import logging

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(level=logging.WARNING)

# Seeds to test
TEST_SEEDS = [100, 200, 300, 400, 500, 999, 1234, 5678]
MISSION = "training_facility.harvest"


def main():
    console = Console()

    console.print("[bold cyan]Testing Heart Scoring (Parallel)[/bold cyan]")
    console.print(
        f"[yellow]Testing {len(TEST_SEEDS)} seeds in parallel on {MISSION}[/yellow]\n"
    )

    # Run parallel evaluation across all seeds
    results, stats = quick_eval(
        mission_names=[MISSION],
        seeds=TEST_SEEDS,
        console=console,
    )

    # Analyze results
    console.print("\n[bold cyan]SUMMARY:[/bold cyan]")

    mission_stats = stats.get(MISSION)
    if mission_stats:
        successes = mission_stats.successful_seeds
        total = mission_stats.seeds_tested

        console.print(
            f"  Success rate: {successes}/{total} ({100*successes/total:.0f}%)"
        )

        # Find which seeds worked
        working_seeds = [
            r.task.seed for r in results if r.success and r.hearts_gained > 0
        ]

        if working_seeds:
            console.print(f"  Working seeds: {working_seeds}")
            console.print(
                "\n[bold green]✓ Policy CAN score hearts on some randomized maps![/bold green]"
            )
        else:
            console.print("\n[bold red]✗ Policy failed on all tested seeds[/bold red]")
    else:
        console.print("[red]Failed to get results[/red]")


if __name__ == "__main__":
    main()
