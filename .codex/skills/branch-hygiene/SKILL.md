---
name: branch-hygiene
description: "Audit the branch vs origin/main for unintended changes, redundant code, and missing tests. Use when asked to clean up or validate a branch before review."
---

# Branch Hygiene

## Workflow
- Fetch origin if needed and compute merge base: `base=$(git merge-base HEAD origin/main)`.
- List changed files and review `git diff $base` for unintended or overly defensive changes.
- Call out cleanup opportunities and risky deltas; keep the diff minimal.
- Suggest missing or targeted tests.
