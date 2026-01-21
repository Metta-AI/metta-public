# Run-Scoped Trainer State and Policy Checkpoints

> **Status:** Draft **Author:** Codex **Created:** 2026-01-20

## Summary

Decouple trainer state from policy checkpoints by introducing a run-scoped trainer state namespace and a per-policy
checkpoint namespace. This enables multi-policy training without ambiguity, supports explicit resume inputs, and
standardizes URIs so that policies are always addressed as `<run>/<policy>`.

## Problem

The current checkpointing flow assumes there is exactly one policy and that policy name equals run name. This causes:

- Trainer state to be saved under a policy name or bundled into policy zips inconsistently.
- Resume logic to infer run name from a single policy URI.
- `:latest` semantics and evaluator behavior to become ambiguous under multi-policy runs.
- Policy submission tooling to implicitly assume single-policy runs.

These assumptions break when multiple policies are trained or when the run name is not a policy name.

## Solution

Introduce a strict separation:

- **Run-scoped trainer state** (`trainer_state.pt`) lives at `.../<run>/checkpoints/` and is never policy-namespaced.
- **Policy checkpoints** are always stored under `.../<run>/checkpoints/<policy>/`.
- **Resume inputs** are explicit: a run-state URI plus a mapping of policy names to policy URIs.
- **URI formats** reflect the namespace split; `:latest` is only valid at the policy scope.

## Goals

- [ ] Trainer state is saved and restored only from the run namespace.
- [ ] Policy checkpoints are saved and restored only from the policy namespace.
- [ ] Resume uses explicit run-state URI and per-policy URIs; no implicit "latest policy".
- [ ] `:latest` resolution is only supported for `.../<run>/checkpoints/<policy>:latest`.
- [ ] Cogames submissions are explicit per-policy and do not rely on run-level inference.
- [ ] Failure modes are explicit and fail fast with actionable errors.

## Non-Goals

- Backwards compatibility for legacy single-policy paths or implicit resume hints.
- Automatic migration of old checkpoint layouts.
- Changes to policy spec schema in `proto/`.

## Design

### Terminology

- **Run**: A training job instance with shared trainer state.
- **Policy**: A named policy asset trained or evaluated within a run.
- **Run-scoped state**: Trainer state (optimizer state, epoch, agent_step, curriculum, loss states).
- **Policy-scoped checkpoint**: Policy weights + policy spec bundle.

### On-disk layout (local)

```
<data_dir>/<run>/
  checkpoints/
    trainer_state.pt
    <policy>/
      <run>:v<epoch>/
        policy_spec.json
        weights.safetensors
      <run>:v<epoch>.zip  (optional remote packaging)
```

### On-disk layout (S3)

```
s3://<bucket>/<prefix>/<run>/
  checkpoints/
    trainer_state.pt
    <policy>/
      <run>:v<epoch>.zip
```

### URI formats

**Run state**

- Local: `file://<data_dir>/<run>/checkpoints/trainer_state.pt`
- S3: `s3://<bucket>/<prefix>/<run>/checkpoints/trainer_state.pt`

**Policy checkpoints**

- Local: `file://<data_dir>/<run>/checkpoints/<policy>/<run>:v<epoch>`
- S3: `s3://<bucket>/<prefix>/<run>/checkpoints/<policy>/<run>:v<epoch>.zip`
- Latest: `file://<data_dir>/<run>/checkpoints/<policy>:latest`

`<run>` and `<policy>` are distinct identifiers. No resolver should treat a run name as a policy name.

### CheckpointManager responsibilities

- `CheckpointManager(run_name)` remains run-scoped and owns:
  - `run_dir`
  - `run_checkpoint_dir` (the `.../<run>/checkpoints` path)
  - `save_trainer_state()` / `load_trainer_state()`
- `CheckpointManager.for_policy(policy_name)` returns a policy-scoped view that only supports:
  - `save_policy_checkpoint()`
  - `get_latest_checkpoint()`
- Policy-scoped managers **must not** write trainer state. If called, they raise a clear error.

### Trainer state save/restore

**Save path:**

1. `ContextCheckpointer` writes `trainer_state.pt` to the run checkpoint dir.
2. Policy checkpointing runs independently and never overwrites trainer state.

**Restore order (no implicit fallbacks):**

1. If `run_state_uri` is provided, load from it (remote or local).
2. Else, load from local run checkpoint dir.
3. If neither exists, start from scratch.

If policy URIs are provided but run state is missing, restore still proceeds but logs a warning that optimizer and
curriculum state are fresh.

### Policy checkpointing

- Each policy configured with `checkpoint=true` gets its own `Checkpointer` instance.
- Checkpointers use `CheckpointManager.for_policy(policy_name)` so the checkpoint directory includes the policy name.
- Checkpoint bundles must include only policy spec + weights.
- If we want to attach trainer state to a policy zip for portability, it must be an explicit opt-in and should embed
  the run-state URI (not the raw trainer state file) to avoid ambiguity.

### Resume inputs and config surface

Replace single `initial_policy_uri` behavior with explicit fields:

- `run_state_uri: str | None` (optional)
- `policy_uris: dict[str, str]` (optional)

Rules:

- If any policy is trainable and has no entry in `policy_uris`, fail fast.
- If `policy_uris` is provided without `run_state_uri`, resume policies but skip optimizer/curriculum restore.
- No implicit "latest policy" selection.

### Evaluator behavior

- If a policy name is specified, use its URI from `latest_policy_uris`.
- If multiple policies exist and no policy name is specified, error or skip evaluation.

### Failure modes and mitigations

- **Policy name contains invalid path characters** → reject policy asset config at startup.
- **Missing policy URIs on resume** → fail fast with a list of missing policies.
- **Run state exists but policies not provided** → error; run state without policy weights is not sufficient to resume.
- **Run state URI points to policy checkpoint** → error; validate URI path suffix is `trainer_state.pt`.
- **Attempt to write trainer state from policy manager** → raise immediately.

### Cogames submission guidance

Policy submissions must specify a **single policy checkpoint URI**. Runs can include multiple policies, but only one
policy can be uploaded to cogames at a time. Example:

```
s3://<prefix>/<run>/checkpoints/<policy>/<run>:v<epoch>.zip
```

This should be reflected in `recipes/experiment/cogs_v_clips.py` as a comment near the `cogames submit` example.

### Instrumentation

- Log the resolved `run_state_uri` and per-policy checkpoint URIs at startup.
- Log a warning when resuming without run state.

### Testing

- Unit: `CheckpointManager.for_policy()` rejects trainer state APIs.
- Unit: `ContextCheckpointer` reads/writes only run-scoped trainer state.
- Integration: multi-policy resume with explicit URIs restores policies and trainer state.
- Integration: `:latest` resolution only works under policy subdirs.

## Open Questions

1. Should we support a `metta://run/<run>/policy/<policy>` scheme for local convenience?
2. Do we want a small sidecar file in each policy checkpoint referencing the run-state URI?
