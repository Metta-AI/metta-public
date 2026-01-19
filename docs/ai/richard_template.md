# Richard Higgins - Candidate Codex slash commands (workspace/metta)

These templates are distilled from Codex CLI session logs for `/Users/relh/Code/workspace/metta`. They are phrased as
candidate slash commands with parameter placeholders so they can be turned into skills/commands later.

## Review and PR workflow

### /review-main

- Intent: Review the diff against `main` (merge-base) and return prioritized, actionable findings.
- Template:
  "Review the code changes against the base branch 'main'. Start by finding the merge diff between the current branch
  and main's upstream (git merge-base HEAD "$(git rev-parse --abbrev-ref "main@{upstream}")"), then run git diff against
  that SHA. Provide prioritized, actionable findings."
- Params: `base=main`, `paths=`, `focus=`

### /audit-origin-main

- Intent: Audit branch vs `origin/main` to ensure minimal, intentional changes; call out extra files or drift.
- Template:
  "Audit our branch compared to origin/main. Identify anything unnecessary or unrelated, and suggest cleanups to reduce
  the diff while keeping required behavior."
- Params: `paths=`, `keep=`

### /pr-summary

- Intent: Generate a clear PR summary from the current diff.
- Template:
  "Write a clear PR summary for the current branch vs main. Include the why, key changes, and any notable risks."
- Params: `base=main`, `format=bullets|paragraph`

### /graphite-stack

- Intent: Split current branch into a Graphite stack and draft titles/descriptions.
- Template:
  "Split this branch into a stacked PR series (Graphite). Propose the stack boundaries, then set titles and PR
  descriptions for each."
- Params: `count=`, `theme=`, `base=main`

## CI, lint, and tests

### /check-ci

- Intent: Check CI status (gh/gt), summarize failures, and optionally fix.
- Template:
  "Use gh/gt to check CI for the current PR/branch. Summarize failing jobs and fix the root cause(s) if possible."
- Params: `pr=`, `fix=true|false`

### /lint-fix

- Intent: Run lint autofix and address remaining issues.
- Template:
  "Run `metta lint --fix`, resolve remaining lint errors, and summarize what changed."
- Params: `paths=`, `explain=true|false`

### /pytest-debug

- Intent: Run targeted tests, debug failures, and fix.
- Template:
  "Run the appropriate pytest (or `metta pytest --changed`). Investigate failures, fix them, and summarize root cause
  and resolution."
- Params: `tests=`, `changed=true|false`

## Run / evaluate commands

### /cogames-train

- Intent: Run a quick `cogames train` for a specified mission/variants.
- Template:
  "Run `uv run cogames train --mission <mission> --variant <v1> [--variant <v2> ...]` with a short timestep cap and
  report key metrics."
- Params: `mission=`, `variants=`, `timesteps=`

### /cogames-play

- Intent: Run a `cogames play` command for a specified mission/policy.
- Template:
  "Run `uv run cogames play --mission <mission> --cogs <n> -p <policy>` and summarize observed behavior/issues."
- Params: `mission=`, `cogs=`, `policy=`, `timeout=`

### /cogames-eval

- Intent: Run evaluation script and summarize results.
- Template:
  "Run `uv run packages/cogames/scripts/run_evaluation.py --agent <agent> --cogs <n> --repeats <n>` and summarize the
  results and any regressions."
- Params: `agent=`, `cogs=`, `repeats=`

### /run-recipe

- Intent: Run a recipe via `./tools/run.py` (train/play/evaluate) and summarize outcome.
- Template:
  "Run `uv run ./tools/run.py <recipe>.<mode> <args...>` (with a reasonable timeout) and summarize the outcome."
- Params: `recipe=`, `mode=train|play|evaluate`, `args=`, `timeout=`

## Merge maintenance

### /resolve-merge-main

- Intent: Merge/rebase `origin/main`, resolve conflicts, and preserve intended changes.
- Template:
  "Merge/rebase origin/main, resolve conflicts by keeping main's behavior where possible while preserving our intended
  changes, then summarize the resolutions."
- Params: `strategy=merge|rebase`, `paths=`
