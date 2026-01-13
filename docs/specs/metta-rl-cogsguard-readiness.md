# Spec: Metta RL Training Readiness for Cogsguard

## Context
- David's Cogsguard stack appears on `origin/daveey-cogsguard-v2`.
- The stack adds a new Cogsguard mission and stations inside the existing `cogames.cogs_vs_clips` package.
- The experiment recipe `recipes/experiment/cogsguard.py` now uses `make_cogsguard_mission` and sets the suite name to `cogsguard`.
- Mettagrid adds new handler/filter/mutation configuration, plus AOE and collective inventory behaviors that Cogsguard relies on.

## Changes observed in `origin/daveey-cogsguard-v2`
- New Cogsguard mission config (`CogsGuardMission`) with its own resources, vibes, collectives, and station object set.
- New station configs for Cogsguard (junctions, hubs, gear stations, extractor chests).
- New `CogConfig` describing Cog agent inventory limits and modifiers.
- New handler/filter/mutation config modules in mettagrid and new AOE/filter tests.
- `recipes/experiment/cogsguard.py` simplified to call `make_cogsguard_mission` and uses suite `cogsguard`.

## Training pipeline impact points (current main)
- `packages/cogames/src/cogames/train.py` hard-codes `env_name = "cogames.cogs_vs_clips"`.
- Many recipes and evaluation utilities refer to `suite="cogs_vs_clips"` and import mission lists from `cogames.cogs_vs_clips`.
- Mission listing endpoints in gridworks are tied to `cogames.cogs_vs_clips` imports.

## Requirements
- Decide the naming strategy:
  - Option A: keep module path `cogames.cogs_vs_clips` but add a `cogsguard` suite name and mission list.
  - Option B: rename the module path to `cogames.cogsguard` and update all imports, suite names, and docs.
- Update training entrypoints to target Cogsguard by default (or via a config switch):
  - `cogames.train` env name
  - recipe suite names (`SimulationConfig.suite`)
  - evaluation/diagnostic mission selection
- Confirm policy tokenization handles new resources/vibes/collectives without special cases.
- Update any explicit resource/vibe assumptions in training or evaluation utilities.
- Ensure gridworks mission listing and any API routes include Cogsguard missions.
- Add a minimal smoke test that trains or evaluates a Cogsguard mission.

## Open questions
- Is the goal a full rename away from `cogs_vs_clips`, or a new Cogsguard mode living inside the same package?
- Which mission set is the default for training and evaluation once Cogsguard lands?

## Acceptance criteria
- Training can start on Cogsguard with a single command and no manual edits.
- Evaluation/diagnose workflows run on Cogsguard missions.
- At least one automated test covers Cogsguard rollout or config construction.
