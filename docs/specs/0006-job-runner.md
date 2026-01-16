# Job Runner

> **Status:** Draft **Author:** Rhys, Nishad **Created:** 2026-01-15 **Updated:** 2026-01-16

## Summary

Define the job runner architecture for executing evaluation jobs with untrusted user-submitted policy code.

## Problem

### Current status

Recently, we moved to a Job running system like so:

- Client submits job request to Observatory Backend
  - Postgres. See current (job params, status, timestamps, results)
  - EKS Cluster → k8s job. Not fargate yet so that it's easier to test locally
- Job runs
  - single_episode_runner is the entrypoint; it fetches job spec from observatory via provided id, spawns the "pure" (no
    side effect) runner
  - "Pure" runner first (impurely) loads policies from s3, then with network disabled (python sockets disabled), runs
    the episode as described in the on-fs spec handed to it from single_episode_runner
  - single_episode_runner observes results and uploads them to Observatory via API
- Watch process, subscribing to K8s job events, updates status of postgres row as job progresses (via observatory API)
- Client queries observatory backend about job status

### Issues with this

This works ok! But among other things, the jobs (and thus user-submitted code) are being executed in the same k8s
cluster and AWS account as everything else we have.

The job runner also has access to a long-lived observatory token.

The python socket disabling is only to catch accidental regressions; sidestepping it is possible.

## Goals

- Run evaluation jobs in a dedicated AWS account separate from primary infrastructure
- Jobs don't submit their own results or pull inputs from Observatory
- Hot pool of pre-warmed nodes with per-job pod teardown (~5-10s startup target, one node per pod)

## Non-goals

- Airtight policy isolation (policies may tamper with games, each other, or cluster)
- Attribution of which policies cause OOMs or crashes
- Complete network isolation (policies may still reach the internet)
- Running policies as distinct docker images
- Performance targets (dollars or time per episode)

## Solution

### Architecture Overview

```
Primary Account                                    Eval Account
┌────────────────────────────────────────────┐    ┌──────────────────────────┐
│                                            │    │                          │
│  Observatory ──creates job──► Dispatcher ───────► EKS Cluster              │
│       │                           │        │    │    │                     │
│       │                           │        │    │    ▼                     │
│       │                     writes spec    │    │  Job Pod                 │
│       │                           │        │    │    │ reads spec (S3)     │
│       │                           ▼        │    │    │ runs episode        │
│       │                    ┌──────────┐    │    │    │ writes results (S3) │
│       │                    │ S3       │    │    │    ▼                     │
│       │                    │ policies/│◄───────────(presigned GET)         │
│       │                    └──────────┘    │    │                          │
│       │                                    │    │  ┌──────────┐            │
│       │                                    │    │  │ S3       │            │
│       │                                    │    │  │ results/ │            │
│       │                                    │    │  └────┬─────┘            │
│       │                                    │    │       │                  │
│       │         watches pods               │    │       │                  │
│       │    ┌────────────────────────────────────────────┘                  │
│       │    │                               │    │                          │
│       ▼    ▼                               │    └──────────────────────────┘
│  Watcher (reads results, updates Observatory)
│                                            │
└────────────────────────────────────────────┘
```

### Component Responsibilities

**Dispatcher** (primary account, part of Observatory)

- Creates k8s jobs in eval cluster via cross-account kubeconfig
- Generates presigned S3 URIs for job spec, results, replay, and policy files
- Writes job spec to S3
- No longer passes `MACHINE_TOKEN` to jobs

**single_episode_runner** (eval account, in job pod)

- Reads job spec from presigned S3 URL (env var `JOB_SPEC_URI`)
- Downloads policies from presigned S3 URLs (in primary account bucket)
- Runs pure episode runner
- Writes results/replay to presigned S3 URLs (eval account bucket)
- No Observatory access, no AWS credentials, no network to primary account

**Watcher** (primary account)

- Watches k8s pod events in eval cluster via cross-account kubeconfig
- On job completion: reads results from S3 (eval account), updates Observatory
- On job failure: records error reason (OOMKilled, etc.), updates Observatory
- Deletes completed k8s jobs

### Cross-Account Access

**K8s API access** (Dispatcher and Watcher → Eval EKS):

- Kubeconfig with exec credential plugin (`aws eks get-token` with cross-account role assumption)
- Same pattern works locally and in prod

**S3 access**:

- Policies: presigned GET URLs pointing to primary account bucket (no copying)
- Results/replay: presigned PUT URLs pointing to eval account bucket
- Dispatcher assumes eval-account IAM role to generate presigned URLs for eval bucket

**Container images**:

- CI pushes episode-runner image to both primary and eval ECR
- Eval cluster pulls from eval ECR (no cross-account pull)

### Job Lifecycle

1. **Job Creation** (primary account)
   - Observatory creates job row in Postgres (status=pending)
   - Dispatcher generates presigned S3 URIs
   - Dispatcher writes job spec to eval S3 bucket
   - Dispatcher creates k8s job in eval cluster with env vars: `JOB_SPEC_URI`, `RESULTS_URI`, `REPLAY_URI`
   - Job status → dispatched

2. **Job Execution** (eval account)
   - Pod starts, reads spec from `JOB_SPEC_URI`
   - Downloads policies from presigned URIs
   - Runs episode (network-isolated from Observatory)
   - Writes results to `RESULTS_URI`, replay to `REPLAY_URI`
   - Exits

3. **Event Handling** (primary account)
   - Watcher sees pod phase change
   - On completion: fetches results from S3, writes to Observatory, marks job completed
   - On failure: records error from k8s event, marks job failed
   - Deletes k8s job

### Code Changes Required

| File                                 | Change                                                                                                                             |
| ------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------- |
| `app_backend/.../dispatcher.py`      | Add cross-account kubeconfig loading, generate presigned URIs, write spec to S3, pass URIs as env vars instead of `MACHINE_TOKEN` |
| `metta/sim/single_episode_runner.py` | Remove `StatsClient`, read spec from presigned URL, write results to presigned URL                                                 |
| `app_backend/.../watcher.py`         | Add cross-account kubeconfig loading, read results from S3 on completion, handle result upload to Observatory                      |
| CI pipeline                          | Push episode-runner image to both primary and eval ECR                                                                             |

### v1 Simplifications

- Watcher handles both event watching and result processing (no SQS queue)
- Single eval cluster

### Future Enhancements

- Split Watcher → Watcher + SQS + Processor (for multi-cluster, decoupled scaling)
- Multi-cluster support (all clusters push to same SQS, single processor)
- Kata containers for process isolation (game runner + policy server split)
- Fargate instead of warm EC2 pool (if job runtime decreases enough)
- Batch stepping across games for GPU utilization (post-launch)

## Open Questions

1. Hot pool sizing strategy?
2. Memory limits for models (100m params × 8 agents)?
3. Terraform multi-account management patterns?
