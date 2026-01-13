#!/usr/bin/env python3
"""Diagnose machina_1.open_world issues using parallel evaluation."""

import logging

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s - %(name)s - %(message)s",
)

console = Console()


def main():
    console.print("[bold cyan]Diagnosing machina_1.open_world[/bold cyan]\n")

    console.print("[bold]Running 1 episode...[/bold]\n")

    # Run evaluation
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
        console.print(f"[red]Evaluation failed: {result.error}[/red]")
        return

    summary = result.summary
    if not summary or not summary.policy_summaries:
        console.print("[red]No policy summaries[/red]")
        return

    stats = summary.policy_summaries[0].avg_agent_metrics

    console.print("\n[bold cyan]Key Metrics:[/bold cyan]")
    console.print(f"  Hearts gained: {stats.get('heart.gained', 0):.1f}")
    console.print(
        f"  Hearts deposited: {stats.get('chest.heart.deposited_by_agent', 0):.1f}"
    )
    console.print(f"  Carbon: {stats.get('carbon.amount', 0):.0f}")
    console.print(f"  Oxygen: {stats.get('oxygen.amount', 0):.0f}")
    console.print(f"  Germanium: {stats.get('germanium.amount', 0):.0f}")
    console.print(f"  Silicon: {stats.get('silicon.amount', 0):.0f}")
    console.print(f"  Move success: {stats.get('action.move.success', 0):.0f}")
    console.print(f"  Move failed: {stats.get('action.move.failed', 0):.0f}")
    console.print(
        f"  Max stuck steps: {stats.get('status.max_steps_without_motion', 0):.0f}"
    )


if __name__ == "__main__":
    main()
