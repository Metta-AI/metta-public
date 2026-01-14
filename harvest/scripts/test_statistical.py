#!/usr/bin/env python3
"""Statistical evaluation - run each seed multiple times and average results."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from collections import defaultdict

from rich.console import Console

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec

console = Console()


def main():
    seeds = [42, 142, 242]
    runs_per_seed = 5

    console.print(f"[bold cyan]Running {runs_per_seed} trials per seed for statistical analysis[/bold cyan]\n")

    # Collect results
    results_by_seed = defaultdict(list)

    for seed in seeds:
        console.print(f"[bold]Testing seed {seed}...[/bold]")

        for run in range(runs_per_seed):
            console.print(f"  Run {run + 1}/{runs_per_seed}...", end=" ")

            name, config, _ = get_mission("machina_1.open_world")
            policy_spec = PolicySpec(class_path="harvest.harvest_policy.HarvestPolicy", data_path=None)

            results = evaluate(
                console=Console(quiet=True),
                missions=[(name, config)],
                policy_specs=[policy_spec],
                proportions=[1.0],
                episodes=1,
                action_timeout_ms=1000,
                seed=seed,
                output_format=None,
            )

            if results and results[0] and results[0].policy_summaries:
                metrics = results[0].policy_summaries[0].avg_agent_metrics
                failed_moves = metrics.get("action.move.failed", 0)
                hearts = metrics.get("hearts.gained", 0)
                results_by_seed[seed].append({"failed_moves": failed_moves, "hearts": hearts})
                console.print(f"failed_moves={failed_moves:.0f}, hearts={hearts:.0f}")
            else:
                console.print("[red]FAILED[/red]")

        console.print()

    # Print statistics
    console.print("\n[bold cyan]Statistical Summary:[/bold cyan]\n")

    for seed in seeds:
        runs = results_by_seed[seed]
        if not runs:
            continue

        failed_moves_list = [r["failed_moves"] for r in runs]
        hearts_list = [r["hearts"] for r in runs]

        avg_failed = sum(failed_moves_list) / len(failed_moves_list)
        min_failed = min(failed_moves_list)
        max_failed = max(failed_moves_list)

        avg_hearts = sum(hearts_list) / len(hearts_list)

        console.print(f"[bold]Seed {seed}:[/bold]")
        console.print(f"  Failed moves: avg={avg_failed:.0f}, min={min_failed:.0f}, max={max_failed:.0f}")
        console.print(f"  Hearts gained: avg={avg_hearts:.1f}")
        console.print(f"  Variance: {max_failed - min_failed:.0f} moves\n")


if __name__ == "__main__":
    main()
