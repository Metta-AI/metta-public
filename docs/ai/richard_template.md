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
