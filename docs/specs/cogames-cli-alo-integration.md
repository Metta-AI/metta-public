# Spec: Cogames CLI Commands Integration (Alo stack)

## Goals
- Deliver four CLI commands (`eval/evaluate`, `diagnose`, `pickup`, `scrimmage`) with consistent policy spec handling.
- Ensure evaluation and scoring flows use the Alo rollouts/assignments path.
- Clarify current progress: what the Alo stack covers and what is still missing.

## Non-goals
- Changing training pipelines or reward definitions.
- Redesigning the Alo scoring methodology.

## Command definitions

### 1) `cogames eval` / `cogames evaluate`
Purpose: evaluate one or more policies across a mission set.
- Inputs: policies (policy specs), missions or mission sets, number of episodes, seed, action timeout, replay output.
- Behavior: runs multi-episode rollouts with assignment proportions; outputs per-mission summaries and an overall table.
- Implementation in stack: `packages/cogames/src/cogames/evaluate.py` refactored to use Alo rollouts and validation.

### 2) `cogames diagnose`
Purpose: run diagnostic evaluation suites for a policy checkpoint.
- Inputs: policy spec, mission set selector (diagnostic/integrated/spanning/tournament), cogs count, seed.
- Behavior: shell-style wrapper around `packages/cogames/scripts/run_evaluation.py` with a consistent CLI.
- Implementation in stack: `run_evaluation.py` updated to use Alo’s pure single-episode runner.

### 3) `cogames pickup`
Purpose: evaluate a candidate policy against a pool of other agents ("whoever is around").
- Inputs: candidate spec, pool specs, episodes, cogs count, seed, replay output.
- Default pool: `thinky` + `ladybug` (always-available scripted agents).
- Behavior: mixes the candidate with pool agents across scenarios, computes VOR (value-over-replacement), and prints scenario tables.
- Implementation in stack: `packages/cogames/src/cogames/pickup.py` + command wiring in `packages/cogames/src/cogames/main.py`.

### 4) `cogames scrimmage`
Purpose: "play yourself" as a full team (single policy controls all agents; no other agents).
- Inputs: policy spec, cogs count, episodes, seed, replay output.
- Behavior: assigns the same policy to every agent slot and reports performance (no pool mixing).
- Current status: not implemented in the Alo stack.

## Alo stack changes (summary)
The graphite stack is linear:
- `origin/rt-alo-package` → `origin/rt-alo-plumbing` → `origin/rt-cogames-eval-alo` → `origin/rt-cogames-cli` → `origin/rt-cogames-pickup` → `origin/rt-app-backend-alo-scoring`.

What it adds:
- New `packages/alo` module with assignments/rollouts/scoring and tests.
- Evaluation flow refactor to use Alo for multi-episode rollouts.
- CLI policy parsing updates and a new `pickup` command.
- `run_evaluation.py` updated to use Alo’s single-episode runner.

## Progress assessment
- `eval/evaluate`: implemented via Alo rollouts. ✅
- `diagnose`: still script-driven but now uses Alo runner. ✅
- `pickup`: implemented (candidate vs pool, VOR scoring). ✅
- `scrimmage`: not implemented. ❌

If the stack merges as-is, it does **not** fully satisfy the four-command requirement because scrimmage is missing.

## Work remaining
- Implement `cogames scrimmage` command:
  - wire CLI in `packages/cogames/src/cogames/main.py`.
  - implement logic (can reuse Alo rollouts with all assignments pointing to the same policy).
  - add a minimal output summary (score + replay paths).
- Ensure `pickup` defaults to `thinky` + `ladybug` when no pool is provided.
- Add CLI integration tests for all four commands.

## Acceptance criteria
- All four commands appear in `cogames --help` and run end-to-end.
- `pickup` defaults to a pool of `thinky` + `ladybug`.
- `scrimmage` runs with a single policy controlling all agents.
- At least one automated test exists for each command.
