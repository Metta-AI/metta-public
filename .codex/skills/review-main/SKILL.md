---
name: review-main
description: "Review current branch changes vs a base branch using merge-base diff and report prioritized findings and risks. Use when asked to review changes against main or origin/main."
---

# Review Main

## Workflow
- Confirm base branch (default origin/main) and any focus paths.
- Fetch origin if needed.
- Compute merge base: `base=$(git merge-base HEAD origin/main)` (or provided base branch).
- Review `git diff $base` (limit to focus paths if provided).
- Report prioritized findings (bugs, risks, regressions, unintended changes) with file/line refs and suggested fixes; note missing tests.
