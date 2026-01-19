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
