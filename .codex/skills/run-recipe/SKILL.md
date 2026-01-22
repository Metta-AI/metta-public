---
name: run-recipe
description: "Run `./tools/run.py` recipes (train/play/evaluate) with a reasonable timeout and summarize outcomes or failures. Use when asked to run a recipe command."
---

# Run Recipe

## Workflow
- Build the command `uv run ./tools/run.py <recipe>.<mode> <args...>` (or use the provided command).
- Add a reasonable timeout for long-running runs.
- Execute the command and capture output.
- Summarize results; if failures occur, point to file/line and propose next steps.
