#!/usr/bin/env python3
"""Diagnose why open world missions fail."""

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
import logging

console = Console()

# Test a single episode on machina_1.open_world with verbose output
mission_name = "machina_1.open_world"

console.print(f"[bold cyan]Diagnosing: {mission_name}[/bold cyan]\n")

# Load mission
name, config, _ = get_mission(mission_name)
console.print(f"✓ Loaded {mission_name}\n")

# Create policy spec
policy_spec = PolicySpec(
    class_path="harvest.harvest_policy.HarvestPolicy",
    data_path=None,
)

console.print("[bold]Running single episode with detailed logging...[/bold]\n")

# Run just 1 episode for diagnosis
results = evaluate(
    console=console,
    missions=[(name, config)],
    policy_specs=[policy_spec],
    proportions=[1.0],
    episodes=1,  # Just 1 episode
    action_timeout_ms=1000,
    seed=42,
    output_format=None,
)

console.print("\n[bold cyan]Diagnostic Results:[/bold cyan]\n")

summary = results[0]

# Get metrics
if summary.policy_summaries:
    stats = summary.policy_summaries[0].avg_agent_metrics

    console.print(f"[bold]Resource Collection:[/bold]")
    console.print(f"  Carbon gained: {stats.get('carbon.gained', 0):.1f}")
    console.print(f"  Oxygen gained: {stats.get('oxygen.gained', 0):.1f}")
    console.print(f"  Germanium gained: {stats.get('germanium.gained', 0):.1f}")
    console.print(f"  Silicon gained: {stats.get('silicon.gained', 0):.1f}")

    console.print(f"\n[bold]Heart Production:[/bold]")
    console.print(f"  Hearts gained: {stats.get('heart.gained', 0):.1f}")
    console.print(f"  Hearts deposited: {stats.get('chest.heart.deposited_by_agent', 0):.1f}")

    console.print(f"\n[bold]Movement:[/bold]")
    console.print(f"  Move success: {stats.get('action.move.success', 0):.0f}")
    console.print(f"  Move failed: {stats.get('action.move.failed', 0):.0f}")
    console.print(f"  Max steps without motion: {stats.get('status.max_steps_without_motion', 0):.0f}")

    console.print(f"\n[bold]Discovery:[/bold]")
    # Check game stats for object counts
    if summary.game_summaries:
        game_stats = summary.game_summaries[0].avg_metrics
        console.print(f"  Carbon extractors: {game_stats.get('objects.carbon_extractor', 0):.0f}")
        console.print(f"  Oxygen extractors: {game_stats.get('objects.oxygen_extractor', 0):.0f}")
        console.print(f"  Germanium extractors: {game_stats.get('objects.germanium_extractor', 0):.0f}")
        console.print(f"  Silicon extractors: {game_stats.get('objects.silicon_extractor', 0):.0f}")
        console.print(f"  Assemblers: {game_stats.get('objects.assembler', 0):.0f}")
        console.print(f"  Chests: {game_stats.get('objects.chest', 0):.0f}")
        console.print(f"  Chargers: {game_stats.get('objects.charger', 0):.0f}")

# Get reward
if summary.per_episode_per_policy_avg_rewards:
    rewards = [r[0] for r in summary.per_episode_per_policy_avg_rewards.values() if r and r[0] is not None]
    avg_reward = rewards[0] if rewards else 0
    console.print(f"\n[bold]Final Reward: {avg_reward:.2f}[/bold]")

console.print("\n[yellow]Check harvest_detailed.log for verbose execution trace[/yellow]")
