---
name: run-and-triage
description: "Execute provided command(s), capture failures, and summarize root cause and fixes. Use when asked to run a command and report errors."
---

# Run and Triage

## Workflow
- Run the provided command(s) as-is (add a reasonable timeout if it is a recipe run).
- Capture stdout/stderr and any error output.
- Summarize failures and likely root cause; propose fixes.
- Re-run only if requested.
