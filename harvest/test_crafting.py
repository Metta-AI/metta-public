#!/usr/bin/env python3
"""Test script to debug heart crafting."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from cogames.cli.mission import get_mission
from mettagrid.simulator.rollout import Rollout
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from harvest.harvest_policy import HarvestPolicy


def test_crafting():
    """Test heart crafting with detailed logging."""
    mission_name, env_config, _mission_obj = get_mission("training_facility.harvest")

    # Create policy
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_config)
    policy = HarvestPolicy(policy_env_info)
    policies = [policy.agent_policy(i) for i in range(env_config.game.num_agents)]

    # Run rollout
    print("Running 1000 steps to observe heart crafting behavior...")
    rollout = Rollout(
        config=env_config,
        policies=policies,
        seed=242,
        render_mode=None,
    )

    # Run for 5000 steps and check stats periodically
    for step in range(5000):
        rollout.step()

        # Check stats every 500 steps
        if (step + 1) % 500 == 0:
            stats = rollout._sim.episode_stats
            hearts_crafted = stats.get("game", {}).get("assembler.heart.created", 0)
            hearts_delivered = stats.get("game", {}).get("chest.heart.deposited", 0)
            failed_moves = stats.get("agent", [{}])[0].get("action.move.failed", 0) if stats.get("agent") else 0
            print(f"\nStep {step + 1}:")
            print(f"  Hearts crafted: {hearts_crafted}")
            print(f"  Hearts delivered: {hearts_delivered}")
            print(f"  Failed moves: {failed_moves}")

    # Final check
    stats = rollout._sim.episode_stats
    print(f"\nFinal stats after 5000 steps:")
    print(f"  {stats}")

    # Check if hearts were crafted (using correct stat keys)
    hearts_crafted = stats.get("game", {}).get("assembler.heart.created", 0)
    hearts_delivered = stats.get("game", {}).get("chest.heart.deposited", 0)

    if hearts_crafted > 0:
        print(f"\n✅ SUCCESS: {hearts_crafted} hearts crafted, {hearts_delivered} delivered")
    else:
        print(f"\n❌ PROBLEM: No hearts crafted (delivered: {hearts_delivered})")
        print("\nCheck harvest_detailed.log for detailed agent logs")


if __name__ == "__main__":
    test_crafting()
