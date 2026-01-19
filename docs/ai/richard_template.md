# Richard Higgins - Template Command Candidates

This file collects candidate Codex slash commands (skills) derived from local session logs. Append new sections per
workspace to keep contributions merge-friendly.

## Dummyspace Metta (/Users/relh/Code/dummyspace/metta)

Source notes:
- Logs scanned: ~/.codex/sessions/2025 and ~/.codex/sessions/2026
- Workspace filter: /Users/relh/Code/dummyspace/metta
- Prompts observed: 1452 across 199 session files (user prompts only)

### /review-main
- Intent: Review branch changes against main with a merge-base diff and return prioritized findings.
- Typical ask: "Review the code changes against the base branch 'main'... Run git diff <merge-base> and provide prioritized, actionable findings."
- Template:
  - Compute merge base when not provided: `git merge-base HEAD "$(git rev-parse --abbrev-ref "main@{u}")"`
  - Run: `git diff <merge-base>`
  - Output: prioritized findings, risks, and suggested fixes.

### /pr-summary
- Intent: Audit branch vs main and write a short PR summary (what changed, why, tests, risks).
- Typical ask: "Can you audit our branch vs main and write a PR summary for us?"
- Template:
  - Summarize scope, key files, and behavior changes.
  - Note tests run or recommend targeted tests.

### /merge-conflicts
- Intent: Resolve merge conflicts (often after main updates), preserve main where required, explain key resolutions.
- Typical ask: "Can you resolve the merge conflicts... and explain what the diff is about?"
- Template:
  - Resolve conflicts, highlight any non-trivial decisions.
  - Provide a short explanation of the final shape.

### /lint-fix
- Intent: Run lint auto-fix and address remaining issues.
- Typical ask: "Can you run metta lint --fix and address the issues?"
- Template:
  - Run: `metta lint --fix`
  - Fix any remaining lint errors and summarize changes.

### /run-and-triage
- Intent: Run one or more commands and report errors/root cause (often training or eval).
- Typical ask: "Run ./devops/run.sh train ... and tell me what errors you see."
- Template:
  - Execute the provided command(s).
  - Summarize failures, point to offending files, propose fixes.

### /checkpoint-find
- Intent: Locate a checkpoint for a run id and provide the next command to use it.
- Typical ask: "Investigate this run and find a checkpoint for it; I think they save every N."
- Template:
  - Find latest checkpoint for a run id.
  - Return a follow-up command (often `cogames play ...` or eval).

### /policy-play
- Intent: Produce a working `cogames play` command for a given policy or run.
- Typical ask: "Give me a play command for this policy."
- Template:
  - Use provided policy/run id, mission, cogs, and variant to build `cogames play`.

### /sync-nim-python
- Intent: Compare Nim vs Python scripted agent implementations and port missing behavior.
- Typical ask: "Compare the python version with our nim version and port over any missing/different functionality."
- Template:
  - Enumerate functional differences.
  - Port or align behavior and update tests/docs as needed.

## Workspace Metta (/Users/relh/Code/workspace/metta)

Notes:
- These were observed in `/Users/relh/Code/workspace/metta`.
- Overlaps with the dummyspace list above are omitted here to reduce duplication.

### /audit-origin-main
- Intent: Audit branch vs origin/main for unnecessary changes and suggest cleanups.
- Typical ask: "Audit our branch compared to origin/main to make sure we dont have unnecessary additions."
- Template:
  - Run `git diff origin/main` (or merge-base as needed).
  - Call out extraneous files/changes and propose reductions.

### /graphite-stack
- Intent: Split the branch into a Graphite stack and draft titles/descriptions.
- Typical ask: "Split our branch into a few separate stacked PR's a la Graphite."
- Template:
  - Propose stack boundaries.
  - Create/update PR titles and descriptions.

### /check-ci
- Intent: Use gh/gt to check CI status and summarize failures (optionally fix).
- Typical ask: "Check CI with gh/gt and fix whatever issues you find."
- Template:
  - Fetch CI results for the current PR/branch.
  - Summarize failing jobs and propose fixes.

### /pytest-debug
- Intent: Run targeted pytest, debug failures, and fix.
- Typical ask: "Run pytest and investigate why we aren't passing tests."
- Template:
  - Run `metta pytest --changed` or the requested test target.
  - Investigate failures and summarize root cause + fix.

### /cogames-train
- Intent: Run a quick `cogames train` for a specified mission/variants.
- Typical ask: "Give me a full cogames train command with more missions."
- Template:
  - Run `uv run cogames train --mission <mission> --variant <v1> ...`.
  - Report key metrics and issues.

### /cogames-play
- Intent: Run a `cogames play` command for a specified mission/policy.
- Typical ask: "Give me a cogames play command to run this policy."
- Template:
  - Run `uv run cogames play --mission <mission> --cogs <n> -p <policy>`.
  - Summarize observed behavior/issues.

### /cogames-eval
- Intent: Run evaluation script and summarize results.
- Typical ask: "Run run_evaluation.py for agent X and summarize the outcome."
- Template:
  - Run `uv run packages/cogames/scripts/run_evaluation.py --agent <agent> --cogs <n> --repeats <n>`.
  - Summarize results/regressions.

### /run-recipe
- Intent: Run a recipe via `./tools/run.py` (train/play/evaluate) and summarize outcome.
- Typical ask: "Run ./tools/run.py <recipe>.<mode> and summarize the outcome."
- Template:
  - Run `uv run ./tools/run.py <recipe>.<mode> <args...>` with a reasonable timeout.
  - Summarize outcome and errors.

### /resolve-merge-main
- Intent: Merge/rebase origin/main, resolve conflicts, and preserve intended changes.
- Typical ask: "Merge main and resolve conflicts, keep main where possible."
- Template:
  - Merge/rebase origin/main.
  - Resolve conflicts, explain non-trivial decisions.

## Fourthspace Metta (/Users/relh/Code/fourthspace/metta)

### /review-main
Purpose: review branch changes vs main using merge-base diff and return prioritized findings.
Inputs: base_branch=main (default), focus_paths (optional), output=prioritized_findings.
Template:
- "Review the code changes against the base branch 'main'. Find the merge base, run git diff from that SHA, and list
  prioritized actionable findings."

### /pr-summary
Purpose: generate PR title + description from branch diff vs main (optionally read current PR via gh/gt).
Inputs: base_branch=main (default), include_tools={gh,gt} (optional), format=title+body.
Template:
- "Analyze our branch vs main and write a PR title and description that reflects what changed and why."

### /lint-fix
Purpose: run lint autofix and report the resulting changes.
Inputs: lint_cmd="metta lint --fix", scope=touched_files (optional).
Template:
- "Run metta lint --fix, fix issues, and summarize the changes (focus on files we touched)."

### /test-audit
Purpose: update any broken tests and run targeted pytest.
Inputs: test_cmd="metta pytest --changed" (or explicit path), include_lint (optional).
Template:
- "If this might break tests, update them and run pytest (targeted if possible). Summarize failures and fixes."

### /eval-script
Purpose: run evaluation scripts (evaluate_scripted_agents.py or run_evaluation.py), compare branch vs main, and debug
errors or speed issues.
Inputs: eval_cmd (required), compare_to=origin/main (optional), focus=performance|correctness.
Template:
- "Run the evaluation command, compare results to origin/main, and summarize differences or fixes."

### /run-recipe
Purpose: run tools/run.py recipes for training or evaluation, and summarize outcomes or failures.
Inputs: recipe_cmd (required), timeout (optional), summary=short.
Template:
- "Run ./tools/run.py <recipe> with these args, capture failures, and summarize the outcome."

### /cleanup-refactor
Purpose: remove legacy/backcompat shims and simplify code while keeping behavior stable.
Inputs: target_paths (required), constraints="no legacy shims" (optional).
Template:
- "Refactor for conciseness and remove legacy shims/backcompat. Keep the diff tight and behavior unchanged."

### /address-review
Purpose: apply Graphite/PR review comments or "comment on lines" feedback and verify.
Inputs: review_notes (required), verification=tests_or_lint (optional).
Template:
- "Address these review comments (comment-on-lines) and re-run the relevant checks. Summarize changes."

## Thirdspace Metta (/Users/relh/Code/thirdspace/metta)

These are candidate slash commands derived from Codex session logs where
`cwd=/Users/relh/Code/thirdspace/metta`.

### /pr-review-main
- Intent: Review current branch vs origin/main and list prioritized findings.
- Inputs: optional focus area(s) or paths.
- Actions: `git fetch origin`; `base=$(git merge-base HEAD origin/main)`; review `git diff $base`; scan tests.
- Output: findings ordered by severity + overall correctness verdict.

### /pr-summary-branch
- Intent: Write a clean PR summary for the current branch.
- Inputs: optional audience (tech/non-tech) or focus.
- Actions: `git fetch origin`; `base=$(git merge-base HEAD origin/main)`; summarize `git diff --stat $base` + key file diffs.
- Output: 5-10 bullet summary + tests/run commands.

### /merge-conflicts-main
- Intent: Resolve merge conflicts after merging main (preserve current branch intent).
- Inputs: conflict list from `git status` or specific files to prioritize.
- Actions: inspect conflict files; keep upstream structure while preserving branch behavior; run targeted tests if asked.
- Output: resolved files + short rationale per file.

### /lint-fix-branch
- Intent: Run `metta lint --fix` and limit changes to branch-touched files.
- Inputs: optional path allowlist (e.g. `notebooks/`).
- Actions: list changed files; run `metta lint --fix`; revert unrelated diffs; rerun lint if needed.
- Output: clean working tree + commit-ready change list.

### /test-failure-triage
- Intent: Diagnose pytest/CI failures or stack traces and propose fixes.
- Inputs: failing command output or traceback.
- Actions: identify failing tests, locate source code, explain root cause, suggest minimal fix + rerun command.
- Output: root cause + patch plan + verification command.

### /cogames-variant-debug
- Intent: Debug CoGames mission/variant behavior regressions.
- Inputs: `uv run cogames play` command, expected vs observed behavior.
- Actions: locate variant definitions, reward/assembler logic, and map setup; diff vs main to find regressions.
- Output: cause + patch suggestion + repro/verify command.

### /recipe-curriculum-audit
- Intent: Explain which maps/variants/curriculum a training command uses.
- Inputs: `./tools/run.py` train command or recipe path.
- Actions: inspect recipe config, map lists, curriculum ordering, and cache usage; call out any overrides.
- Output: concise curriculum/map breakdown + relevant file paths.

### /policy-save-load-audit
- Intent: Audit policy save/load and checkpoint handling across metta/cogames.
- Inputs: affected files or error logs (PolicySpec, .mpt, safetensors).
- Actions: trace save/load call graph, verify compatibility points, remove legacy shims when safe.
- Output: compatibility report + recommended cleanup steps.
