#!/usr/bin/env python3
"""Quick evaluation of HarvestPolicy on key ALB missions using parallel execution."""

from rich.console import Console

from parallel_eval import (
    EvalTask,
    aggregate_results_by_mission,
    compute_mission_stats,
    parallel_evaluate,
)

# 10 representative missions from cogames
KEY_MISSIONS = [
    "training_facility.harvest",
    "training_facility.vibe_check",
    "training_facility.repair",
    "training_facility.easy_hearts_training_facility",
    "hello_world.open_world",
    "hello_world.easy_hearts_hello_world",
    "hello_world_eval.oxygen_bottleneck",
    "hello_world_eval.energy_starved",
    "machina_1.open_world",
    "machina_1.balanced_corners",
]

EPISODES = 10  # 10 different seeds per mission
STEPS = 2000
SEED_BASE = 100


def main():
    console = Console()

    console.print("[bold cyan]HarvestPolicy ALB Evaluation (All Missions, 10 Seeds Each)[/bold cyan]")
    console.print(
        f"[yellow]Testing {len(KEY_MISSIONS)} missions × {EPISODES} episodes "
        f"= {len(KEY_MISSIONS) * EPISODES} total tasks[/yellow]"
    )
    console.print(f"[yellow]Steps per episode: {STEPS}[/yellow]\n")

    all_results = []

    # Loop through missions, running 10 parallel threads per mission
    for mission_idx, mission_name in enumerate(KEY_MISSIONS):
        console.print(f"\n[bold cyan]Mission {mission_idx + 1}/{len(KEY_MISSIONS)}: {mission_name}[/bold cyan]")

        # Create 10 tasks with different seeds for this mission
        tasks = []
        for ep in range(EPISODES):
            seed = SEED_BASE + mission_idx * 1000 + ep * 10
            tasks.append(
                EvalTask(
                    mission_name=mission_name,
                    display_name=mission_name,
                    seed=seed,
                    episodes=1,
                    steps=STEPS,
                    policy_class_path="harvest.harvest_policy.HarvestPolicy",
                    action_timeout_ms=1000,
                )
            )

        # Run 10 parallel evaluations for this mission
        mission_results = parallel_evaluate(tasks, console=console, show_progress=True)
        all_results.extend(mission_results)

    # Aggregate results by mission
    by_mission = aggregate_results_by_mission(all_results)

    console.print("\n[bold cyan]Final Results Summary[/bold cyan]")

    total_reward = 0.0
    total_deposited = 0.0
    mission_count = 0

    for mission_name in KEY_MISSIONS:
        mission_results = by_mission.get(mission_name, [])
        if not mission_results:
            continue

        stats = compute_mission_stats(mission_name, mission_results)
        mission_count += 1

        console.print(f"[bold]{mission_name}[/bold]")
        console.print(f"  Episodes: {len(mission_results)}")
        console.print(f"  Success rate: {stats.success_rate * 100:.1f}%")
        console.print(f"  Avg hearts gained: {stats.avg_hearts:.2f}")

        # Get deposited hearts from successful results
        deposited = [r.hearts_deposited for r in mission_results if r.success]
        avg_deposited = sum(deposited) / len(deposited) if deposited else 0
        console.print(f"  Avg hearts deposited: {avg_deposited:.2f}\n")

        total_reward += stats.avg_hearts
        total_deposited += avg_deposited

    if mission_count > 0:
        avg_hearts = total_reward / mission_count
        avg_dep = total_deposited / mission_count
        console.print(f"[bold cyan]Overall Average Hearts/Mission: {avg_hearts:.2f}[/bold cyan]")
        console.print(f"[bold cyan]Overall Average Deposited/Mission: {avg_dep:.2f}[/bold cyan]")


if __name__ == "__main__":
    main()
