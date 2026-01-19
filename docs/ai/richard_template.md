# Richard Higgins - Template Command Candidates

This file collects candidate Codex slash commands (skills) derived from local session logs. Append new sections per
workspace to keep contributions merge-friendly.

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
