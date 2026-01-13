#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on the actual harvest mission using parallel execution."""

import logging

from parallel_eval import quick_eval
from rich.console import Console

logging.basicConfig(level=logging.INFO)

console = Console()


def main():
    console.print(
        "[bold cyan]HarvestPolicy on training_facility.harvest (Parallel)[/bold cyan]\n"
    )

    console.print("[bold]Running 3 episodes in parallel...[/bold]\n")

    # Run 3 episodes with different seeds
    results, stats = quick_eval(
        mission_names=["training_facility.harvest"],
        seeds=[42, 142, 242],
        console=console,
    )

    console.print("\n[bold green]✓ Evaluation complete![/bold green]")

    mission_stats = stats.get("training_facility.harvest")
    if mission_stats:
        console.print(f"\nSeeds tested: {mission_stats.seeds_tested}")

        console.print("\n[bold]Key Metrics:[/bold]")
        # Get detailed metrics from results
        for result in results:
            if result.success and result.summary and result.summary.policy_summaries:
                metrics = result.summary.policy_summaries[0].avg_agent_metrics
                console.print(f"\nSeed {result.task.seed}:")
                metric_keys = [
                    "carbon.amount",
                    "oxygen.amount",
                    "germanium.amount",
                    "silicon.amount",
                    "heart.amount",
                    "heart.gained",
                ]
                for key in metric_keys:
                    if key in metrics:
                        console.print(f"  {key}: {metrics[key]:.2f}")


if __name__ == "__main__":
    main()
