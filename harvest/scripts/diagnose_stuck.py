#!/usr/bin/env python3
"""Diagnostic script to understand why harvest policy gets stuck."""

import logging
from cogames.cli.mission import get_mission
from mettagrid.simulator import Simulator
from mettagrid.policy.policy import PolicySpec
from rich.console import Console
import sys

# Reduce log spam
logging.basicConfig(level=logging.WARNING)

console = Console()

def run_diagnostic(seed=42, max_steps=3000):
    """Run harvest policy with detailed diagnostics."""

    console.print(f"[bold cyan]Harvest Policy Diagnostic (seed={seed})[/bold cyan]\n")

    # Load mission
    mission_name, mission_config, _ = get_mission('training_facility.harvest')

    # Create simulator
    sim = Simulator(mission_config)

    # Load policy
    policy_spec = PolicySpec(
        class_path="harvest.harvest_policy.HarvestPolicy",
        data_path=None,
    )
    policy = policy_spec.load_policy()

    # Track progress
    last_position = None
    stuck_count = 0
    hearts_scored = 0
    last_heart_step = 0

    console.print("[green]Starting simulation...[/green]\n")

    obs, info = sim.reset(seed=seed)

    for step in range(max_steps):
        # Get action from policy
        actions = policy.act(obs)

        # Step simulator
        obs, reward, terminated, truncated, info = sim.step(actions)

        # Track hearts scored
        if reward > 0:
            hearts_scored += 1
            last_heart_step = step
            console.print(f"[bold green]💚 HEART #{hearts_scored} scored at step {step}![/bold green]")

        # Check if stuck (every 100 steps)
        if step % 100 == 0 and step > 0:
            agent_obs = obs[0]  # First agent
            position = (agent_obs.get('row', -1), agent_obs.get('col', -1))

            # Get inventory
            inv = agent_obs.get('inventory', {})
            carbon = inv.get('carbon', {}).get('amount', 0)
            oxygen = inv.get('oxygen', {}).get('amount', 0)
            germanium = inv.get('germanium', {}).get('amount', 0)
            silicon = inv.get('silicon', {}).get('amount', 0)
            hearts = inv.get('heart', {}).get('amount', 0)
            energy = agent_obs.get('energy', 0)

            if position == last_position:
                stuck_count += 1
                if stuck_count >= 3:  # Stuck for 300+ steps
                    console.print(f"\n[bold red]⚠️  STUCK at step {step}[/bold red]")
                    console.print(f"  Position: {position}")
                    console.print(f"  Inventory: C:{carbon} O:{oxygen} G:{germanium} Si:{silicon} H:{hearts}")
                    console.print(f"  Energy: {energy}")
                    console.print(f"  Hearts scored: {hearts_scored}")

                    # This is a failure - agent is stuck
                    if hearts_scored == 0:
                        console.print("\n[bold red]❌ FAILURE: Agent stuck before scoring any hearts[/bold red]")
                    else:
                        console.print(f"\n[bold yellow]⚠️  Agent stuck after scoring {hearts_scored} heart(s)[/bold yellow]")

                    return {
                        'success': hearts_scored > 0,
                        'hearts_scored': hearts_scored,
                        'steps': step,
                        'stuck': True,
                        'stuck_position': position,
                        'final_inventory': {'C': carbon, 'O': oxygen, 'G': germanium, 'Si': silicon, 'H': hearts}
                    }
            else:
                stuck_count = 0

            last_position = position

            # Progress report
            if step % 500 == 0:
                console.print(f"Step {step}: pos={position} inv=(C:{carbon} O:{oxygen} G:{germanium} Si:{silicon} H:{hearts}) energy={energy}")

        # Check if episode ended
        if terminated or truncated:
            console.print(f"\n[bold]Episode ended at step {step}[/bold]")
            break

    # Final report
    console.print(f"\n[bold cyan]Final Results:[/bold cyan]")
    console.print(f"  Hearts scored: {hearts_scored}")
    console.print(f"  Total steps: {step}")
    console.print(f"  Last heart at step: {last_heart_step}")

    if hearts_scored > 0:
        console.print(f"\n[bold green]✓ SUCCESS: Scored {hearts_scored} heart(s)![/bold green]")
    else:
        console.print(f"\n[bold red]✗ FAILURE: No hearts scored[/bold red]")

    return {
        'success': hearts_scored > 0,
        'hearts_scored': hearts_scored,
        'steps': step,
        'stuck': False,
    }

if __name__ == "__main__":
    # Test with a few different seeds
    seeds_to_test = [42, 123, 456, 789, 999]

    results = []
    for seed in seeds_to_test:
        console.print("\n" + "="*80)
        result = run_diagnostic(seed=seed, max_steps=2000)
        results.append(result)
        console.print("="*80 + "\n")

    # Summary
    console.print("\n[bold cyan]SUMMARY ACROSS ALL SEEDS:[/bold cyan]")
    successes = sum(1 for r in results if r['success'])
    total_hearts = sum(r['hearts_scored'] for r in results)

    console.print(f"  Success rate: {successes}/{len(results)} ({100*successes/len(results):.0f}%)")
    console.print(f"  Total hearts: {total_hearts}")
    console.print(f"  Average hearts per episode: {total_hearts/len(results):.1f}")

    if successes > 0:
        console.print(f"\n[bold green]✓ Policy can score hearts on randomized maps![/bold green]")
    else:
        console.print(f"\n[bold red]✗ Policy fails on all tested seeds[/bold red]")

    sys.exit(0 if successes > 0 else 1)
