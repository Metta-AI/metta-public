#!/usr/bin/env python3
"""Sequential evaluation test to avoid multiprocessing issues."""

import logging

from rich.console import Console

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec

logging.basicConfig(level=logging.WARNING)
console = Console()

seeds = [42, 142, 242, 342, 442, 542]

console.print(f"[bold cyan]Testing {len(seeds)} seeds sequentially[/bold cyan]\n")

results = []
for seed in seeds:
    console.print(f"[dim]Running seed {seed}...[/dim]")

    name, config, _ = get_mission("machina_1.open_world")
    policy_spec = PolicySpec(class_path="harvest.harvest_policy.HarvestPolicy")

    try:
        eval_results = evaluate(
            console=Console(quiet=True),
            missions=[(name, config)],
            policy_specs=[policy_spec],
            proportions=[1.0],
            episodes=1,
            action_timeout_ms=1000,
            seed=seed,
            output_format=None,
        )

        if eval_results and eval_results[0].policy_summaries:
            hearts = eval_results[0].policy_summaries[0].avg_agent_metrics.get("heart.gained", 0.0)
            results.append((seed, hearts, True))
            console.print(f"  [green]✓[/green] Seed {seed}: {hearts:.0f} hearts")
        else:
            results.append((seed, 0, False))
            console.print(f"  [red]✗[/red] Seed {seed}: No results")

    except Exception as e:
        results.append((seed, 0, False))
        console.print(f"  [red]✗[/red] Seed {seed}: {e}")

# Summary
console.print("\n[bold]Summary:[/bold]")
successes = sum(1 for _, hearts, _ in results if hearts > 0)
console.print(f"  Success rate: {successes}/{len(seeds)} ({successes * 100 // len(seeds)}%)")
total_hearts = sum(hearts for _, hearts, _ in results)
console.print(f"  Average hearts: {total_hearts / len(seeds):.2f}")
