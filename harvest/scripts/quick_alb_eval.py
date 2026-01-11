#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on key ALB missions."""

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console

console = Console()

# Key representative missions from ALB
key_missions = [
    "training_facility.harvest",
    "training_facility.vibe_check", 
    "training_facility.repair",
    "machina_1.open_world",
]

console.print("[bold cyan]HarvestPolicy Quick ALB Evaluation[/bold cyan]")
console.print(f"[yellow]Testing on {len(key_missions)} key missions with 3 episodes each[/yellow]\n")

missions = []
for mission_name in key_missions:
    try:
        name, config, _ = get_mission(mission_name)
        missions.append((name, config))
        console.print(f"  ✓ Loaded {mission_name}")
    except Exception as e:
        console.print(f"  ✗ Failed to load {mission_name}: {e}")

harvest_policy_spec = PolicySpec(
    class_path="harvest.harvest_policy.HarvestPolicy",
    data_path=None,
)

console.print(f"\n[bold]Running evaluation...[/bold]\n")

results = evaluate(
    console=console,
    missions=missions,
    policy_specs=[harvest_policy_spec],
    proportions=[1.0],
    episodes=3,
    action_timeout_ms=1000,
    seed=42,
    output_format=None,
)

console.print("\n[bold cyan]Results Summary:[/bold cyan]")
for i, summary in enumerate(results):
    mission_name = missions[i][0]

    # Get average reward from per_episode_per_policy_avg_rewards
    if summary.per_episode_per_policy_avg_rewards:
        episode_rewards = [rewards[0] for rewards in summary.per_episode_per_policy_avg_rewards.values() if rewards and rewards[0] is not None]
        avg_reward = sum(episode_rewards) / len(episode_rewards) if episode_rewards else 0
    else:
        avg_reward = 0

    # Extract key metrics
    policy_stats = summary.policy_summaries[0].avg_agent_metrics if summary.policy_summaries else {}
    hearts_gained = policy_stats.get('heart.gained', 0)
    hearts_deposited = policy_stats.get('chest.heart.deposited_by_agent', 0)

    console.print(f"\n[bold]{mission_name}[/bold]")
    console.print(f"  Reward: {avg_reward:.2f}")
    console.print(f"  Hearts gained: {hearts_gained:.1f}")
    console.print(f"  Hearts deposited: {hearts_deposited:.1f}")

# Calculate total score from per_episode rewards
total_score = 0
for summary in results:
    if summary.per_episode_per_policy_avg_rewards:
        episode_rewards = [rewards[0] for rewards in summary.per_episode_per_policy_avg_rewards.values() if rewards and rewards[0] is not None]
        total_score += sum(episode_rewards) / len(episode_rewards) if episode_rewards else 0
avg_score = total_score / len(results) if results else 0
console.print(f"\n[bold]Average Score: {avg_score:.2f}[/bold]")
