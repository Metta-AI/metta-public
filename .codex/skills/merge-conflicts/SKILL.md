---
name: merge-conflicts
description: "Resolve merge conflicts after syncing with main while preserving branch intent and upstream structure. Use when conflicts appear after merge or rebase."
---

# Merge Conflicts

## Workflow
- Inspect conflicts from `git status` and open the conflicted files.
- Resolve conflict markers, preserving upstream structure and intended behavior.
- Summarize any non-trivial decisions and list resolved files.
- Run targeted tests only if requested.
