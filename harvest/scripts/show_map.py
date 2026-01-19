#!/usr/bin/env python3
"""Show a 22x22 grid view of the map at given coordinates or centered on agent at a step."""

import logging
import os
import sys
from pathlib import Path

from cogames.cli.mission import get_mission
from harvest.harvest_policy import HarvestPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator.rollout import Rollout

# Add parent directories to path (must be after imports for proper module resolution)
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

# Suppress logging unless explicitly enabled
logging.disable(logging.CRITICAL)
os.environ['PYTHONWARNINGS'] = 'ignore'


def show_map_at_step(mission_name: str, step: int, seed: int = 42):
    """Show 22x22 map grid centered on agent at given step.

    Args:
        mission_name: Mission to run (e.g., "machina_1.open_world")
        step: Step number to run simulation to
        seed: Random seed for map generation
    """
    print(f"Loading mission: {mission_name} (seed={seed})")
    print(f"Running simulation for {step} steps...")

    mission_name_full, env_config, _ = get_mission(mission_name)
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_config)
    policy = HarvestPolicy(policy_env_info)
    policies = [policy.agent_policy(i) for i in range(env_config.game.num_agents)]

    rollout = Rollout(config=env_config, policies=policies, seed=seed, render_mode=None)

    # Run simulation to the specified step
    for s in range(step):
        rollout.step()
        if (s + 1) % 500 == 0:
            print(f"  Step {s + 1}/{step}")

    # Get agent position from grid_objects (not from policy state which is relative)
    sim = rollout._sim
    grid_objs = sim.grid_objects()

    # Find the first agent in the grid
    agent_row, agent_col = None, None
    for obj_data in grid_objs.values():
        if 'agent' in obj_data['type_name']:
            agent_row = obj_data['r']
            agent_col = obj_data['c']
            break

    if agent_row is None or agent_col is None:
        print("Error: Could not find agent in grid")
        return

    print(f"Agent at step {step}: ({agent_row}, {agent_col})")
    print()

    # Now show the map centered on agent
    show_map_grid_impl(rollout, mission_name, agent_row, agent_col, seed, agent_pos=(agent_row, agent_col))


def show_map_grid(mission_name: str, center_row: int, center_col: int, seed: int = 42):
    """Show 22x22 map grid centered on given coordinates.

    Args:
        mission_name: Mission to run (e.g., "machina_1.open_world")
        center_row: Row coordinate (y) to center on
        center_col: Column coordinate (x) to center on
        seed: Random seed for map generation
    """
    # Setup - just create the environment, no policy
    print(f"Loading mission: {mission_name} (seed={seed})")
    mission_name_full, env_config, _ = get_mission(mission_name)

    # Create rollout with no policies to just get the map
    rollout = Rollout(config=env_config, policies=[], seed=seed, render_mode=None)

    # Step once to initialize the grid
    rollout.step()

    show_map_grid_impl(rollout, mission_name, center_row, center_col, seed, agent_pos=None)


def show_map_grid_impl(rollout: Rollout, mission_name: str, center_row: int, center_col: int,
                       seed: int, agent_pos: tuple[int, int] | None = None):
    """Internal implementation for rendering map grid.

    Args:
        rollout: Rollout object with initialized simulation
        mission_name: Mission name for display
        center_row: Row to center on
        center_col: Column to center on
        seed: Random seed for display
        agent_pos: Optional (row, col) tuple of agent position to mark with @
    """
    # Access the simulation and get map dimensions
    sim = rollout._sim
    map_height = sim.map_height
    map_width = sim.map_width

    print(f"Map dimensions: {map_height}x{map_width}")

    # Validate coordinates
    if center_row < 0 or center_row >= map_height or center_col < 0 or center_col >= map_width:
        print(f"\n⚠️  Warning: Center point ({center_row}, {center_col}) is outside map bounds!")
        print(f"   Valid range: row [0, {map_height-1}], col [0, {map_width-1}]")
        print()

    # Build a position -> object type mapping
    grid_objs = sim.grid_objects()
    position_map = {}
    for obj_data in grid_objs.values():
        r, c = obj_data['r'], obj_data['c']
        type_name = obj_data['type_name']
        position_map[(r, c)] = type_name

    # Calculate grid bounds (22x22 centered on given coordinates)
    grid_size = 22
    half = grid_size // 2

    row_start = center_row - half
    row_end = center_row + half
    col_start = center_col - half
    col_end = center_col + half

    # Print map
    print(f"22x22 Map centered on (row={center_row}, col={center_col}):")
    print("="*80)

    # Column header
    print("     ", end="")
    for c in range(col_start, col_end):
        if c % 5 == 0:
            print(f"{c:4d}", end="")
        else:
            print("    ", end="")
    print()

    print("     ", end="")
    for c in range(col_start, col_end):
        print(f" {c%10}", end="  ")
    print()

    # Map rows
    for r in range(row_start, row_end):
        # Row label
        print(f"{r:3d}: ", end="")

        for c in range(col_start, col_end):
            # Check if out of bounds
            if r < 0 or r >= map_height or c < 0 or c >= map_width:
                print(" X ", end="")
                continue

            # Show what's in this cell
            # Priority: agent position > center marker > objects > empty
            if agent_pos is not None and (r, c) == agent_pos:
                print(" @ ", end="")  # Agent
            elif (r, c) == (center_row, center_col) and agent_pos != (center_row, center_col):
                print(" + ", end="")  # Center marker (only if not where agent is)
            elif (r, c) not in position_map:
                print(" . ", end="")  # Empty
            else:
                type_name = position_map[(r, c)]
                if 'wall' in type_name:
                    print(" # ", end="")
                elif 'assembler' in type_name:
                    print(" A ", end="")
                elif 'chest' in type_name:
                    print(" C ", end="")
                elif 'charger' in type_name:
                    print(" H ", end="")
                elif 'carbon' in type_name and 'extractor' in type_name:
                    print(" c ", end="")
                elif 'oxygen' in type_name and 'extractor' in type_name:
                    print(" o ", end="")
                elif 'germanium' in type_name and 'extractor' in type_name:
                    print(" g ", end="")
                elif 'silicon' in type_name and 'extractor' in type_name:
                    print(" s ", end="")
                elif 'agent' in type_name:
                    print(" a ", end="")  # Other agents (lowercase)
                else:
                    print(f" {type_name[0]} ", end="")

        print()

    print("\nLegend:")
    if agent_pos is not None:
        print("  @ = Agent (player)")
        print("  a = Other agents")
    else:
        print("  + = Center point ({}, {})".format(center_row, center_col))
        print("  @ = Agent")
    print("  A = Assembler")
    print("  C = Chest")
    print("  H = Charger (Heart recharge station)")
    print("  c/o/g/s = Carbon/Oxygen/Germanium/Silicon extractor")
    print("  # = Wall")
    print("  . = Empty")
    print("  X = Out of bounds")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Show 22x22 map grid at coordinates or centered on agent at a step"
    )
    parser.add_argument("row", type=int, nargs="?", help="Center row coordinate (y) - required if not using --step")
    parser.add_argument("col", type=int, nargs="?", help="Center column coordinate (x) - required if not using --step")
    parser.add_argument("--mission", default="machina_1.open_world", help="Mission name")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for map generation")
    parser.add_argument("--step", type=int, help="Run simulation to this step and center on agent")

    args = parser.parse_args()

    # Validate arguments
    if args.step is not None:
        # Using --step mode
        if args.row is not None or args.col is not None:
            parser.error("Cannot specify row/col when using --step")
        show_map_at_step(args.mission, args.step, args.seed)
    else:
        # Using row/col mode
        if args.row is None or args.col is None:
            parser.error("Must specify both row and col, or use --step")
        show_map_grid(args.mission, args.row, args.col, args.seed)
