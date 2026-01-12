#!/usr/bin/env python3
"""Diagnose machina_1.open_world issues."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

# Set to INFO to see key events without too much spam
logging.basicConfig(
    level=logging.INFO,
    format='%(levelname)s - %(name)s - %(message)s'
)

console = Console()

def main():
    console.print("[bold cyan]Diagnosing machina_1.open_world[/bold cyan]\n")

    # Load mission
    mission_name, mission_config, _ = get_mission('machina_1.open_world')

    # Create policy spec
    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print("[bold]Running 1 episode...[/bold]\n")

    # Evaluate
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

    # Print key metrics
    if results and results[0].policy_summaries:
        stats = results[0].policy_summaries[0].avg_agent_metrics

        console.print("\n[bold cyan]Key Metrics:[/bold cyan]")
        console.print(f"  Hearts gained: {stats.get('heart.gained', 0):.1f}")
        console.print(f"  Hearts deposited: {stats.get('chest.heart.deposited_by_agent', 0):.1f}")
        console.print(f"  Carbon: {stats.get('carbon.amount', 0):.0f}")
        console.print(f"  Oxygen: {stats.get('oxygen.amount', 0):.0f}")
        console.print(f"  Germanium: {stats.get('germanium.amount', 0):.0f}")
        console.print(f"  Silicon: {stats.get('silicon.amount', 0):.0f}")
        console.print(f"  Move success: {stats.get('action.move.success', 0):.0f}")
        console.print(f"  Move failed: {stats.get('action.move.failed', 0):.0f}")
        console.print(f"  Max stuck steps: {stats.get('status.max_steps_without_motion', 0):.0f}")

if __name__ == "__main__":
    main()
