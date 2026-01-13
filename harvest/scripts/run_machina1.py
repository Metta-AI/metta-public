#!/usr/bin/env python3
"""Run HarvestPolicy on machina_1.open_world for detailed testing."""

import logging
import sys

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)

console = Console()


def main():
    console.print("[bold cyan]HarvestPolicy on machina_1.open_world[/bold cyan]\n")

    # Run evaluation
    results, _ = quick_eval(
        mission_names=["machina_1.open_world"],
        seeds=[42],
        console=console,
    )

    if not results:
        console.print("[red]No results[/red]")
        return 1

    result = results[0]

    if not result.success:
        console.print(f"[red]Evaluation failed: {result.error}[/red]")
        return 1

    summary = result.summary
    if not summary or not summary.policy_summaries:
        console.print("[red]No policy summaries[/red]")
        return 1

    policy_stats = summary.policy_summaries[0].avg_agent_metrics

    # Print final stats
    console.print("\n" + "=" * 60)
    console.print("[bold]FINAL RESULTS[/bold]")
    console.print("=" * 60)

    console.print(f"Reward: {result.avg_reward:.2f}")
    console.print("\nInventory (final):")
    console.print(f"  Carbon:     {policy_stats.get('carbon.amount', 0):.0f}")
    console.print(f"  Oxygen:     {policy_stats.get('oxygen.amount', 0):.0f}")
    console.print(f"  Germanium:  {policy_stats.get('germanium.amount', 0):.0f}")
    console.print(f"  Silicon:    {policy_stats.get('silicon.amount', 0):.0f}")
    console.print(f"  Hearts:     {policy_stats.get('heart.amount', 0):.0f}")

    console.print("\nPerformance:")
    console.print(f"  Hearts gained:    {policy_stats.get('heart.gained', 0):.0f}")
    console.print(
        f"  Hearts deposited: {policy_stats.get('chest.heart.deposited_by_agent', 0):.0f}"
    )
    console.print(
        f"  Move success:     {policy_stats.get('action.move.success', 0):.0f}"
    )
    console.print(
        f"  Move failed:      {policy_stats.get('action.move.failed', 0):.0f}"
    )

    console.print("=" * 60)

    return 0


if __name__ == "__main__":
    sys.exit(main())
