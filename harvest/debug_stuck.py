#!/usr/bin/env python3
"""Debug why agent gets stuck immediately."""

import logging
import sys

# Setup detailed logging
logging.basicConfig(
    level=logging.DEBUG,
    format='%(levelname)s - %(name)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)

from cogames.games import get_game_registry  # type: ignore  # noqa: E402
from harvest.harvest_policy import HarvestPolicy  # noqa: E402
from mettagrid.config.policy_env_info import PolicyEnvInfo  # type: ignore  # noqa: E402
from mettagrid.env import Mettagrid  # type: ignore  # noqa: E402

# Load machina_1.open_world
registry = get_game_registry()
game = registry.get('machina_1.open_world')

# Create environment
env = Mettagrid(game=game)

# Create policy
policy_env_info = PolicyEnvInfo.from_game(game)
harvest_policy_factory = HarvestPolicy(policy_env_info)
policy = harvest_policy_factory.agent_policy(agent_id=0)

# Run first 20 steps with detailed logging
obs, info = env.reset()
print(f"\n{'='*80}")
print(f"Initial position: ({obs.row}, {obs.col})")
print(f"Initial energy: {obs.energy}")
print(f"{'='*80}\n")

for step in range(20):
    action = policy.step(obs)
    print(f"Step {step}: Action={action.name} at pos=({obs.row},{obs.col})")

    obs, reward, terminated, truncated, info = env.step(action)

    print(f"  → New pos=({obs.row},{obs.col}), energy={obs.energy}, reward={reward}")

    if terminated or truncated:
        print(f"\nEpisode ended at step {step}")
        break

print(f"\n{'='*80}")
print("First 20 steps completed")
print(f"{'='*80}")
