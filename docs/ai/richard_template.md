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
