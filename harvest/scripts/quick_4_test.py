#!/usr/bin/env python3
"""Quick test of 4 key missions - 1 episode each for speed."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
from rich.table import Table

# Reduce logging verbosity
logging.basicConfig(level=logging.WARNING)

console = Console()

MISSIONS = [
    "training_facility.harvest",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    "machina_1.open_world",
]

def main():
    console.print("[bold cyan]Quick Test - 4 Key Missions (1 episode each)[/bold cyan]\n")

    # Load missions
    missions = []
    for mission_name in MISSIONS:
        try:
            name, config, _ = get_mission(mission_name)
            missions.append((name, config))
            console.print(f"  ✓ {mission_name}")
        except Exception as e:
            console.print(f"  ✗ {mission_name}: {e}")
            return 1

    harvest_policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    console.print(f"\n[bold]Running 1 episode per mission...[/bold]\n")

    # Evaluate
    results = evaluate(
        console=console,
        missions=missions,
        policy_specs=[harvest_policy_spec],
        proportions=[1.0],
        episodes=1,  # Just 1 episode for speed
        action_timeout_ms=1000,
        seed=42,
        output_format=None,
    )

    # Results table
    console.print("\n[bold cyan]═══ RESULTS ═══[/bold cyan]\n")

    table = Table(show_header=True, header_style="bold magenta")
    table.add_column("Mission", style="cyan", width=45)
    table.add_column("Hearts", justify="right", style="yellow")
    table.add_column("Status", justify="center")

    for i, summary in enumerate(results):
        mission_name = missions[i][0]

        if summary.policy_summaries:
            stats = summary.policy_summaries[0].avg_agent_metrics
            hearts = stats.get('chest.heart.deposited_by_agent', 0)
        else:
            hearts = 0

        if hearts >= 1.0:
            status = "[green]✓ PASS[/green]"
        elif hearts > 0:
            status = "[yellow]~ PARTIAL[/yellow]"
        else:
            status = "[red]✗ FAIL[/red]"

        table.add_row(mission_name, f"{hearts:.1f}", status)

    console.print(table)
    console.print()

    return 0

if __name__ == "__main__":
    exit(main())
