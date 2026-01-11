#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on the actual harvest mission."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

# Setup logging
logging.basicConfig(level=logging.INFO)  # More verbose for debugging

console = Console()

def main():
    console.print("[bold cyan]HarvestPolicy on training_facility.harvest[/bold cyan]\n")

    # Load the ACTUAL harvest mission
    mission_name, mission_config, _ = get_mission('training_facility.harvest')

    # Create policy spec
    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print("[bold]Running 3 episodes on training_facility.harvest...[/bold]\n")

    results = evaluate(
        console=console,
        missions=[(mission_name, mission_config)],
        policy_specs=[harvest_policy_spec],
        proportions=[1.0],
        episodes=3,
        action_timeout_ms=1000,
        seed=42,
        output_format=None,
    )

    console.print("\n[bold green]✓ Evaluation complete![/bold green]")

    # Print results
    if results and results[0].policy_summaries:
        summary = results[0].policy_summaries[0]
        console.print(f"\nAgent Count: {summary.agent_count}")

        if hasattr(summary, 'avg_agent_metrics') and summary.avg_agent_metrics:
            console.print("\n[bold]Key Metrics:[/bold]")
            for key in ['carbon.amount', 'oxygen.amount', 'germanium.amount', 'silicon.amount', 'heart.amount', 'heart.gained']:
                if key in summary.avg_agent_metrics:
                    console.print(f"  {key}: {summary.avg_agent_metrics[key]:.2f}")

if __name__ == "__main__":
    main()
