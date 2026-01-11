#!/usr/bin/env python3
"""Run HarvestPolicy on machina_1.open_world to test fixes."""

import sys
import logging

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('harvest.log', mode='w'),  # Overwrite previous log
        logging.StreamHandler(sys.stdout)
    ]
)

print("Loading game and policy...")

# Import after logging setup
from cogames.games import get_game_registry  # type: ignore
from mettagrid.env import Mettagrid  # type: ignore
from harvest.harvest_policy import HarvestPolicy

# Load machina_1.open_world
registry = get_game_registry()
game = registry.get('machina_1.open_world')
print(f"Game: {game.name}")
print(f"Map size: {game.map_height}x{game.map_width}")

# Create environment
env = Mettagrid(game=game)

# Create policy with PolicyEnvInfo from game
from mettagrid.config.policy_env_info import PolicyEnvInfo  # type: ignore
policy_env_info = PolicyEnvInfo.from_game(game)
harvest_policy_factory = HarvestPolicy(policy_env_info)
policy = harvest_policy_factory.agent_policy(agent_id=0)

# Run episode
print("\nStarting episode...")
obs, info = env.reset()
print(f"Initial position: ({obs.row}, {obs.col})")
print(f"Initial energy: {obs.energy}")

total_reward = 0
step_count = 0
max_steps = 2000

for step in range(max_steps):
    action = policy.step(obs)
    obs, reward, terminated, truncated, info = env.step(action)
    total_reward += reward
    step_count = step + 1

    if step % 100 == 0:
        print(f"Step {step}: pos=({obs.row},{obs.col}) energy={obs.energy} reward={total_reward}")

    if terminated or truncated:
        print(f"\nEpisode ended at step {step_count}")
        break

# Print final stats
print(f"\n{'='*60}")
print(f"FINAL RESULTS")
print(f"{'='*60}")
print(f"Steps: {step_count}/{max_steps}")
print(f"Final position: ({obs.row}, {obs.col})")
print(f"Final energy: {obs.energy}")
print(f"Inventory:")
print(f"  Carbon:     {obs.inventory.get('carbon', 0)}")
print(f"  Oxygen:     {obs.inventory.get('oxygen', 0)}")
print(f"  Germanium:  {obs.inventory.get('germanium', 0)}")
print(f"  Silicon:    {obs.inventory.get('silicon', 0)}")
print(f"  Hearts:     {obs.inventory.get('heart', 0)}")
print(f"Total reward: {total_reward}")
print(f"{'='*60}")

# Analyze logs
print("\nAnalyzing logs...")
import subprocess

commands = [
    ("Pathfinding successes", ["grep", "-c", "PATHFIND.*Path found", "harvest.log"]),
    ("Pathfinding failures", ["grep", "-c", "PATHFIND.*No path found", "harvest.log"]),
    ("MapManager frontiers", ["grep", "-c", "EXPLORE.*MapManager frontier", "harvest.log"]),
    ("Extractor navigation", ["grep", "-c", "GATHER.*Navigating to known.*extractor", "harvest.log"]),
]

for desc, cmd in commands:
    try:
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            count = result.stdout.strip()
            print(f"  {desc}: {count}")
        else:
            print(f"  {desc}: 0")
    except Exception as e:
        print(f"  {desc}: error ({e})")

print(f"\nFull logs saved to harvest.log")
