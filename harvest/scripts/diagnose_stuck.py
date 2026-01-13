#!/usr/bin/env python3
"""Diagnostic script to understand why harvest policy gets stuck."""

import sys

from parallel_eval import quick_eval
from rich.console import Console

console = Console()


def run_diagnostic(seeds: list[int]) -> dict[str, int | float | bool]:
    """Run harvest policy diagnostics across multiple seeds."""

    console.print("[bold cyan]Harvest Policy Diagnostic[/bold cyan]")
    console.print(f"[yellow]Testing {len(seeds)} seeds in parallel[/yellow]\n")

    # Run evaluations in parallel
    results, stats = quick_eval(
        mission_names=["training_facility.harvest"],
        seeds=seeds,
        console=console,
    )

    mission_stats = stats.get("training_facility.harvest")
    if not mission_stats:
        return {"success": False, "hearts_scored": 0, "seeds_tested": len(seeds)}

    # Analyze results per seed
    for result in results:
        seed = result.task.seed
        if result.success and result.hearts_gained > 0:
            console.print(
                f"[green]✓ Seed {seed}: {result.hearts_gained:.0f} hearts[/green]"
            )
        else:
            console.print(f"[red]✗ Seed {seed}: 0 hearts[/red]")

    return {
        "success": mission_stats.successful_seeds > 0,
        "hearts_scored": int(mission_stats.avg_hearts * mission_stats.seeds_tested),
        "seeds_tested": mission_stats.seeds_tested,
        "success_rate": mission_stats.success_rate,
    }


if __name__ == "__main__":
    seeds_to_test = [42, 123, 456, 789, 999]

    console.print("=" * 80)
    result = run_diagnostic(seeds=seeds_to_test)
    console.print("=" * 80)

    # Summary
    console.print("\n[bold cyan]SUMMARY ACROSS ALL SEEDS:[/bold cyan]")
    successes = int(result["success_rate"] * result["seeds_tested"])
    total = result["seeds_tested"]
    total_hearts = result["hearts_scored"]

    console.print(
        f"  Success rate: {successes}/{total} ({100*result['success_rate']:.0f}%)"
    )
    console.print(f"  Total hearts: {total_hearts}")
    console.print(f"  Average hearts per episode: {total_hearts/total:.1f}")

    if result["success"]:
        console.print(
            "\n[bold green]✓ Policy can score hearts on randomized maps![/bold green]"
        )
    else:
        console.print("\n[bold red]✗ Policy fails on all tested seeds[/bold red]")

    sys.exit(0 if result["success"] else 1)
