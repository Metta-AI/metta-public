# Subprocess Isolation for Policy Submissions

## Problem
When rehydrating user-submitted policies from S3, they were loaded in-place, causing namespace conflicts between user code and installed packages. For example, if a user submitted `cogames.policy.my_agent.MyAgent`, Python would resolve `cogames` to the installed package instead of the user's submitted files.

## Solution
Implemented subprocess isolation for loading untrusted user submissions:

1. **New module**: `packages/mettagrid/python/src/mettagrid/policy/subprocess_policy.py`
   - `SubprocessPolicyProxy`: Runs user policy in isolated subprocess
   - `SubprocessAgentPolicy`: Forwards `step()` calls to subprocess
   - `_policy_worker`: Subprocess entry point with user's code at front of sys.path

2. **Updated**: `packages/mettagrid/python/src/mettagrid/policy/prepare_policy_spec.py`
   - Added `load_isolated_policy_from_local_dir()`: Load policy in subprocess from local dir
   - Added `load_isolated_policy_from_s3()`: Download from S3 and load in subprocess

3. **Updated**: `packages/mettagrid/python/src/mettagrid/util/uri_resolvers/schemes.py`
   - Added `load_isolated_policy_from_uri()`: High-level function for isolated loading
   - `.mpt` files: Still loaded directly (our code, no isolation needed)
   - S3 submissions: Loaded in isolated subprocess

## Usage
```python
from mettagrid.util.uri_resolvers.schemes import load_isolated_policy_from_uri

# Load with isolation (for user submissions)
policy = load_isolated_policy_from_uri(
    policy_env_info=policy_env_info,
    uri="s3://bucket/path/submission.zip",
    device="cpu",
)

# Use normally
agent_policy = policy.agent_policy(0)
action = agent_policy.step(observation)
```

## Key Design Decisions
- Uses `multiprocessing.get_context("spawn")` for clean subprocess state
- Communication via `multiprocessing.Queue` with pickle serialization
- Subprocess has extraction_root at front of sys.path, preventing conflicts
- `.mpt` files bypass isolation (they use our `MptPolicy`, not user code)

## Tests
Added `packages/mettagrid/tests/policy/test_subprocess_policy.py` with:
- Basic subprocess loading test
- Multi-agent step test
- Namespace isolation verification
