#!/usr/bin/env python3
"""Comprehensive test of harvest policy across all available maps."""

import logging
from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
from rich.table import Table
import sys

# Quiet logs
logging.basicConfig(level=logging.WARNING)

console = Console()

# All harvest-compatible missions to test
MISSIONS_TO_TEST = [
    # Training Facility missions
    ("training_facility.harvest", "Training Facility - Harvest"),
    ("training_facility.easy_hearts_training_facility", "Training Facility - Easy Hearts"),

    # Hello World missions
    ("hello_world.open_world", "Hello World - Open World"),
    ("hello_world.easy_hearts_hello_world", "Hello World - Easy Hearts"),

    # Machina 1 missions
    ("machina_1.open_world", "Machina 1 - Open World"),
]

def test_mission(mission_name: str, display_name: str, num_seeds: int = 3):
    """Test harvest policy on a specific mission across multiple seeds."""

    console.print(f"\n[bold cyan]Testing {display_name}[/bold cyan]")
    console.print(f"Mission: {mission_name}")
    console.print("-" * 80)

    try:
        mission_name_parts, mission_config, _ = get_mission(mission_name)
    except Exception as e:
        console.print(f"[bold red]✗ Failed to load mission: {e}[/bold red]")
        return {
            'mission': display_name,
            'success_rate': 0.0,
            'avg_hearts': 0.0,
            'error': str(e)
        }

    policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )

    hearts_per_seed = []

    for seed in range(100, 100 + num_seeds * 100, 100):
        console.print(f"  Seed {seed}...", end=" ")

        try:
            results = evaluate(
                console=Console(quiet=True),  # Suppress output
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
                hearts_per_seed.append(hearts)

                if hearts > 0:
                    console.print(f"[green]✓ {hearts:.0f} hearts[/green]")
                else:
                    console.print(f"[red]✗ 0 hearts[/red]")
            else:
                console.print(f"[red]✗ No results[/red]")
                hearts_per_seed.append(0)

        except Exception as e:
            console.print(f"[red]✗ Error: {e}[/red]")
            hearts_per_seed.append(0)

    success_count = sum(1 for h in hearts_per_seed if h > 0)
    success_rate = success_count / len(hearts_per_seed) if hearts_per_seed else 0
    avg_hearts = sum(hearts_per_seed) / len(hearts_per_seed) if hearts_per_seed else 0

    console.print(f"\n  Results: {success_count}/{len(hearts_per_seed)} seeds successful ({success_rate*100:.0f}%)")
    console.print(f"  Average hearts: {avg_hearts:.2f}")

    return {
        'mission': display_name,
        'mission_name': mission_name,
        'success_rate': success_rate,
        'avg_hearts': avg_hearts,
        'hearts_per_seed': hearts_per_seed,
        'seeds_tested': num_seeds
    }

def main():
    console.print("[bold]=" * 40)
    console.print("[bold cyan]COMPREHENSIVE HARVEST POLICY TEST[/bold cyan]")
    console.print("[bold]=" * 40)

    all_results = []

    for mission_name, display_name in MISSIONS_TO_TEST:
        result = test_mission(mission_name, display_name, num_seeds=3)
        all_results.append(result)

    # Summary table
    console.print("\n\n[bold cyan]SUMMARY - ALL MAPS[/bold cyan]")
    console.print("=" * 80)

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Map", style="dim", width=35)
    table.add_column("Success Rate", justify="right")
    table.add_column("Avg Hearts", justify="right")
    table.add_column("Status", justify="center")

    for result in all_results:
        if 'error' in result:
            table.add_row(
                result['mission'],
                "N/A",
                "N/A",
                "[red]ERROR[/red]"
            )
        else:
            success_pct = f"{result['success_rate']*100:.0f}%"
            avg_hearts = f"{result['avg_hearts']:.2f}"

            if result['success_rate'] >= 0.67:
                status = "[green]✓ GOOD[/green]"
            elif result['success_rate'] > 0:
                status = "[yellow]⚠ PARTIAL[/yellow]"
            else:
                status = "[red]✗ FAIL[/red]"

            table.add_row(result['mission'], success_pct, avg_hearts, status)

    console.print(table)

    # Overall statistics
    valid_results = [r for r in all_results if 'error' not in r]
    if valid_results:
        overall_success = sum(r['success_rate'] for r in valid_results) / len(valid_results)
        overall_hearts = sum(r['avg_hearts'] for r in valid_results) / len(valid_results)

        console.print(f"\n[bold]Overall Statistics:[/bold]")
        console.print(f"  Average success rate: {overall_success*100:.1f}%")
        console.print(f"  Average hearts per episode: {overall_hearts:.2f}")

        # Recommendations
        console.print(f"\n[bold cyan]FAILURE ANALYSIS & RECOMMENDATIONS:[/bold cyan]")
        console.print("=" * 80)

        failing_maps = [r for r in valid_results if r['success_rate'] < 0.67]
        if failing_maps:
            console.print(f"\n[bold red]Maps with <67% success rate:[/bold red]")
            for result in failing_maps:
                console.print(f"  • {result['mission']}: {result['success_rate']*100:.0f}% ({result['avg_hearts']:.2f} hearts)")

        partial_maps = [r for r in valid_results if 0 < r['success_rate'] < 0.67]
        if partial_maps:
            console.print(f"\n[bold yellow]Maps with partial success:[/bold yellow]")
            for result in partial_maps:
                console.print(f"  • {result['mission']}: {result['success_rate']*100:.0f}% ({result['avg_hearts']:.2f} hearts)")

        good_maps = [r for r in valid_results if r['success_rate'] >= 0.67]
        if good_maps:
            console.print(f"\n[bold green]Maps with good performance:[/bold green]")
            for result in good_maps:
                console.print(f"  • {result['mission']}: {result['success_rate']*100:.0f}% ({result['avg_hearts']:.2f} hearts)")

    return 0 if overall_success >= 0.5 else 1

if __name__ == "__main__":
    sys.exit(main())
