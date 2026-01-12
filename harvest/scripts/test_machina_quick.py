#!/usr/bin/env python3
"""Quick test of machina_1.open_world with minimal logging."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

# Minimal logging
logging.basicConfig(level=logging.WARNING)

console = Console()

def main():
    console.print("[bold cyan]Testing machina_1.open_world (WARNING level logging)[/bold cyan]\n")

    mission_name, mission_config, _ = get_mission('machina_1.open_world')

    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print("Running 1 episode...\n")

    results = evaluate(
        console=console,
        missions=[(mission_name, mission_config)],
        policy_specs=[harvest_policy_spec],
        proportions=[1.0],
        episodes=1,
        action_timeout_ms=1000,
        seed=42,
        output_format=None,
    )

    if results and results[0].policy_summaries:
        stats = results[0].policy_summaries[0].avg_agent_metrics

        console.print("\n[bold cyan]Results:[/bold cyan]")
        console.print(f"  Hearts deposited: {stats.get('chest.heart.deposited_by_agent', 0):.1f}")
        console.print(f"  Move success: {stats.get('action.move.success', 0):.0f}")
        console.print(f"  Move failed: {stats.get('action.move.failed', 0):.0f}")
        console.print(f"  Max stuck steps: {stats.get('status.max_steps_without_motion', 0):.0f}")

        hearts = stats.get('chest.heart.deposited_by_agent', 0)
        if hearts >= 1.0:
            console.print("\n[green]✓ PASS[/green]")
        else:
            console.print("\n[red]✗ FAIL[/red]")

if __name__ == "__main__":
    main()
