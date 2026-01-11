#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on machina_1 only."""

import json
import logging
from pathlib import Path

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

# Setup logging
logging.basicConfig(level=logging.WARNING)  # Reduce logging noise

console = Console()

def main():
    console.print("[bold cyan]HarvestPolicy machina_1 Quick Evaluation[/bold cyan]\n")

    # Load machina_1.open_world
    mission_name, mission_config, _ = get_mission('machina_1.open_world')

    # Create policy spec
    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print("[bold]Running 3 episodes on machina_1.open_world...[/bold]\n")

    results = evaluate(
        console=console,
        missions=[(mission_name, mission_config)],
        policy_specs=[harvest_policy_spec],
        proportions=[1.0],
        episodes=3,
        action_timeout_ms=1000,
        seed=42,
        output_format=None,  # Table output
    )

    # Print detailed analysis
    console.print("\n[bold cyan]Performance Analysis:[/bold cyan]")
    if results and results[0].policy_summaries:
        summary = results[0].policy_summaries[0]

        # Calculate average reward from per_episode_per_policy_avg_rewards
        if results[0].per_episode_per_policy_avg_rewards:
            episode_rewards = [rewards[0] for rewards in results[0].per_episode_per_policy_avg_rewards.values() if rewards and rewards[0] is not None]
            avg_reward = sum(episode_rewards) / len(episode_rewards) if episode_rewards else 0
        else:
            avg_reward = 0

        console.print(f"Average Reward: {avg_reward:.2f}")
        console.print(f"Agent Count: {summary.agent_count}")

        if summary.avg_agent_metrics:
            console.print("\n[bold]Average Agent Metrics:[/bold]")
            for key, value in sorted(summary.avg_agent_metrics.items()):
                console.print(f"  {key}: {value:.2f}")

    # Check harvest.log for patterns
    console.print("\n[bold yellow]Checking harvest.log for issues...[/bold yellow]")
    try:
        import subprocess
        checks = [
            ("Stuck recovery triggers", "grep -c 'STUCK RECOVERY' harvest.log || echo 0"),
            ("Dead-end markings", "grep -c 'dead-end positions' harvest.log || echo 0"),
            ("Pathfinding failures", "grep -c 'No path found' harvest.log || echo 0"),
            ("Discovered carbon extractors", "grep -c 'DISCOVERED carbon' harvest.log || echo 0"),
            ("Discovered oxygen extractors", "grep -c 'DISCOVERED oxygen' harvest.log || echo 0"),
            ("Assembler usage", "grep -c 'Using assembler' harvest.log || echo 0"),
            ("Hearts crafted", "grep -c 'hearts: [1-9]' harvest.log || echo 0"),
        ]

        for desc, cmd in checks:
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
            count = result.stdout.strip()
            console.print(f"  {desc}: {count}")
    except Exception as e:
        console.print(f"[red]Error analyzing log: {e}[/red]")

if __name__ == "__main__":
    main()
