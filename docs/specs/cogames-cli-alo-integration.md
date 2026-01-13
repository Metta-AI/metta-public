# Spec: Cogames CLI Commands Integration (Alo stack)

## Context
The Cogames CLI command work depends on a graphite stack with these branches (linear order):
- `origin/rt-alo-package`
- `origin/rt-alo-plumbing`
- `origin/rt-cogames-eval-alo`
- `origin/rt-cogames-cli`
- `origin/rt-cogames-pickup`
- `origin/rt-app-backend-alo-scoring`

## Changes introduced by the Alo stack
- `rt-alo-package` adds the `packages/alo` module with assignments, rollouts, scoring, and tests.
- `rt-alo-plumbing` routes evaluation rollouts through `alo` and shifts single-episode runner usage.
- `rt-cogames-eval-alo` refactors `cogames.evaluate` and related CLI paths to use `alo` rollouts and assignment validation.
- `rt-cogames-cli` refines policy CLI parsing and updates the leaderboard CLI.
- `rt-cogames-pickup` adds `cogames pickup` and a new `cogames/pickup.py` flow, plus updates `scripts/run_evaluation.py`.
- `rt-app-backend-alo-scoring` wires app_backend scoring to `alo`.

## Command status (from the stack)
- `eval` / `evaluate`: wired through `alo.run_multi_episode_rollout` and assignment validation.
- `diagnose`: still uses `scripts/run_evaluation.py`, which was refactored to use `alo`'s pure single episode runner.
- `pickup`: new command wired in `cogames.main` and implemented in `cogames.pickup` using `alo` scoring.
- `scrimmage`: not present in the stack (no command or module).

## Test status
- `packages/alo` has new unit tests for assignments, rollouts, replay, and scoring.
- `cogames` only has minor updates to policy CLI parsing tests.
- No integration tests were added for `eval`, `diagnose`, `pickup`, or `scrimmage`.

## Work remaining
- Define and implement `cogames scrimmage` (command wiring, core logic, and tests).
- Add CLI integration tests for:
  - `eval` / `evaluate` (basic rollout and summary output)
  - `diagnose` (script entrypoint with a minimal policy)
  - `pickup` (scenario scoring and replay output)
- Ensure all CLI commands accept the same policy spec syntax and default device handling.
- Update docs/examples once the commands are stable.

## Acceptance criteria
- The four commands are available in `cogames --help` and run end-to-end.
- Each command has at least one automated test.
- The Alo stack is merged without breaking existing eval workflows.
