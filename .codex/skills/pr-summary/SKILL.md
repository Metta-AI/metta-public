---
name: pr-summary
description: "Generate a PR title and description from the branch diff vs main, including key changes, why they matter, and tests run or recommended. Use when asked for a PR summary."
---

# PR Summary

## Workflow
- Fetch origin if needed.
- Compute merge base: `base=$(git merge-base HEAD origin/main)`.
- Review `git diff --stat $base` and key file diffs.
- Write a PR title and short body that covers what changed and why.
- Include tests run or targeted test recommendations and any risks.
