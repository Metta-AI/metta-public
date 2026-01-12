#!/usr/bin/env python3
"""Test if harvest policy can score at least one heart."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

# Quiet logs
logging.basicConfig(level=logging.WARNING)

console = Console()

def test_heart_scoring(seed=100):
    """Test if agent can score hearts with given seed."""

    console.print(f"[bold cyan]Testing heart scoring (seed={seed})...[/bold cyan]\n")

    mission_name, mission_config, _ = get_mission('training_facility.harvest')

    policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    results = evaluate(
        console=console,
        missions=[(mission_name, mission_config)],
        policy_specs=[policy_spec],
        proportions=[1.0],
        episodes=1,
        action_timeout_ms=1000,
        seed=seed,
        output_format=None,
    )

    if results and results[0].policy_summaries:
        summary = results[0].policy_summaries[0]
        hearts_gained = summary.avg_agent_metrics.get('heart.gained', 0)

        console.print(f"\n[bold]Results for seed {seed}:[/bold]")
        console.print(f"  Hearts gained: {hearts_gained:.2f}")

        if hearts_gained > 0:
            console.print(f"[bold green]✓ SUCCESS: Scored {hearts_gained:.0f} heart(s)![/bold green]")
            return True
        else:
            console.print(f"[bold red]✗ FAILED: No hearts scored[/bold red]")
            return False

    return False

if __name__ == "__main__":
    # Try several seeds to find one that works
    test_seeds = [100, 200, 300, 400, 500, 999, 1234, 5678]

    console.print("[bold]Testing multiple seeds to find working configurations...[/bold]\n")

    successes = []
    for seed in test_seeds:
        console.print("=" * 80)
        if test_heart_scoring(seed):
            successes.append(seed)
        console.print("=" * 80 + "\n")

    console.print(f"\n[bold cyan]SUMMARY:[/bold cyan]")
    console.print(f"  Success rate: {len(successes)}/{len(test_seeds)} ({100*len(successes)/len(test_seeds):.0f}%)")
    if successes:
        console.print(f"  Working seeds: {successes}")
        console.print(f"\n[bold green]✓ Policy CAN score hearts on some randomized maps![/bold green]")
    else:
        console.print(f"\n[bold red]✗ Policy failed on all tested seeds[/bold red]")
