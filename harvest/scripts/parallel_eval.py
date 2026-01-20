#!/usr/bin/env python3
"""Parallel evaluation utility for running cogames mission evaluations across all CPU cores."""

import multiprocessing as mp
import os
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from typing import Literal, Optional

from rich.console import Console
from rich.table import Table

from cogames.cli.mission import get_mission
from cogames.evaluate import evaluate
from mettagrid.policy.policy import PolicySpec
from mettagrid.simulator.multi_episode.summary import MultiEpisodeRolloutSummary

# Default HarvestPolicy configuration
HARVEST_POLICY_CLASS = "harvest.harvest_policy.HarvestPolicy"
DEFAULT_ACTION_TIMEOUT_MS = 1000


@dataclass
class EvalTask:
    """A single evaluation task to run."""

    mission_name: str
    display_name: str
    seed: int
    episodes: int
    policy_class_path: str
    policy_data_path: Optional[str] = None
    action_timeout_ms: int = 1000
    steps: Optional[int] = None


@dataclass
class EvalResult:
    """Result from a single evaluation task."""

    task: EvalTask
    success: bool
    summary: Optional[MultiEpisodeRolloutSummary] = None
    error: Optional[str] = None
    duration_seconds: float = 0.0

    @property
    def avg_reward(self) -> float:
        """Get average reward across episodes."""
        if not self.summary or not self.summary.per_episode_per_policy_avg_rewards:
            return 0.0
        rewards = [r[0] for r in self.summary.per_episode_per_policy_avg_rewards.values() if r and r[0] is not None]
        return sum(rewards) / len(rewards) if rewards else 0.0

    @property
    def hearts_gained(self) -> float:
        """Get average hearts gained."""
        if not self.summary or not self.summary.policy_summaries:
            return 0.0
        return self.summary.policy_summaries[0].avg_agent_metrics.get("heart.gained", 0.0)

    @property
    def hearts_deposited(self) -> float:
        """Get average hearts deposited."""
        if not self.summary or not self.summary.policy_summaries:
            return 0.0
        return self.summary.policy_summaries[0].avg_agent_metrics.get("chest.heart.deposited_by_agent", 0.0)


def _run_single_eval(task: EvalTask) -> EvalResult:
    """Worker function to run a single evaluation task.

    This runs in a separate process, so we create a quiet console here.
    """
    start_time = time.time()
    try:
        name, config, _ = get_mission(task.mission_name)

        # Override steps if specified
        if task.steps is not None:
            config.game.max_steps = task.steps

        policy_spec = PolicySpec(
            class_path=task.policy_class_path,
            data_path=task.policy_data_path,
        )

        # Use quiet console in worker processes
        quiet_console = Console(quiet=True)

        results = evaluate(
            console=quiet_console,
            missions=[(name, config)],
            policy_specs=[policy_spec],
            proportions=[1.0],
            episodes=task.episodes,
            action_timeout_ms=task.action_timeout_ms,
            seed=task.seed,
            output_format=None,
        )

        duration = time.time() - start_time
        if results and len(results) > 0:
            return EvalResult(task=task, success=True, summary=results[0], duration_seconds=duration)
        else:
            return EvalResult(task=task, success=False, error="No results returned", duration_seconds=duration)

    except Exception as e:
        duration = time.time() - start_time
        return EvalResult(task=task, success=False, error=str(e), duration_seconds=duration)


def parallel_evaluate(
    tasks: list[EvalTask],
    max_workers: Optional[int] = None,
    console: Optional[Console] = None,
    show_progress: bool = True,
) -> list[EvalResult]:
    """Run multiple evaluation tasks in parallel using all CPU cores.

    Args:
        tasks: List of evaluation tasks to run.
        max_workers: Maximum number of parallel workers. Defaults to CPU count.
        console: Rich console for output. Created if not provided.
        show_progress: Whether to show progress updates.

    Returns:
        List of EvalResult objects in the same order as input tasks.
    """
    if console is None:
        console = Console()

    if max_workers is None:
        max_workers = os.cpu_count() or 1

    # Limit workers to task count to avoid overhead
    max_workers = min(max_workers, len(tasks))

    if show_progress:
        console.print(f"[dim]Running {len(tasks)} evaluations across {max_workers} workers...[/dim]")

    # Map to preserve order
    results: dict[int, EvalResult] = {}

    # Track wall clock time
    wall_start_time = time.time()

    # Use spawn context for clean process isolation
    ctx = mp.get_context("spawn")

    with ProcessPoolExecutor(max_workers=max_workers, mp_context=ctx) as executor:
        # Submit all tasks
        future_to_idx = {executor.submit(_run_single_eval, task): idx for idx, task in enumerate(tasks)}

        # Collect results as they complete
        completed = 0
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            task = tasks[idx]

            try:
                result = future.result()
                results[idx] = result

                if show_progress:
                    completed += 1
                    status = "[green]✓[/green]" if result.success else "[red]✗[/red]"
                    hearts = f"{result.hearts_gained:.0f}" if result.success else "err"
                    console.print(
                        f"  {status} [{completed}/{len(tasks)}] {task.display_name} (seed={task.seed}): {hearts} hearts [{result.duration_seconds:.1f}s]"
                    )

            except Exception as e:
                results[idx] = EvalResult(task=task, success=False, error=str(e))
                if show_progress:
                    completed += 1
                    console.print(
                        f"  [red]✗[/red] [{completed}/{len(tasks)}] {task.display_name} (seed={task.seed}): {e}"
                    )

    wall_time = time.time() - wall_start_time

    # Compute timing statistics
    ordered_results = [results[i] for i in range(len(tasks))]
    durations = [r.duration_seconds for r in ordered_results]

    if durations and show_progress:
        total_thread_time = sum(durations)
        avg_thread_time = total_thread_time / len(durations)
        min_thread_time = min(durations)
        max_thread_time = max(durations)

        console.print("\n[bold cyan]Timing Statistics:[/bold cyan]")
        console.print(f"  Wall clock time: {wall_time:.1f}s")
        console.print(f"  Total thread time: {total_thread_time:.1f}s")
        console.print(f"  Average thread time: {avg_thread_time:.1f}s")
        console.print(f"  Min thread time: {min_thread_time:.1f}s")
        console.print(f"  Max thread time: {max_thread_time:.1f}s")
        console.print(f"  Parallelization efficiency: {(total_thread_time / wall_time / max_workers * 100):.1f}%")

    # Return in original order
    return ordered_results


def create_mission_tasks(
    mission_names: list[str],
    seeds: list[int],
    episodes: int = 1,
    policy_class_path: str = "harvest.harvest_policy.HarvestPolicy",
    policy_data_path: Optional[str] = None,
    action_timeout_ms: int = 1000,
    steps: Optional[int] = None,
) -> list[EvalTask]:
    """Create evaluation tasks for missions across multiple seeds.

    Args:
        mission_names: List of mission names to evaluate.
        seeds: List of seeds to use for each mission.
        episodes: Number of episodes per task.
        policy_class_path: Policy class path.
        policy_data_path: Optional policy data path.
        action_timeout_ms: Action timeout in milliseconds.
        steps: Optional max steps per episode. If None, uses mission default.

    Returns:
        List of EvalTask objects (one per mission-seed combination).
    """
    tasks = []
    for mission_name in mission_names:
        for seed in seeds:
            tasks.append(
                EvalTask(
                    mission_name=mission_name,
                    display_name=mission_name,
                    seed=seed,
                    episodes=episodes,
                    policy_class_path=policy_class_path,
                    policy_data_path=policy_data_path,
                    action_timeout_ms=action_timeout_ms,
                    steps=steps,
                )
            )
    return tasks


def aggregate_results_by_mission(
    results: list[EvalResult],
) -> dict[str, list[EvalResult]]:
    """Group results by mission name.

    Args:
        results: List of evaluation results.

    Returns:
        Dict mapping mission name to list of results for that mission.
    """
    by_mission: dict[str, list[EvalResult]] = {}
    for result in results:
        mission = result.task.mission_name
        if mission not in by_mission:
            by_mission[mission] = []
        by_mission[mission].append(result)
    return by_mission


@dataclass
class MissionStats:
    """Aggregated statistics for a mission across multiple seeds."""

    mission_name: str
    display_name: str
    seeds_tested: int
    successful_seeds: int
    success_rate: float
    avg_hearts: float
    avg_reward: float
    hearts_per_seed: list[float]
    errors: list[str]


def compute_mission_stats(mission_name: str, results: list[EvalResult]) -> MissionStats:
    """Compute aggregated statistics for a mission from multiple eval results.

    Args:
        mission_name: Name of the mission.
        results: List of evaluation results for this mission.

    Returns:
        MissionStats with aggregated statistics.
    """
    hearts_per_seed = []
    rewards_per_seed = []
    errors = []
    display_name = results[0].task.display_name if results else mission_name

    for result in results:
        if result.success:
            hearts_per_seed.append(result.hearts_gained)
            rewards_per_seed.append(result.avg_reward)
        else:
            hearts_per_seed.append(0.0)
            rewards_per_seed.append(0.0)
            if result.error:
                errors.append(result.error)

    successful = sum(1 for h in hearts_per_seed if h > 0)

    return MissionStats(
        mission_name=mission_name,
        display_name=display_name,
        seeds_tested=len(results),
        successful_seeds=successful,
        success_rate=successful / len(results) if results else 0.0,
        avg_hearts=(sum(hearts_per_seed) / len(hearts_per_seed) if hearts_per_seed else 0.0),
        avg_reward=(sum(rewards_per_seed) / len(rewards_per_seed) if rewards_per_seed else 0.0),
        hearts_per_seed=hearts_per_seed,
        errors=errors,
    )


JustifyMethod = Literal["default", "left", "center", "right", "full"]


def get_status_str(
    success_rate: float,
    threshold_good: float = 0.67,
    threshold_pass: float = 0.0,
) -> str:
    """Get a Rich-formatted status string based on success rate.

    Args:
        success_rate: Success rate between 0 and 1.
        threshold_good: Threshold for "good" status.
        threshold_pass: Threshold for "pass" status.

    Returns:
        Rich-formatted status string.
    """
    if success_rate >= threshold_good:
        return "[green]✓ GOOD[/green]"
    elif success_rate > threshold_pass:
        return "[yellow]⚠ PARTIAL[/yellow]"
    else:
        return "[red]✗ FAIL[/red]"


def create_results_table(
    columns: list[tuple[str, JustifyMethod, str]] | None = None,
) -> Table:
    """Create a Rich table with standard formatting for eval results.

    Args:
        columns: List of (name, justify, style) tuples. Defaults to standard columns.

    Returns:
        Configured Rich Table.
    """
    table = Table(show_header=True, header_style="bold cyan")

    if columns is None:
        default_columns: list[tuple[str, JustifyMethod, str]] = [
            ("Mission", "left", "dim"),
            ("Success Rate", "right", ""),
            ("Avg Hearts", "right", "yellow"),
            ("Status", "center", ""),
        ]
        columns = default_columns

    for name, justify, style in columns:
        if style:
            table.add_column(name, justify=justify, style=style)
        else:
            table.add_column(name, justify=justify)

    return table


def print_overall_stats(
    stats_list: list[MissionStats],
    console: Console,
) -> tuple[float, float]:
    """Print overall statistics from a list of MissionStats.

    Args:
        stats_list: List of MissionStats objects.
        console: Rich console for output.

    Returns:
        Tuple of (overall_success_rate, overall_avg_hearts).
    """
    valid_stats = [s for s in stats_list if s.seeds_tested > 0]

    if not valid_stats:
        console.print("[red]No valid results to summarize[/red]")
        return 0.0, 0.0

    overall_success = sum(s.success_rate for s in valid_stats) / len(valid_stats)
    overall_hearts = sum(s.avg_hearts for s in valid_stats) / len(valid_stats)

    console.print("\n[bold]Overall Statistics:[/bold]")
    console.print(f"  Average success rate: {overall_success * 100:.1f}%")
    console.print(f"  Average hearts per episode: {overall_hearts:.2f}")

    return overall_success, overall_hearts


def print_failure_analysis(
    stats_list: list[MissionStats],
    console: Console,
    threshold_good: float = 0.67,
) -> None:
    """Print failure analysis for missions.

    Args:
        stats_list: List of MissionStats objects.
        console: Rich console for output.
        threshold_good: Threshold for "good" performance.
    """
    valid_stats = [s for s in stats_list if s.seeds_tested > 0]

    console.print("\n[bold cyan]FAILURE ANALYSIS:[/bold cyan]")
    console.print("=" * 60)

    failing = [s for s in valid_stats if s.success_rate < threshold_good]
    if failing:
        console.print(f"\n[bold red]Maps with <{int(threshold_good * 100)}% success rate:[/bold red]")
        for stats in failing:
            console.print(f"  • {stats.display_name}: {stats.success_rate * 100:.0f}% ({stats.avg_hearts:.2f} hearts)")

    good = [s for s in valid_stats if s.success_rate >= threshold_good]
    if good:
        console.print("\n[bold green]Maps with good performance:[/bold green]")
        for stats in good:
            console.print(f"  • {stats.display_name}: {stats.success_rate * 100:.0f}% ({stats.avg_hearts:.2f} hearts)")


def quick_eval(
    mission_names: list[str],
    seeds: list[int] | None = None,
    episodes_per_seed: int = 1,
    console: Console | None = None,
    show_progress: bool = True,
    steps: Optional[int] = None,
) -> tuple[list[EvalResult], dict[str, MissionStats]]:
    """Convenience function for quick parallel evaluation.

    Args:
        mission_names: List of mission names to evaluate.
        seeds: List of seeds (default: [42]).
        episodes_per_seed: Episodes per seed (default: 1).
        console: Rich console (created if None).
        show_progress: Whether to show progress.
        steps: Optional max steps per episode. If None, uses mission default.

    Returns:
        Tuple of (results list, stats dict by mission name).
    """
    if console is None:
        console = Console()
    if seeds is None:
        seeds = [42]

    tasks = create_mission_tasks(
        mission_names=mission_names,
        seeds=seeds,
        episodes=episodes_per_seed,
        policy_class_path=HARVEST_POLICY_CLASS,
        steps=steps,
    )

    results = parallel_evaluate(tasks, console=console, show_progress=show_progress)

    by_mission = aggregate_results_by_mission(results)
    stats = {name: compute_mission_stats(name, mission_results) for name, mission_results in by_mission.items()}

    return results, stats
