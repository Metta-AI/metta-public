# Devcontainer Development

After any rebase or conflict resolution involving devcontainer files:
1. Run `pnpm exec prettier --write .devcontainer/` to fix formatting
2. Verify no trailing commas in JSON files (invalid JSON syntax)

## Testing Changes

Rebuild the devcontainer to test changes:
```bash
devcontainer up --workspace-folder . --remove-existing-container --build-no-cache
```

## initializeCommand

The `initializeCommand` runs on the host before the container starts. It must be a single string command (not an array of separate commands) because the devcontainer CLI treats array elements as arguments to the first element, not as separate commands.
