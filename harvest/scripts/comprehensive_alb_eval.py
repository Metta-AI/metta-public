#!/usr/bin/env python3
"""Comprehensive evaluation of HarvestPolicy across all major ALB missions."""

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
from rich.table import Table

console = Console()

# Comprehensive mission list across all ALB sites
mission_list = [
    # Training Facility (13x13, 1-4 agents)
    "training_facility.harvest",
    "training_facility.vibe_check",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",

    # Machina 1 (88x88, 1-20 agents)
    "machina_1.open_world",
    "machina_1.open_world_with_chests",
    "machina_1.balanced_corners",
    "machina_1.open_world_shared_rewards",

    # Hello World (100x100, 1-20 agents)
    "hello_world.open_world",
    "hello_world.easy_hearts_hello_world",
    "hello_world.hello_world_unclip",
]

console.print(f"[bold cyan]HarvestPolicy Comprehensive ALB Evaluation[/bold cyan]")
console.print(f"[yellow]Testing on {len(mission_list)} missions with 3 episodes each[/yellow]\n")

missions = []
failed_missions = []

for mission_name in mission_list:
    try:
        name, config, _ = get_mission(mission_name)
        missions.append((name, config))
        console.print(f"  ✓ Loaded {mission_name}")
    except Exception as e:
        console.print(f"  ✗ Failed to load {mission_name}: {e}")
        failed_missions.append(mission_name)

harvest_policy_spec = PolicySpec(
    class_path="harvest.harvest_policy.HarvestPolicy",
    data_path=None,
)

console.print(f"\n[bold]Running evaluation on {len(missions)} missions...[/bold]\n")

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

# Create results table
console.print("\n[bold cyan]Results Summary:[/bold cyan]\n")

table = Table(show_header=True, header_style="bold magenta")
table.add_column("Mission", style="cyan", width=40)
table.add_column("Reward", justify="right", style="green")
table.add_column("Hearts", justify="right", style="yellow")
table.add_column("Success", justify="center", style="blue")

total_reward = 0
successful_missions = 0

for i, summary in enumerate(results):
    mission_name = missions[i][0]

    # Get average reward
    if summary.per_episode_per_policy_avg_rewards:
        episode_rewards = [
            rewards[0] for rewards in summary.per_episode_per_policy_avg_rewards.values()
            if rewards and rewards[0] is not None
        ]
        avg_reward = sum(episode_rewards) / len(episode_rewards) if episode_rewards else 0
    else:
        avg_reward = 0

    # Extract key metrics
    policy_stats = summary.policy_summaries[0].avg_agent_metrics if summary.policy_summaries else {}
    hearts_gained = policy_stats.get('heart.gained', 0)
    hearts_deposited = policy_stats.get('chest.heart.deposited_by_agent', 0)

    # Determine success (reward > 0 and hearts > 0)
    success = "✓" if avg_reward > 0 and hearts_deposited > 0 else "✗"
    if avg_reward > 0 and hearts_deposited > 0:
        successful_missions += 1

    total_reward += avg_reward

    table.add_row(
        mission_name,
        f"{avg_reward:.2f}",
        f"{hearts_deposited:.1f}",
        success
    )

console.print(table)

# Summary statistics
avg_reward = total_reward / len(results) if results else 0
success_rate = (successful_missions / len(results) * 100) if results else 0

console.print(f"\n[bold]Overall Performance:[/bold]")
console.print(f"  Average Reward: {avg_reward:.2f}")
console.print(f"  Success Rate: {success_rate:.1f}% ({successful_missions}/{len(results)} missions)")

if failed_missions:
    console.print(f"\n[bold red]Failed to load {len(failed_missions)} missions:[/bold red]")
    for mission in failed_missions:
        console.print(f"  - {mission}")
