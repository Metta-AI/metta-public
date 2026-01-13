#!/usr/bin/env python3
"""Diagnose why open world missions fail using parallel evaluation."""

from parallel_eval import quick_eval
from rich.console import Console

console = Console()

MISSION_NAME = "machina_1.open_world"


def main():
    console.print(f"[bold cyan]Diagnosing: {MISSION_NAME}[/bold cyan]\n")

    # Run single episode for diagnosis
    results, _ = quick_eval(
        mission_names=[MISSION_NAME],
        seeds=[42],
        console=console,
    )

    console.print("\n[bold cyan]Diagnostic Results:[/bold cyan]\n")

    if not results:
        console.print("[red]No results returned[/red]")
        return

    result = results[0]

    if not result.success:
        console.print(f"[red]Evaluation failed: {result.error}[/red]")
        return

    summary = result.summary
    if not summary or not summary.policy_summaries:
        console.print("[red]No policy summaries available[/red]")
        return

    policy_stats = summary.policy_summaries[0].avg_agent_metrics

    console.print("[bold]Resource Collection:[/bold]")
    console.print(f"  Carbon gained: {policy_stats.get('carbon.gained', 0):.1f}")
    console.print(f"  Oxygen gained: {policy_stats.get('oxygen.gained', 0):.1f}")
    console.print(f"  Germanium gained: {policy_stats.get('germanium.gained', 0):.1f}")
    console.print(f"  Silicon gained: {policy_stats.get('silicon.gained', 0):.1f}")

    console.print("\n[bold]Heart Production:[/bold]")
    console.print(f"  Hearts gained: {policy_stats.get('heart.gained', 0):.1f}")
    console.print(
        f"  Hearts deposited: {policy_stats.get('chest.heart.deposited_by_agent', 0):.1f}"
    )

    console.print("\n[bold]Movement:[/bold]")
    console.print(f"  Move success: {policy_stats.get('action.move.success', 0):.0f}")
    console.print(f"  Move failed: {policy_stats.get('action.move.failed', 0):.0f}")
    console.print(
        f"  Max steps without motion: {policy_stats.get('status.max_steps_without_motion', 0):.0f}"
    )

    # Get reward
    console.print(f"\n[bold]Final Reward: {result.avg_reward:.2f}[/bold]")


if __name__ == "__main__":
    main()
