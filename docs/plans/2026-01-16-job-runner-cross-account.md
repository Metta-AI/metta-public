# Job Runner Cross-Account Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Run evaluation jobs in a dedicated AWS account with no Observatory access, using presigned S3 URLs for all I/O.

**Architecture:** Dispatcher generates presigned S3 URLs and creates k8s jobs in eval cluster. Jobs read spec and write results via presigned URLs only. Watcher observes eval cluster, reads results from S3, and updates Observatory.

**Tech Stack:** Python, boto3, kubernetes client, presigned S3 URLs, EKS cross-account IAM

**Spec:** See `docs/specs/0006-job-runner.md`

---

## Phase 1: S3 Presigned URL Utilities

Build the foundation for presigned URL generation and usage.

### Task 1.1: Add S3 presigned URL utilities

**Files:**
- Create: `common/src/metta/common/s3/presigned.py`
- Create: `common/tests/s3/test_presigned.py`

**Step 1: Write failing test for presigned PUT URL generation**

```python
# common/tests/s3/test_presigned.py
import pytest
from metta.common.s3.presigned import generate_presigned_put_url, generate_presigned_get_url


def test_generate_presigned_put_url():
    url = generate_presigned_put_url(
        bucket="test-bucket",
        key="jobs/123/results.json",
        expiration_seconds=3600,
    )
    assert "test-bucket" in url
    assert "jobs/123/results.json" in url
    assert "X-Amz-Signature" in url


def test_generate_presigned_get_url():
    url = generate_presigned_get_url(
        bucket="test-bucket",
        key="policies/v1.pt",
        expiration_seconds=3600,
    )
    assert "test-bucket" in url
    assert "policies/v1.pt" in url
    assert "X-Amz-Signature" in url
```

**Step 2: Run test to verify it fails**

Run: `metta pytest common/tests/s3/test_presigned.py -v`
Expected: FAIL with import error

**Step 3: Write minimal implementation**

```python
# common/src/metta/common/s3/presigned.py
import boto3


def generate_presigned_put_url(
    bucket: str,
    key: str,
    expiration_seconds: int = 3600,
    content_type: str | None = None,
) -> str:
    s3_client = boto3.client("s3")
    params = {"Bucket": bucket, "Key": key}
    if content_type:
        params["ContentType"] = content_type
    return s3_client.generate_presigned_url(
        "put_object",
        Params=params,
        ExpiresIn=expiration_seconds,
    )


def generate_presigned_get_url(
    bucket: str,
    key: str,
    expiration_seconds: int = 3600,
) -> str:
    s3_client = boto3.client("s3")
    return s3_client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expiration_seconds,
    )
```

**Step 4: Create empty `__init__.py`**

```python
# common/src/metta/common/s3/__init__.py
```

**Step 5: Run test to verify it passes**

Run: `metta pytest common/tests/s3/test_presigned.py -v`
Expected: PASS

**Step 6: Commit**

```bash
git add common/src/metta/common/s3/ common/tests/s3/
git commit -m "Add S3 presigned URL utilities"
```

---

## Phase 2: Refactor single_episode_runner for Presigned URLs

Make the job runner work with presigned S3 URLs instead of Observatory API.

### Task 2.1: Add presigned URL support to single_episode_runner

**Files:**
- Modify: `metta/sim/single_episode_runner.py`
- Create: `metta/sim/tests/test_single_episode_runner.py`

**Step 1: Write failing test for spec loading from presigned URL**

```python
# metta/sim/tests/test_single_episode_runner.py
import json
import pytest
from unittest.mock import patch, MagicMock
from metta.sim.single_episode_runner import load_job_spec_from_url


def test_load_job_spec_from_url():
    mock_spec = {"policy_uris": ["s3://bucket/policy.pt"], "env": {}}

    with patch("requests.get") as mock_get:
        mock_get.return_value = MagicMock(
            status_code=200,
            json=lambda: mock_spec,
            raise_for_status=lambda: None,
        )
        result = load_job_spec_from_url("https://s3.amazonaws.com/bucket/spec.json?signature=xxx")

    assert result == mock_spec
    mock_get.assert_called_once()
```

**Step 2: Run test to verify it fails**

Run: `metta pytest metta/sim/tests/test_single_episode_runner.py::test_load_job_spec_from_url -v`
Expected: FAIL with import error

**Step 3: Add load_job_spec_from_url function**

Add to `metta/sim/single_episode_runner.py`:

```python
import requests

def load_job_spec_from_url(url: str) -> dict:
    response = requests.get(url)
    response.raise_for_status()
    return response.json()
```

**Step 4: Run test to verify it passes**

Run: `metta pytest metta/sim/tests/test_single_episode_runner.py::test_load_job_spec_from_url -v`
Expected: PASS

**Step 5: Commit**

```bash
git add metta/sim/single_episode_runner.py metta/sim/tests/
git commit -m "Add presigned URL spec loading to single_episode_runner"
```

### Task 2.2: Add presigned URL result upload

**Files:**
- Modify: `metta/sim/single_episode_runner.py`
- Modify: `metta/sim/tests/test_single_episode_runner.py`

**Step 1: Write failing test for result upload**

```python
# Add to metta/sim/tests/test_single_episode_runner.py
def test_upload_results_to_url():
    results = {"scores": [100, 200]}

    with patch("requests.put") as mock_put:
        mock_put.return_value = MagicMock(status_code=200, raise_for_status=lambda: None)
        upload_results_to_url("https://s3.amazonaws.com/bucket/results.json?signature=xxx", results)

    mock_put.assert_called_once()
    call_args = mock_put.call_args
    assert "results.json" in call_args[0][0]
```

**Step 2: Run test to verify it fails**

Run: `metta pytest metta/sim/tests/test_single_episode_runner.py::test_upload_results_to_url -v`
Expected: FAIL with import error

**Step 3: Add upload_results_to_url function**

Add to `metta/sim/single_episode_runner.py`:

```python
def upload_results_to_url(url: str, results: dict) -> None:
    response = requests.put(
        url,
        data=json.dumps(results),
        headers={"Content-Type": "application/json"},
    )
    response.raise_for_status()
```

**Step 4: Run test to verify it passes**

Run: `metta pytest metta/sim/tests/test_single_episode_runner.py::test_upload_results_to_url -v`
Expected: PASS

**Step 5: Commit**

```bash
git add metta/sim/single_episode_runner.py metta/sim/tests/
git commit -m "Add presigned URL result upload to single_episode_runner"
```

### Task 2.3: Add presigned URL mode to main()

**Files:**
- Modify: `metta/sim/single_episode_runner.py`

**Step 1: Update main() to support both modes**

Modify `main()` in `metta/sim/single_episode_runner.py`:

```python
def main():
    job_spec_uri = os.environ.get("JOB_SPEC_URI")
    results_uri = os.environ.get("RESULTS_URI")
    replay_uri = os.environ.get("REPLAY_URI")

    # New presigned URL mode
    if job_spec_uri:
        run_with_presigned_urls(job_spec_uri, results_uri, replay_uri)
        return

    # Legacy mode: job_id from args, Observatory API
    if len(sys.argv) < 2:
        print("Usage: python -m metta.sim.single_episode_runner <job_id>")
        print("Or set JOB_SPEC_URI, RESULTS_URI, REPLAY_URI env vars")
        sys.exit(1)

    job_id = UUID(sys.argv[1])
    run_with_observatory(job_id)


def run_with_presigned_urls(job_spec_uri: str, results_uri: str | None, replay_uri: str | None):
    logger.info(f"Running with presigned URLs: spec={job_spec_uri[:50]}...")

    job_data = load_job_spec_from_url(job_spec_uri)
    job = SingleEpisodeJob.model_validate(job_data)

    local_results_uri = "file://results.json"
    local_replay_uri = "file://replay.json.z" if replay_uri else None

    # Run the pure episode runner (same as legacy)
    with tempfile.NamedTemporaryFile(delete=True) as temp_file:
        pure_job_spec = {
            "job": PureSingleEpisodeJob(
                policy_uris=job.policy_uris,
                assignments=job.assignments,
                env=job.env,
                results_uri=local_results_uri,
                replay_uri=local_replay_uri,
                seed=job.seed,
                max_action_time_ms=job.max_action_time_ms,
            ).model_dump(),
            "device": "cpu",
            "allow_network": True,
        }
        temp_file.write(json.dumps(pure_job_spec).encode("utf-8"))
        temp_file.flush()
        result = subprocess.run(
            [sys.executable, "-m", "metta.sim.pure_single_episode_runner", temp_file.name],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            if result.returncode < 0:
                signal_num = -result.returncode
                raise RuntimeError(f"Killed by signal {signal_num}")
            error_output = result.stderr or result.stdout or "No output"
            if len(error_output) > 200000:
                error_output = error_output[:200000] + "\n... (truncated)"
            raise RuntimeError(f"pure_single_episode_runner failed (exit {result.returncode}):\n{error_output}")

    # Upload results to presigned URLs
    results = PureSingleEpisodeResult.model_validate_json(read(local_results_uri))

    if results_uri:
        upload_results_to_url(results_uri, results.model_dump())
        logger.info(f"Uploaded results to presigned URL")

    if replay_uri and local_replay_uri:
        with open("replay.json.z", "rb") as f:
            replay_data = f.read()
        response = requests.put(
            replay_uri,
            data=replay_data,
            headers={"Content-Type": "application/x-compress"},
        )
        response.raise_for_status()
        logger.info(f"Uploaded replay to presigned URL")

    logger.info("Job completed successfully")


def run_with_observatory(job_id: UUID):
    # Move existing main() logic here
    observatory_auth_config.save_token(os.environ["MACHINE_TOKEN"], os.environ["STATS_SERVER_URI"])
    stats_client = StatsClient.create(os.environ["STATS_SERVER_URI"])
    # ... rest of existing logic
```

**Step 2: Verify existing tests still pass**

Run: `metta pytest metta/sim/tests/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add metta/sim/single_episode_runner.py
git commit -m "Add presigned URL mode to single_episode_runner"
```

---

## Phase 3: Update Dispatcher for Presigned URLs

### Task 3.1: Add config for eval account S3

**Files:**
- Modify: `app_backend/src/metta/app_backend/job_runner/config.py`

**Step 1: Add new config fields**

```python
class JobDispatchConfig(BaseSettings):
    # ... existing fields ...

    # Eval account S3 bucket for job specs and results
    EVAL_S3_BUCKET: str = ""
    # IAM role ARN to assume for eval account access (optional, for cross-account)
    EVAL_ROLE_ARN: str = ""
    # Primary account S3 bucket where policies are stored
    POLICY_S3_BUCKET: str = ""
    # Presigned URL expiration in seconds
    PRESIGNED_URL_EXPIRATION: int = 7200  # 2 hours
```

**Step 2: Commit**

```bash
git add app_backend/src/metta/app_backend/job_runner/config.py
git commit -m "Add eval account S3 config to dispatcher"
```

### Task 3.2: Generate presigned URLs in dispatcher

**Files:**
- Modify: `app_backend/src/metta/app_backend/job_runner/dispatcher.py`
- Create: `app_backend/tests/job_runner/test_dispatcher.py`

**Step 1: Write failing test for presigned URL generation**

```python
# app_backend/tests/job_runner/test_dispatcher.py
import pytest
from unittest.mock import patch, MagicMock
from uuid import uuid4
from metta.app_backend.job_runner.dispatcher import generate_job_presigned_urls


def test_generate_job_presigned_urls():
    job_id = uuid4()
    policy_s3_paths = ["policies/v1.pt", "policies/v2.pt"]

    with patch("boto3.client") as mock_boto:
        mock_s3 = MagicMock()
        mock_s3.generate_presigned_url.return_value = "https://signed-url"
        mock_boto.return_value = mock_s3

        urls = generate_job_presigned_urls(
            job_id=job_id,
            policy_s3_paths=policy_s3_paths,
            eval_bucket="eval-bucket",
            policy_bucket="policy-bucket",
            expiration=3600,
        )

    assert "spec_uri" in urls
    assert "results_uri" in urls
    assert "replay_uri" in urls
    assert len(urls["policy_uris"]) == 2
```

**Step 2: Run test to verify it fails**

Run: `metta pytest app_backend/tests/job_runner/test_dispatcher.py -v`
Expected: FAIL with import error

**Step 3: Add generate_job_presigned_urls function**

Add to `app_backend/src/metta/app_backend/job_runner/dispatcher.py`:

```python
import boto3
from uuid import UUID


def generate_job_presigned_urls(
    job_id: UUID,
    policy_s3_paths: list[str],
    eval_bucket: str,
    policy_bucket: str,
    expiration: int = 3600,
) -> dict[str, str | list[str]]:
    s3_client = boto3.client("s3")
    job_prefix = f"jobs/{job_id}"

    # Spec: dispatcher writes, job reads (GET)
    spec_uri = s3_client.generate_presigned_url(
        "put_object",
        Params={"Bucket": eval_bucket, "Key": f"{job_prefix}/spec.json", "ContentType": "application/json"},
        ExpiresIn=expiration,
    )
    spec_get_uri = s3_client.generate_presigned_url(
        "get_object",
        Params={"Bucket": eval_bucket, "Key": f"{job_prefix}/spec.json"},
        ExpiresIn=expiration,
    )

    # Results: job writes (PUT)
    results_uri = s3_client.generate_presigned_url(
        "put_object",
        Params={"Bucket": eval_bucket, "Key": f"{job_prefix}/results.json", "ContentType": "application/json"},
        ExpiresIn=expiration,
    )

    # Replay: job writes (PUT)
    replay_uri = s3_client.generate_presigned_url(
        "put_object",
        Params={"Bucket": eval_bucket, "Key": f"{job_prefix}/replay.json.z", "ContentType": "application/x-compress"},
        ExpiresIn=expiration,
    )

    # Policies: job reads (GET) from primary account
    policy_uris = [
        s3_client.generate_presigned_url(
            "get_object",
            Params={"Bucket": policy_bucket, "Key": path},
            ExpiresIn=expiration,
        )
        for path in policy_s3_paths
    ]

    return {
        "spec_put_uri": spec_uri,
        "spec_get_uri": spec_get_uri,
        "results_uri": results_uri,
        "replay_uri": replay_uri,
        "policy_uris": policy_uris,
    }
```

**Step 4: Run test to verify it passes**

Run: `metta pytest app_backend/tests/job_runner/test_dispatcher.py -v`
Expected: PASS

**Step 5: Commit**

```bash
git add app_backend/src/metta/app_backend/job_runner/dispatcher.py app_backend/tests/job_runner/
git commit -m "Add presigned URL generation to dispatcher"
```

### Task 3.3: Update create_episode_job to use presigned URLs

**Files:**
- Modify: `app_backend/src/metta/app_backend/job_runner/dispatcher.py`

**Step 1: Update create_episode_job**

Modify `create_episode_job()` to:
1. Generate presigned URLs
2. Write spec to S3
3. Pass URLs as env vars instead of MACHINE_TOKEN

```python
def create_episode_job(job: JobRequest) -> str:
    cfg = get_dispatch_config()
    batch_v1 = get_k8s_client()
    job_name = f"job-{job.id.hex[:8]}"

    # Generate presigned URLs if eval bucket is configured
    env_vars: list[client.V1EnvVar] = []

    if cfg.EVAL_S3_BUCKET:
        # Get policy S3 paths from job spec
        job_spec = job.job
        policy_s3_paths = []  # TODO: resolve from job_spec["policy_uris"]

        urls = generate_job_presigned_urls(
            job_id=job.id,
            policy_s3_paths=policy_s3_paths,
            eval_bucket=cfg.EVAL_S3_BUCKET,
            policy_bucket=cfg.POLICY_S3_BUCKET,
            expiration=cfg.PRESIGNED_URL_EXPIRATION,
        )

        # Write spec to S3
        import requests
        spec_to_write = {**job_spec, "policy_uris": urls["policy_uris"]}
        response = requests.put(
            urls["spec_put_uri"],
            json=spec_to_write,
            headers={"Content-Type": "application/json"},
        )
        response.raise_for_status()

        env_vars = [
            client.V1EnvVar(name="JOB_SPEC_URI", value=urls["spec_get_uri"]),
            client.V1EnvVar(name="RESULTS_URI", value=urls["results_uri"]),
            client.V1EnvVar(name="REPLAY_URI", value=urls["replay_uri"]),
        ]
    else:
        # Legacy mode
        env_vars = [
            client.V1EnvVar(name="STATS_SERVER_URI", value=cfg.STATS_SERVER_URI),
            client.V1EnvVar(name="MACHINE_TOKEN", value=cfg.MACHINE_TOKEN),
        ]

    # ... rest of k8s job creation with env_vars
```

**Step 2: Verify existing tests still pass**

Run: `metta pytest app_backend/tests/job_runner/ -v`
Expected: PASS

**Step 3: Commit**

```bash
git add app_backend/src/metta/app_backend/job_runner/dispatcher.py
git commit -m "Update dispatcher to use presigned URLs when configured"
```

---

## Phase 4: Update Watcher to Read Results from S3

### Task 4.1: Add S3 result reading to watcher

**Files:**
- Modify: `app_backend/src/metta/app_backend/job_runner/watcher.py`
- Modify: `app_backend/src/metta/app_backend/job_runner/config.py`

**Step 1: Add results reading config**

Add to config:
```python
class JobDispatchConfig(BaseSettings):
    # ... existing ...
    # Results bucket (same as EVAL_S3_BUCKET, but for clarity)
    RESULTS_S3_BUCKET: str = ""
```

**Step 2: Add read_results_from_s3 function**

Add to `watcher.py`:

```python
import boto3
import json

def read_results_from_s3(job_id: UUID) -> dict | None:
    cfg = get_dispatch_config()
    if not cfg.RESULTS_S3_BUCKET:
        return None

    s3_client = boto3.client("s3")
    key = f"jobs/{job_id}/results.json"

    try:
        response = s3_client.get_object(Bucket=cfg.RESULTS_S3_BUCKET, Key=key)
        return json.loads(response["Body"].read().decode("utf-8"))
    except s3_client.exceptions.NoSuchKey:
        logger.warning(f"No results found in S3 for job {job_id}")
        return None
    except Exception as e:
        logger.error(f"Failed to read results from S3 for job {job_id}: {e}")
        return None
```

**Step 3: Update _handle_pod_state to read from S3**

Modify `_handle_pod_state()`:

```python
@trace("tournament.job.status_update")
def _handle_pod_state(stats_client: StatsClient, pod: client.V1Pod):
    info = _get_job_info(pod)
    if not info or not pod.status:
        return

    job_id, pod_name = info
    phase = pod.status.phase

    # ... existing span attributes ...

    if phase == "Succeeded":
        # Try to read results from S3 first
        results = read_results_from_s3(job_id)
        if results:
            _update_job_with_results(stats_client, job_id, results)
        _update_job_status(stats_client, job_id, JobStatus.completed)
        _delete_k8s_job_for_pod(pod)
        logger.info(f"Job {job_id} completed (pod {pod_name})")
    # ... rest unchanged
```

**Step 4: Add _update_job_with_results helper**

```python
def _update_job_with_results(stats_client: StatsClient, job_id: UUID, results: dict):
    try:
        stats_client.update_job(job_id, JobRequestUpdate(result=results))
    except Exception as e:
        logger.error(f"Failed to update job {job_id} with results: {e}")
```

**Step 5: Commit**

```bash
git add app_backend/src/metta/app_backend/job_runner/watcher.py app_backend/src/metta/app_backend/job_runner/config.py
git commit -m "Update watcher to read results from S3"
```

---

## Phase 5: Cross-Account K8s Access (Infrastructure Required)

> **Note:** This phase requires AWS infrastructure to be set up first:
> - Eval AWS account created
> - EKS cluster in eval account
> - IAM roles for cross-account access
> - S3 bucket in eval account

### Task 5.1: Add cross-account kubeconfig support

**Files:**
- Modify: `app_backend/src/metta/app_backend/job_runner/config.py`
- Modify: `app_backend/src/metta/app_backend/job_runner/dispatcher.py`
- Modify: `app_backend/src/metta/app_backend/job_runner/watcher.py`

**Step 1: Add eval cluster config**

```python
class JobDispatchConfig(BaseSettings):
    # ... existing ...
    # Eval cluster EKS name (for cross-account access)
    EVAL_EKS_CLUSTER_NAME: str = ""
    EVAL_EKS_REGION: str = "us-west-2"
    EVAL_AWS_ACCOUNT_ID: str = ""
```

**Step 2: Update get_k8s_client for cross-account**

```python
@functools.cache
def get_k8s_client() -> client.BatchV1Api:
    cfg = get_dispatch_config()

    if cfg.LOCAL_DEV:
        if not cfg.LOCAL_DEV_K8S_CONTEXT:
            raise ValueError("LOCAL_DEV=true requires LOCAL_DEV_K8S_CONTEXT to be set")
        load_kube_config(context=cfg.LOCAL_DEV_K8S_CONTEXT)
    elif cfg.EVAL_EKS_CLUSTER_NAME:
        # Cross-account: use exec credential plugin
        load_kube_config_from_eval_cluster(cfg)
    else:
        # Same-account prod: require in-cluster config
        load_incluster_config()

    return client.BatchV1Api()


def load_kube_config_from_eval_cluster(cfg: JobDispatchConfig):
    import tempfile
    import yaml

    kubeconfig = {
        "apiVersion": "v1",
        "kind": "Config",
        "clusters": [{
            "name": "eval",
            "cluster": {
                "server": f"https://{cfg.EVAL_EKS_CLUSTER_NAME}.{cfg.EVAL_EKS_REGION}.eks.amazonaws.com",
                "certificate-authority-data": "...",  # Would need to fetch this
            }
        }],
        "users": [{
            "name": "eval-user",
            "user": {
                "exec": {
                    "apiVersion": "client.authentication.k8s.io/v1beta1",
                    "command": "aws",
                    "args": [
                        "eks", "get-token",
                        "--cluster-name", cfg.EVAL_EKS_CLUSTER_NAME,
                        "--region", cfg.EVAL_EKS_REGION,
                        "--role-arn", cfg.EVAL_ROLE_ARN,
                    ]
                }
            }
        }],
        "contexts": [{
            "name": "eval",
            "context": {"cluster": "eval", "user": "eval-user"}
        }],
        "current-context": "eval"
    }

    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        yaml.dump(kubeconfig, f)
        load_kube_config(config_file=f.name)
```

**Step 3: Commit**

```bash
git add app_backend/src/metta/app_backend/job_runner/
git commit -m "Add cross-account EKS kubeconfig support"
```

---

## Phase 6: CI Pipeline Updates

### Task 6.1: Update CI to push to both ECRs

**Files:**
- Modify: `.github/workflows/deploy.yml` (or equivalent)

**Step 1: Add eval ECR push step**

```yaml
- name: Push to eval ECR
  if: env.EVAL_ECR_REGISTRY != ''
  run: |
    docker tag $PRIMARY_ECR_REGISTRY/episode-runner:$TAG $EVAL_ECR_REGISTRY/episode-runner:$TAG
    docker push $EVAL_ECR_REGISTRY/episode-runner:$TAG
```

**Step 2: Commit**

```bash
git add .github/workflows/
git commit -m "Add eval ECR push to CI pipeline"
```

---

## Summary

| Phase | Description | Dependencies |
|-------|-------------|--------------|
| 1 | S3 presigned URL utilities | None |
| 2 | Refactor single_episode_runner | Phase 1 |
| 3 | Update Dispatcher for presigned URLs | Phase 1 |
| 4 | Update Watcher to read from S3 | None |
| 5 | Cross-account k8s access | AWS infrastructure |
| 6 | CI pipeline updates | AWS infrastructure |

**Testing strategy:**
- Phases 1-4 can be tested locally with LocalStack or mocked S3
- Phase 5 requires actual AWS infrastructure
- Feature flag via `EVAL_S3_BUCKET` config - when empty, uses legacy mode
