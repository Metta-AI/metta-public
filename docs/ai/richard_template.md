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
