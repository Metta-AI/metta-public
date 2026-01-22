---
name: branch-hygiene
description: "Audit the branch vs origin/main for unintended changes, redundant code, and missing tests. Use when asked to clean up or validate a branch before review."
---

# Branch Hygiene

## Workflow
- Fetch origin if needed.
- Compute merge base: `base=$(git merge-base HEAD origin/main)`.
- Review `git diff $base` for unintended changes, overly defensive code, or stray files.
- Call out cleanup recommendations and risky deltas; keep the diff minimal.
- Suggest missing or targeted tests.
