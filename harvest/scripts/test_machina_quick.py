#!/usr/bin/env python3
"""Quick test of machina_1.open_world using parallel evaluation."""

import logging

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(level=logging.WARNING)

console = Console()


def main():
    console.print("[bold cyan]Testing machina_1.open_world[/bold cyan]\n")

    console.print("Running 1 episode...\n")

    # Run single evaluation
    results, _ = quick_eval(
        mission_names=["machina_1.open_world"],
        seeds=[42],
        console=console,
    )

    if not results:
        console.print("[red]No results[/red]")
        return

    result = results[0]

    if not result.success:
        console.print(f"[red]Failed: {result.error}[/red]")
        return

    summary = result.summary
    if not summary or not summary.policy_summaries:
        console.print("[red]No policy summaries[/red]")
        return

    stats = summary.policy_summaries[0].avg_agent_metrics

    console.print("\n[bold cyan]Results:[/bold cyan]")
    console.print(
        f"  Hearts deposited: {stats.get('chest.heart.deposited_by_agent', 0):.1f}"
    )
    console.print(f"  Move success: {stats.get('action.move.success', 0):.0f}")
    console.print(f"  Move failed: {stats.get('action.move.failed', 0):.0f}")
    console.print(
        f"  Max stuck steps: {stats.get('status.max_steps_without_motion', 0):.0f}"
    )

    hearts = stats.get("chest.heart.deposited_by_agent", 0)
    if hearts >= 1.0:
        console.print("\n[green]✓ PASS[/green]")
    else:
        console.print("\n[red]✗ FAIL[/red]")


if __name__ == "__main__":
    main()
