#!/usr/bin/env -S uv run
"""Run a short CoGsGuard scripted rollout and sanity-check structure discovery."""

from __future__ import annotations

import argparse
import sys
from typing import Iterable

from cogames.policy.scripted_agent.cogsguard.debug_agent import DebugHarness
from cogames.policy.scripted_agent.cogsguard.types import StructureType


def _is_assembler_tag(name: str, tags: Iterable[str]) -> bool:
    tag_set = set(tags)
    return name in {"assembler", "main_nexus", "hub"} or bool({"assembler", "main_nexus", "hub"} & tag_set)


def _is_charger_tag(name: str, tags: Iterable[str]) -> bool:
    combined = {name, *tags}
    return any("charger" in tag or "supply_depot" in tag or "junction" in tag for tag in combined)


def _has_alignment_tag(name: str, tags: Iterable[str]) -> bool:
    combined = {name, *tags}
    return any("cogs" in tag or "clips" in tag for tag in combined)


def run_rollout(
    *,
    steps: int,
    num_agents: int,
    max_steps: int,
    seed: int,
    recipe_module: str,
    policy_uri: str,
) -> int:
    harness = DebugHarness.from_recipe(
        recipe_module=recipe_module,
        num_agents=num_agents,
        max_steps=max_steps,
        seed=seed,
        policy_uri=policy_uri,
    )

    assembler_seen = False
    assembler_missing = 0
    charger_alignment_checks = 0
    charger_alignment_mismatches = 0
    neutral_charger_checks = 0
    neutral_charger_mismatches = 0

    for _ in range(steps):
        harness.step(1)
        for agent_id in range(harness.num_agents):
            policy = harness.agent_policies[agent_id]
            base_policy = policy._base_policy if hasattr(policy, "_base_policy") else policy
            state = harness.get_agent_state(agent_id)
            if state is None or state.current_obs is None:
                continue
            parsed = base_policy._parse_observation(state, state.current_obs)
            for pos, obj_state in parsed.nearby_objects.items():
                obj_name = obj_state.name.lower()
                obj_tags = [tag.lower() for tag in obj_state.tags]

                if _is_assembler_tag(obj_name, obj_tags):
                    assembler_seen = True
                    if state.stations.get("assembler") is None:
                        assembler_missing += 1

                if not _is_charger_tag(obj_name, obj_tags):
                    continue

                expected_alignment = None
                if _has_alignment_tag(obj_name, obj_tags):
                    if any("cogs" in tag for tag in obj_tags):
                        expected_alignment = "cogs"
                    elif any("clips" in tag for tag in obj_tags):
                        expected_alignment = "clips"
                elif obj_state.clipped > 0:
                    expected_alignment = "clips"

                struct = state.structures.get(pos)
                if struct is None or struct.structure_type != StructureType.CHARGER:
                    continue

                if expected_alignment is not None:
                    charger_alignment_checks += 1
                    if struct.alignment != expected_alignment:
                        charger_alignment_mismatches += 1
                    continue

                neutral_charger_checks += 1
                if struct.alignment == "clips":
                    neutral_charger_mismatches += 1

    print("Cogsguard rollout sanity check")
    print(f"- steps: {steps}")
    print(f"- assembler seen: {assembler_seen}")
    print(f"- assembler missing in stations: {assembler_missing}")
    print(f"- tagged/clipped chargers checked: {charger_alignment_checks}")
    print(f"- tagged/clipped charger mismatches: {charger_alignment_mismatches}")
    print(f"- neutral chargers checked: {neutral_charger_checks}")
    print(f"- neutral chargers flagged as clips: {neutral_charger_mismatches}")

    if assembler_seen and assembler_missing:
        return 1
    if charger_alignment_mismatches:
        return 1
    if neutral_charger_mismatches:
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps", type=int, default=120)
    parser.add_argument("--agents", type=int, default=10)
    parser.add_argument("--max-steps", type=int, default=1000)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--recipe", default="recipes.experiment.cogsguard")
    parser.add_argument("--policy-uri", default="metta://policy/cogsguard?scrambler=1&miner=4")
    args = parser.parse_args()

    return run_rollout(
        steps=args.steps,
        num_agents=args.agents,
        max_steps=args.max_steps,
        seed=args.seed,
        recipe_module=args.recipe,
        policy_uri=args.policy_uri,
    )


if __name__ == "__main__":
    raise SystemExit(main())
