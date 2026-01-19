# Richard Higgins - Template command candidates (dummyspace/metta)

Source notes:
- Logs scanned: ~/.codex/sessions/2025 and ~/.codex/sessions/2026
- Workspace filter: /Users/relh/Code/dummyspace/metta
- Prompts observed: 1452 across 199 session files (user prompts only)

## Candidate skills / slash commands

1) /review-main
- Intent: Review branch changes against main with a merge-base diff and return prioritized findings.
- Typical ask: "Review the code changes against the base branch 'main'... Run git diff <merge-base> and provide prioritized, actionable findings."
- Template:
  - Compute merge base when not provided: `git merge-base HEAD "$(git rev-parse --abbrev-ref "main@{u}")"`
  - Run: `git diff <merge-base>`
  - Output: prioritized findings, risks, and suggested fixes.

2) /pr-summary
- Intent: Audit branch vs main and write a short PR summary (what changed, why, tests, risks).
- Typical ask: "Can you audit our branch vs main and write a PR summary for us?"
- Template:
  - Summarize scope, key files, and behavior changes.
  - Note tests run or recommend targeted tests.

3) /merge-conflicts
- Intent: Resolve merge conflicts (often after main updates), preserve main where required, explain key resolutions.
- Typical ask: "Can you resolve the merge conflicts... and explain what the diff is about?"
- Template:
  - Resolve conflicts, highlight any non-trivial decisions.
  - Provide a short explanation of the final shape.

4) /lint-fix
- Intent: Run lint auto-fix and address remaining issues.
- Typical ask: "Can you run metta lint --fix and address the issues?"
- Template:
  - Run: `metta lint --fix`
  - Fix any remaining lint errors and summarize changes.

5) /run-and-triage
- Intent: Run one or more commands and report errors/root cause (often training or eval).
- Typical ask: "Run ./devops/run.sh train ... and tell me what errors you see."
- Template:
  - Execute the provided command(s).
  - Summarize failures, point to offending files, propose fixes.

6) /checkpoint-find
- Intent: Locate a checkpoint for a run id and provide the next command to use it.
- Typical ask: "Investigate this run and find a checkpoint for it; I think they save every N."
- Template:
  - Find latest checkpoint for a run id.
  - Return a follow-up command (often `cogames play ...` or eval).

7) /policy-play
- Intent: Produce a working `cogames play` command for a given policy or run.
- Typical ask: "Give me a play command for this policy."
- Template:
  - Use provided policy/run id, mission, cogs, and variant to build `cogames play`.

8) /sync-nim-python
- Intent: Compare Nim vs Python scripted agent implementations and port missing behavior.
- Typical ask: "Compare the python version with our nim version and port over any missing/different functionality."
- Template:
  - Enumerate functional differences.
  - Port or align behavior and update tests/docs as needed.

---

## Metta workspace: /Users/relh/Code/metta

### /review-main

Purpose: review the merge diff vs `main` and return prioritized, actionable findings.

Template prompt:

```
Review the code changes against the base branch 'main'. Start by finding the merge diff between the current branch and main's upstream e.g. (`git merge-base HEAD "$(git rev-parse --abbrev-ref "main@{upstream}")"`), then run `git diff` against that SHA to see what changes we would merge into the main branch. Provide prioritized, actionable findings.
```

### /branch-hygiene

Purpose: audit the branch for unintended changes vs `main`, list files touched, and call out cleanup or missing tests.

Template prompt:

```
Audit this branch against origin/main. Show the merge-base SHA, list the files changed, and call out anything that looks unintended or risky. Keep the diff surface minimal and suggest cleanups if needed.
```

### /debug-command

Purpose: run a command (often `metta`, `uv run`, or `cogames`) and debug until it succeeds; summarize root cause and fix.

Template prompt:

```
Run this command and keep debugging until it works. If it fails, identify the root cause, fix it minimally, and re-run:

<COMMAND>
```

### /fix-traceback

Purpose: analyze a traceback or error log and patch the minimal fix with a short root-cause summary.

Template prompt:

```
Here is the traceback/error output. Identify the root cause and implement the smallest sensible fix. Summarize why it broke and why the fix works:

<TRACEBACK_OR_LOG>
```

### /simplify-diff

Purpose: make a change more concise or reduce diff size while preserving behavior.

Template prompt:

```
Make this change more concise while preserving behavior. Prefer inlining or removing redundant code/comments and keep the diff minimal:

<FILE_OR_SNIPPET>
```

### /cogames-command

Purpose: craft or adjust `cogames`/`uv run` commands for missions, variants, and policies.

Template prompt:

```
I want to run or modify this cogames command. Please adjust it to fit the goal and explain the final command:

<COMMAND_AND_GOAL>
```

### /lint-fix

Purpose: run `metta lint --fix`, address remaining issues, and summarize changes.

Template prompt:

```
Run `metta lint --fix`, fix any remaining lint failures, and summarize what changed.
```

### /review-comments

Purpose: address code review comments or change requests and respond to each one.

Template prompt:

```
Here are review comments. Please address each comment in code and respond to each one with what you changed:

<COMMENTS>
```

---

## Candidate skills / slash commands (workspace/metta)

Notes:
- These were observed in `/Users/relh/Code/workspace/metta`.
- Overlaps with the dummyspace list above are omitted here to reduce duplication.

1) /audit-origin-main
- Intent: Audit branch vs origin/main for unnecessary changes and suggest cleanups.
- Typical ask: "Audit our branch compared to origin/main to make sure we dont have unnecessary additions."
- Template:
  - Run `git diff origin/main` (or merge-base as needed).
  - Call out extraneous files/changes and propose reductions.

2) /graphite-stack
- Intent: Split the branch into a Graphite stack and draft titles/descriptions.
- Typical ask: "Split our branch into a few separate stacked PR's a la Graphite."
- Template:
  - Propose stack boundaries.
  - Create/update PR titles and descriptions.

3) /check-ci
- Intent: Use gh/gt to check CI status and summarize failures (optionally fix).
- Typical ask: "Check CI with gh/gt and fix whatever issues you find."
- Template:
  - Fetch CI results for the current PR/branch.
  - Summarize failing jobs and propose fixes.

4) /pytest-debug
- Intent: Run targeted pytest, debug failures, and fix.
- Typical ask: "Run pytest and investigate why we aren't passing tests."
- Template:
  - Run `metta pytest --changed` or the requested test target.
  - Investigate failures and summarize root cause + fix.

5) /cogames-train
- Intent: Run a quick `cogames train` for a specified mission/variants.
- Typical ask: "Give me a full cogames train command with more missions."
- Template:
  - Run `uv run cogames train --mission <mission> --variant <v1> ...`.
  - Report key metrics and issues.

6) /cogames-play
- Intent: Run a `cogames play` command for a specified mission/policy.
- Typical ask: "Give me a cogames play command to run this policy."
- Template:
  - Run `uv run cogames play --mission <mission> --cogs <n> -p <policy>`.
  - Summarize observed behavior/issues.

7) /cogames-eval
- Intent: Run evaluation script and summarize results.
- Typical ask: "Run run_evaluation.py for agent X and summarize the outcome."
- Template:
  - Run `uv run packages/cogames/scripts/run_evaluation.py --agent <agent> --cogs <n> --repeats <n>`.
  - Summarize results/regressions.

8) /run-recipe
- Intent: Run a recipe via `./tools/run.py` (train/play/evaluate) and summarize outcome.
- Typical ask: "Run ./tools/run.py <recipe>.<mode> and summarize the outcome."
- Template:
  - Run `uv run ./tools/run.py <recipe>.<mode> <args...>` with a reasonable timeout.
  - Summarize outcome and errors.

9) /resolve-merge-main
- Intent: Merge/rebase origin/main, resolve conflicts, and preserve intended changes.
- Typical ask: "Merge main and resolve conflicts, keep main where possible."
- Template:
  - Merge/rebase origin/main.
  - Resolve conflicts, explain non-trivial decisions.

---

# Richard Higgins - template slash commands (thirdspace/metta)

These are candidate slash commands derived from Codex session logs where
`cwd=/Users/relh/Code/thirdspace/metta`.

## Command candidates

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

---

# Richard Higgins - template slash commands (fourthspace/metta)

These are candidate slash commands derived from Codex session logs where
`cwd=/Users/relh/Code/fourthspace/metta`.

Notes:
- Logs scanned: ~/.codex/sessions/2025 and ~/.codex/sessions/2026
- Workspace filter: /Users/relh/Code/fourthspace/metta
- Prompts observed: 1024 across 174 session files (user prompts only)

## Command candidates

### /review-main
- Intent: Review current branch vs origin/main and list prioritized findings.
- Actions: `git fetch origin`; `base=$(git merge-base HEAD origin/main)`; review `git diff $base`.
- Output: findings ordered by severity + overall correctness verdict.

### /branch-audit-simplify
- Intent: Audit branch changes and call out simplification opportunities.
- Actions: scan diff for redundancy/defensive code; propose minimal cleanups.
- Output: list of simplifications + suggested edits.

### /lint-test-audit
- Intent: Run lint and tests, fix issues, and summarize changes.
- Actions: `metta lint --fix`; run requested tests; resolve failures.
- Output: fix summary + remaining risks.

### /eval-script-speedup
- Intent: Run evaluation scripts and propose speedups/parallelization.
- Inputs: command for `packages/cogames/scripts/evaluate_scripted_agents.py`.
- Actions: execute command; profile hotspots; propose safe parallelism or caching.
- Output: speedup plan + verification steps.

### /review-comments
- Intent: Address PR review comments and respond to each.
- Inputs: comment list or pasted review thread.
- Actions: apply requested fixes; reply to each comment with resolution.
- Output: per-comment responses + code change summary.

### /aggressive-cleanup
- Intent: Strip defensive/legacy shims and keep only essential code paths.
- Actions: remove unused shims, simplify control flow, keep behavior intact.
- Output: concise diff + rationale.
