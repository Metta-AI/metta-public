#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on machina_1 using parallel execution."""

import logging

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(level=logging.WARNING)

console = Console()


def main():
    console.print("[bold cyan]HarvestPolicy machina_1 Quick Evaluation (Parallel)[/bold cyan]\n")

    console.print("[bold]Running 6 episodes in parallel...[/bold]\n")

    # Run 6 episodes with different seeds
    results, stats = quick_eval(
        mission_names=["machina_1.open_world"],
        seeds=[42, 142, 242, 342, 442, 542],
        console=console,
    )

    # Print detailed analysis
    console.print("\n[bold cyan]Performance Analysis:[/bold cyan]")

    mission_stats = stats.get("machina_1.open_world")
    if mission_stats:
        console.print(f"Average Reward: {mission_stats.avg_reward:.2f}")
        console.print(f"Success Rate: {mission_stats.success_rate * 100:.0f}%")

        # Print per-seed metrics
        for result in results:
            console.print(f"\n[bold]Seed {result.task.seed} Metrics:[/bold]")
            if not result.success:
                console.print(f"  [red]Run failed: {result.error}[/red]")
            elif not result.summary:
                console.print("  [yellow]No summary available[/yellow]")
            elif not result.summary.policy_summaries:
                console.print("  [yellow]No policy summaries available[/yellow]")
            else:
                metrics = result.summary.policy_summaries[0].avg_agent_metrics
                for key, value in sorted(metrics.items()):
                    console.print(f"  {key}: {value:.2f}")


if __name__ == "__main__":
    main()
