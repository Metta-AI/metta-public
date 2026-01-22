---
name: test-triage
description: "Diagnose pytest or CI failures, identify root cause, and implement the minimal fix. Use when tests fail or CI reports errors."
---

# Test Triage

## Workflow
- Parse the failure output and identify the failing tests or first actionable frame.
- Inspect the relevant code paths and determine root cause.
- Implement the smallest sensible fix; avoid unrelated refactors.
- Re-run targeted tests if requested and report results.
