#!/usr/bin/env python3
"""Test the 4 key missions for harvest policy fixes."""

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
from rich.table import Table

console = Console()

# The 4 missions we care about
MISSIONS = [
    "training_facility.harvest",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    "machina_1.open_world",
]

def main():
    console.print("[bold cyan]Testing 4 Key Harvest Missions[/bold cyan]")
    console.print(f"Missions: {', '.join(MISSIONS)}\n")

    # Load missions
    missions = []
    for mission_name in MISSIONS:
        try:
            name, config, _ = get_mission(mission_name)
            missions.append((name, config))
            console.print(f"  ✓ Loaded {mission_name}")
        except Exception as e:
            console.print(f"  ✗ Failed to load {mission_name}: {e}")
            return 1

    # Create policy spec
    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print(f"\n[bold]Running 3 episodes per mission...[/bold]\n")

    # Evaluate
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

    # Results table
    console.print("\n[bold cyan]Results:[/bold cyan]\n")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Mission", style="cyan", width=45)
    table.add_column("Hearts", justify="right", style="yellow")
    table.add_column("Status", justify="center")

    for i, summary in enumerate(results):
        mission_name = missions[i][0]

        # Get metrics
        if summary.policy_summaries:
            stats = summary.policy_summaries[0].avg_agent_metrics
            hearts_deposited = stats.get('chest.heart.deposited_by_agent', 0)
        else:
            hearts_deposited = 0

        # Status
        if hearts_deposited >= 2.0:
            status = "[green]✓ PASS[/green]"
        elif hearts_deposited > 0:
            status = "[yellow]~ PARTIAL[/yellow]"
        else:
            status = "[red]✗ FAIL[/red]"

        table.add_row(
            mission_name,
            f"{hearts_deposited:.1f}",
            status
        )

    console.print(table)

    return 0

if __name__ == "__main__":
    exit(main())
