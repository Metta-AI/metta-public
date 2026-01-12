# GPU Testing Setup

This document describes how to set up and use GPU testing in the Metta CI/CD pipeline.

## Overview

We have a dedicated GPU testing workflow that runs tests requiring NVIDIA GPU hardware. This workflow uses GitHub's GPU-powered runners with NVIDIA T4 GPUs, which are available as GitHub-hosted runners.

## GitHub Runner Setup

GitHub offers GPU runners as part of their larger runners offering. These runners come with:
- **GPU**: NVIDIA T4 Tensor Core GPU
- **OS**: Ubuntu 20.04 or 22.04
- **Image**: NVIDIA GPU-Optimized Image for AI and HPC
- **CUDA**: Pre-installed with CUDA toolkit

### Setting Up GPU Runners

1. **Navigate to Runner Settings**
   - Go to your repository or organization Settings
   - Click on "Actions" → "Runners"

2. **Create a New Runner**
   - Click "New runner" → "New GitHub-hosted runner"
   - Provide a name (e.g., `ubuntu-gpu-t4-4core`)

3. **Configure the Runner**
   - **Platform**: Select Linux
   - **Image**: Under the "Partner" tab, select "NVIDIA GPU-Optimized Image for AI and HPC"
   - **Size**: Choose a GPU-powered option (e.g., 4-core with T4 GPU)

4. **Additional Settings**
   - Set maximum concurrency (how many jobs can run simultaneously)
   - Assign to a runner group if needed

5. **Update Workflow**
   - Update the `runs-on` field in `.github/workflows/gpu-tests.yml` to match your runner label
   - Default is `ubuntu-gpu-t4-4core`

### Cost Considerations

GPU runners incur additional costs beyond standard runners. Monitor usage through:
- GitHub Actions usage page
- Set spending limits in organization settings
- Consider limiting concurrent GPU jobs

## Using GPU Tests

### Marking Tests for GPU

Use the `@pytest.mark.gpu` decorator on any test that requires GPU hardware:

```python
import pytest

@pytest.mark.gpu
def test_cuda_training():
    """Test that requires GPU/CUDA."""
    import torch
    assert torch.cuda.is_available()
    # ... GPU-dependent test code ...
```

### Running GPU Tests Locally

If you have a GPU-enabled machine:

```bash
# Run only GPU tests
metta pytest -m gpu

# Run GPU tests with verbose output
metta pytest -m gpu -v

# Run specific GPU test file
metta pytest tests/integration/test_performance_regression.py -m gpu
```

### Running GPU Tests in CI

GPU tests run automatically in the `gpu-tests.yml` workflow when:
- Code is pushed to `main`
- Pull requests are opened or updated
- Manually triggered via workflow_dispatch

To run the GPU test stage locally (requires GPU hardware):

```bash
metta ci --stage gpu-tests
```

### CI Integration

The GPU tests are integrated into the CI pipeline via:

1. **Workflow File**: `.github/workflows/gpu-tests.yml`
   - Separate from main CI workflow
   - Runs on GPU runners
   - Includes GPU availability verification

2. **CI Runner**: `metta/setup/tools/ci_runner.py`
   - New `gpu-tests` stage
   - Runs tests marked with `@pytest.mark.gpu`
   - Can be invoked via `metta ci --stage gpu-tests`

3. **Test Configuration**: `conftest.py` and `pyproject.toml`
   - GPU marker registered
   - Available for filtering tests

## Workflow Structure

The GPU tests workflow follows the same structure as the main CI workflow:

```
graphite-ci-optimizer → setup-checks → gpu-tests → gpu-tests-summary
```

- **graphite-ci-optimizer**: Checks if CI should run based on Graphite stack position
- **setup-checks**: Determines if code changes warrant running GPU tests
- **gpu-tests**: Runs tests marked with `@pytest.mark.gpu`
- **gpu-tests-summary**: Reports overall test status

## Verification

The workflow includes a GPU verification step that runs `nvidia-smi` to ensure:
- GPU is available
- Driver is loaded correctly
- CUDA is accessible

## Example Test

See `tests/rl/test_gpu.py` for examples:

```python
@pytest.mark.gpu
class TestGPUAvailability:
    def test_cuda_available(self):
        """Verify CUDA is available and report GPU info."""
        assert torch.cuda.is_available(), "CUDA is not available"
        # ... GPU-dependent test code ...
```

## Troubleshooting

### Runner Not Available

If you see "No runner matching the label 'ubuntu-gpu-t4-4core'":
1. Verify the runner is created in Settings → Actions → Runners
2. Check the runner name matches the `runs-on` field in the workflow
3. Ensure the runner is not paused or offline

### CUDA Not Available

If tests fail with "CUDA not available":
1. Check the runner is using the NVIDIA GPU-Optimized Image
2. Verify `nvidia-smi` runs successfully in the verification step
3. Ensure PyTorch or other ML libraries are installed with CUDA support

### Tests Not Running

If GPU tests aren't being collected:
1. Verify the test is marked with `@pytest.mark.gpu`
2. Check `conftest.py` registers the `gpu` marker
3. Run `pytest -m gpu --collect-only` to see what tests would run

## Documentation References

- [GitHub GPU Runners Announcement](https://github.blog/changelog/2024-07-08-github-actions-gpu-hosted-runners-are-now-generally-available)
- [Managing Larger Runners](https://docs.github.com/actions/using-github-hosted-runners/about-larger-runners)
- [pytest markers documentation](https://docs.pytest.org/en/stable/example/markers.html)

## Alternative Solutions

If GitHub's GPU runners don't meet your needs, consider:
- **Self-hosted runners**: Set up your own GPU-enabled machines
- **Third-party services**: Machine.dev offers GPU runners for GitHub Actions
- **Cloud providers**: AWS, GCP, Azure offer GPU instances that can act as self-hosted runners

