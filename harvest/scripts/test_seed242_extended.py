#!/usr/bin/env python3
"""Test seed 242 with extended steps to verify full pipeline."""

import sys
from pathlib import Path

# Add harvest to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from evaluate_harvest_single_seed import evaluate_single_seed  # type: ignore[import-not-found]


def main():
    print("Testing seed 242 with extended episode...")

    # Run seed 242 with default config (should use mission's max_steps)
    result = evaluate_single_seed(
        mission_name="machina_1.open_world",
        seed=242,
        verbose=True
    )

    if result:
        print("\n✓ Seed 242 completed!")
        print(f"Hearts gained: {result.get('hearts.gained', 0)}")
        print(f"Final inventory: C:{result.get('carbon.amount', 0)} O:{result.get('oxygen.amount', 0)} "
              f"G:{result.get('germanium.amount', 0)} Si:{result.get('silicon.amount', 0)}")
    else:
        print("\n✗ Seed 242 failed")

if __name__ == "__main__":
    main()
