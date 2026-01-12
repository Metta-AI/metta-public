#!/usr/bin/env python3
"""Quick test across multiple maps with 1 seed each for fast feedback."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
from rich.table import Table

logging.basicConfig(level=logging.ERROR)  # Only show errors
console = Console()

# Core maps to test
MAPS_TO_TEST = [
    ("training_facility.harvest", "Training Facility"),
    ("hello_world.open_world", "Hello World"),
    ("machina_1.open_world", "Machina 1"),
]

def test_map(mission_name, display_name, seed=100):
    """Test one map with one seed."""
    try:
        console.print(f"Testing {display_name}... ", end="")
        mission_name_parts, mission_config, _ = get_mission(mission_name)

        policy_spec = PolicySpec(
            class_path="harvest.harvest_policy.HarvestPolicy",
            data_path=None,
        )

        results = evaluate(
            console=Console(quiet=True),
            missions=[(mission_name_parts, mission_config)],
            policy_specs=[policy_spec],
            proportions=[1.0],
            episodes=1,
            action_timeout_ms=1000,
            seed=seed,
            output_format=None,
        )

        if results and results[0].policy_summaries:
            summary = results[0].policy_summaries[0]
            hearts = summary.avg_agent_metrics.get('heart.gained', 0)

            if hearts > 0:
                console.print(f"[green]✓ {hearts:.0f} hearts[/green]")
            else:
                console.print(f"[red]✗ 0 hearts[/red]")

            return {'hearts': hearts, 'success': hearts > 0}
        else:
            console.print(f"[red]✗ No results[/red]")
            return {'hearts': 0, 'success': False}

    except Exception as e:
        console.print(f"[red]✗ Error: {str(e)[:50]}[/red]")
        return {'hearts': 0, 'success': False, 'error': str(e)}

console.print("[bold cyan]QUICK MULTI-MAP TEST[/bold cyan]\n")

results = {}
for mission_name, display_name in MAPS_TO_TEST:
    result = test_map(mission_name, display_name)
    results[display_name] = result

# Summary
console.print("\n[bold cyan]RESULTS:[/bold cyan]")
table = Table(show_header=True)
table.add_column("Map")
table.add_column("Hearts")
table.add_column("Status")

for display_name in [r[1] for r in MAPS_TO_TEST]:
    result = results[display_name]
    hearts = f"{result['hearts']:.0f}"
    status = "[green]✓ PASS[/green]" if result['success'] else "[red]✗ FAIL[/red]"
    table.add_row(display_name, hearts, status)

console.print(table)

successes = sum(1 for r in results.values() if r['success'])
console.print(f"\n[bold]Success rate: {successes}/{len(results)} maps ({100*successes/len(results):.0f}%)[/bold]")

# Recommendations
console.print("\n[bold cyan]FAILURE ANALYSIS:[/bold cyan]")
failing = [name for name, r in results.items() if not r['success']]
if failing:
    console.print(f"[red]Maps that failed to score hearts:[/red]")
    for name in failing:
        console.print(f"  • {name}")
        if 'error' in results[name]:
            console.print(f"    Error: {results[name]['error'][:100]}")
