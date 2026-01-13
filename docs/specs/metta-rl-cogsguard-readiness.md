# Spec: Metta RL Training Readiness for Cogsguard

## Goals
- Make Cogsguard trainable end-to-end with the existing Metta RL stack.
- Ensure PPO and behavioral cloning (BC) workflows remain functional after the Cogsguard changes.
- Define the minimal changes required for training, evaluation, and curriculum tooling to target Cogsguard.

## Non-goals
- Redesigning the Cogsguard gameplay or reward structure.
- Reworking training infrastructure beyond the changes needed for Cogsguard compatibility.

## Background (what lands in David's stack)
The Cogsguard work currently lives on `origin/daveey-cogsguard-v2` and introduces:
- A new `CogsGuardMission` and `CogConfig` in `packages/cogames/src/cogames/cogs_vs_clips`.
- New station configs (junction/hub/gear/extractor/chest) and AOE/collective mechanics.
- A Cogsguard arena site and a `make_cogsguard_mission` helper.
- A recipe update: `recipes/experiment/cogsguard.py` now calls `make_cogsguard_mission` and sets `suite="cogsguard"`.
- Mettagrid adds handler/filter/mutation configs and tests to support the new object interactions.

## Decision: naming strategy
We need a clear decision on how Cogsguard is surfaced:
- Option A: keep module path `cogames.cogs_vs_clips`, introduce a `cogsguard` suite and mission set.
- Option B: move to a new module path `cogames.cogsguard` and update all imports.

This spec assumes Option A unless we explicitly decide to rename.

## Training surface area review (what must work)

### PPO training
Key files and workflows that must continue to work and/or be updated to Cogsguard:
- Core PPO training recipe: `recipes/experiment/cogs_v_clips.py` (curriculum, eval suite, TrainTool).
- Standard env/mission recipes that wrap the core: `recipes/experiment/machina_1.py` and other `recipes/experiment/cvc/*` curricula.
- Training entrypoint defaults: `packages/cogames/src/cogames/train.py` hard-codes `env_name = "cogames.cogs_vs_clips"`.
- Evaluation utilities: `packages/cogames/scripts/run_evaluation.py` and `cogames.evaluate` use mission suites and env configs.

Cogsguard readiness means we can target Cogsguard missions from these PPO recipes without hand-editing.

### Behavioral cloning (BC)
BC in this repo appears in three modes and all must remain compatible:

1) Supervised learning (teacher actions)
- Loss: `metta/rl/loss/action_supervised.py` (exposed as `losses.supervisor`).
- Integration: `metta/rl/training/teacher.py` via `TeacherConfig(mode="supervisor")` and `TrainingEnvironmentConfig.supervisor_policy_uri`.

2) Scripted agent cloning (sliced cloner)
- Loss: `metta/rl/loss/sliced_scripted_cloner.py` (enabled via `TeacherConfig(mode="sliced_cloner")`).
- Recipes:
  - `recipes/experiment/cvc/cloner.py`
  - `recipes/experiment/cvc/sliced_cloner.py`
  - `recipes/experiment/cvc/machina1_cloner.py`

3) Kickstarting from pre-trained agents
- Losses: `kickstarter`, `sliced_kickstarter`, `logit_kickstarter`, `eer_kickstarter`, `sl_checkpointed_kickstarter` in `metta/rl/loss/*`.
- Recipes: `recipes/experiment/abes/kickstart/*` (e.g., `sliced.py`, `logit.py`, `checked.py`).

Cogsguard must not break any of these by changing env name, observation/token layouts, resource/vibe lists, or mission selection logic.

## Requirements

### Core compatibility
- Cogsguard missions must be discoverable by training and evaluation tooling.
- PPO and BC recipes must be able to select Cogsguard missions/suites by configuration (not manual code edits).
- Policy tokenization and action space construction must handle Cogsguard resources/vibes/collectives.

### Required code updates (expected)
- Training defaults:
  - Update `packages/cogames/src/cogames/train.py` to target Cogsguard explicitly or accept a config switch.
- Recipes:
  - Add Cogsguard equivalents or switches to `recipes/experiment/cogs_v_clips.py` and relevant `recipes/experiment/cvc/*` recipes.
- Evaluation tooling:
  - Extend mission discovery (`cogames.cli.mission`, `cogames.evaluate`, `run_evaluation.py`) to include Cogsguard missions.
- Gridworks/API:
  - Mission listing endpoints should include Cogsguard missions.

## Plan (minimal)
1) Decide naming strategy (Option A vs B).
2) Wire Cogsguard mission set into training and evaluation entrypoints.
3) Update PPO and BC recipes to support Cogsguard mission selection.
4) Verify scripted-cloner and kickstarter modes run on Cogsguard without action/vibe/resource mismatches.
5) Add a minimal smoke test that builds a Cogsguard env and runs a short rollout.

## Risks
- Action/vibe count mismatches in BC or evaluation (especially for scripted cloners and pre-trained policies).
- Training defaults silently pointing at `cogs_vs_clips` instead of Cogsguard.
- Mission discovery missing Cogsguard, causing empty eval suites.

## Open questions
- Are we keeping `cogames.cogs_vs_clips` as the module path, or renaming to `cogames.cogsguard`?
- Which Cogsguard mission(s) should be the default training target?

## Acceptance criteria
- PPO: A `TrainTool` can run Cogsguard with no code edits.
- BC: supervised, scripted-cloner, and kickstarter modes run on Cogsguard without action/vibe/resource mismatches.
- Evaluation/diagnose can run Cogsguard missions and return results.
- At least one automated test covers Cogsguard env creation or a short rollout.
