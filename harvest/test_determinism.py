#!/usr/bin/env python3
"""Test script to verify determinism and measure failed moves."""

import sys
from pathlib import Path

# Add harvest directory to path
sys.path.insert(0, str(Path(__file__).parent))

from cogames.cli.mission import get_mission


def test_seed_determinism():
    """Test that the same seed produces identical results."""
    print("=" * 80)
    print("DETERMINISM TEST: Running seed 242 three times")
    print("=" * 80)

    _mission_name, env_config, _mission_obj = get_mission("training_facility.harvest")

    results = []
    for run_number in range(3):
        print(f"\n{'=' * 80}")
        print(f"RUN {run_number + 1}/3 - Seed 242")
        print(f"{'=' * 80}")

        # Create a simple evaluate call (not using the CLI evaluate which has different signature)
        from harvest.harvest_policy import HarvestPolicy
        from mettagrid.policy.policy_env_interface import PolicyEnvInterface
        from mettagrid.simulator.rollout import Rollout

        # Get policy class and create policies
        policy_env_info = PolicyEnvInterface.from_mg_cfg(env_config)
        policy = HarvestPolicy(policy_env_info)
        policies = [policy.agent_policy(i) for i in range(env_config.game.num_agents)]

        # Run rollout
        rollout = Rollout(
            config=env_config,
            policies=policies,
            seed=242,
            render_mode=None,
        )
        rollout.run_until_done()

        # Get stats from simulation
        sim = rollout._sim
        stats = sim.episode_stats
        failed_moves = stats.get("num_failed_moves", 0)
        hearts_delivered = stats.get("hearts_delivered", 0)
        hearts_crafted = stats.get("hearts_crafted", 0)

        print(f"\nRESULTS - Run {run_number + 1}:")
        print(f"  Failed Moves: {failed_moves}")
        print(f"  Hearts Crafted: {hearts_crafted}")
        print(f"  Hearts Delivered: {hearts_delivered}")

        results.append(
            {
                "failed_moves": failed_moves,
                "hearts_crafted": hearts_crafted,
                "hearts_delivered": hearts_delivered,
            }
        )

    # Check determinism
    print(f"\n{'=' * 80}")
    print("DETERMINISM CHECK")
    print(f"{'=' * 80}")

    all_same = all(
        r["failed_moves"] == results[0]["failed_moves"]
        and r["hearts_crafted"] == results[0]["hearts_crafted"]
        and r["hearts_delivered"] == results[0]["hearts_delivered"]
        for r in results
    )

    if all_same:
        print("✅ DETERMINISM VERIFIED: All runs produced identical results!")
        print(f"   Failed Moves: {results[0]['failed_moves']}")
        print(f"   Hearts Crafted: {results[0]['hearts_crafted']}")
        print(f"   Hearts Delivered: {results[0]['hearts_delivered']}")
    else:
        print("❌ DETERMINISM FAILED: Runs produced different results!")
        for i, r in enumerate(results):
            print(
                f"   Run {i + 1}: {r['failed_moves']} failed, "
                f"{r['hearts_crafted']} crafted, {r['hearts_delivered']} delivered"
            )

    return all_same


if __name__ == "__main__":
    success = test_seed_determinism()
    sys.exit(0 if success else 1)
