# DX QA - Developer Experience Quality Assurance

## What is DX QA?

DX QA validates the **real user experience** - not just code paths. While unit tests and integration tests verify that
code works correctly in isolation, DX QA tests what happens when a user installs cogames from a wheel and tries to use
it.

**The north star:** A Haiku-class agent should be able to install cogames and complete the user journey without human
help.

The user journey we validate:

1. **Install** - Package installs correctly from wheel
2. **Explore** - Discovery commands work (missions, variants, policies, docs)
3. **Validate** - Environment is properly configured
4. **Play** - Core gameplay functionality works
5. **Create** - Users can create custom content

## Two Loops, One Truth

The pytest test suite (`tests/dx_qa/test_dx_qa.py`) is the **single source of truth**. Both environments run the same
tests, but have different setup paths.

### Inner Loop: Local Development

**Purpose:** Fast iteration for Softmax developers. Build -> clean install -> test -> teardown. No network, no registry
pollution.

**When to use:** Before pushing changes, after modifying CLI commands, when adding new user-facing features.

```bash
# From packages/cogames/
./devops/dx-qa/run-dx-qa-local.sh
```

### Outer Loop: CI

**Purpose:** True isolation for release gates. Runs in GitHub Actions after build, blocks publish on failure.

**When it runs:** Automatically on every release build, before publishing to PyPI.

```bash
# Build the Docker image (from packages/cogames/)
docker build -f devops/dx-qa/Dockerfile.dx-qa -t cogames-dx-qa devops/dx-qa/

# Run tests with wheel mounted
docker run -v $(pwd)/dist:/dist cogames-dx-qa
```

## Local Setup

### Prerequisites

```bash
# One-time setup
pip install build twine pytest
```

### Running Locally

```bash
cd packages/cogames
./devops/dx-qa/run-dx-qa-local.sh
```

The script will:

1. Build the cogames wheel
2. Validate package metadata with twine
3. Create a clean virtual environment
4. Install cogames from the local wheel (no network)
5. Run the pytest test suite
6. Clean up the temporary environment

## Understanding Test Output

### Successful Run

```
=== cogames Local DX QA ===
[1/5] Building package...
[2/5] Checking package with twine...
[3/5] Creating clean environment...
[4/5] Installing from local wheel...
[5/5] Running DX QA tests...
tests/dx_qa/test_dx_qa.py::TestInstallVerification::test_cogames_command_is_available PASSED
tests/dx_qa/test_dx_qa.py::TestInstallVerification::test_cogames_help_shows_usage PASSED
tests/dx_qa/test_dx_qa.py::TestInstallVerification::test_cogames_version_shows_installed_packages PASSED
...
=== Local DX QA passed ===
```

### Failed Test

```
FAILED tests/dx_qa/test_dx_qa.py::TestExplore::test_cogames_missions_lists_available_missions
    AssertionError: Output does not contain 'training_facility'.
    stdout: Error: No missions found
    stderr:
```

**What to do:** The error shows exactly what was expected vs. what happened. Check if:

- The mission registry is properly populated
- Required data files are included in the wheel
- There's a missing dependency

### Timing Data

Use `pytest --durations=0` to see timing for all tests:

```
========================= slowest durations =========================
0.23s call     tests/dx_qa/test_dx_qa.py::TestInstallVerification::test_cogames_help_shows_usage
0.15s call     tests/dx_qa/test_dx_qa.py::TestInstallVerification::test_cogames_command_is_available
```

If a test consistently takes >5s, it may indicate a performance issue.

## Common Issues

### Missing System Libraries (CI)

```
ImportError: libgomp.so.1: cannot open shared object file
```

**Fix:** Add the library to `Dockerfile.dx-qa`:

```dockerfile
RUN apt-get update && apt-get install -y --no-install-recommends \
    libgomp1 \
    # ... add your library here
```

### Package Data Not Included

```
FileNotFoundError: [Errno 2] No such file or directory: '.../maps/training_facility.map'
```

**Fix:** Check `pyproject.toml` `[tool.setuptools.package-data]` section includes the required files.

## Known Issues

### `cogames docs readme` Fails When Installed from Wheel

The `cogames docs readme` command fails when cogames is installed from a wheel because it uses
`Path(__file__).parent.parent.parent` to locate README.md, which points to site-packages instead of the source tree.

**Status:** Known limitation. The docs index (`cogames docs`) works, but fetching specific documents that live outside
the package fails.

**Workaround:** Access documentation via the GitHub repo or PyPI page.

**Future fix:** Include docs in `package_data` or use `importlib.resources` for bundled documentation.

## Adding New Tests

When adding new CLI commands or features, add corresponding tests to `tests/dx_qa/test_dx_qa.py`.

### Test Structure

```python
def test_cogames_new_command(self) -> None:
    """Test that cogames new-command works."""
    result = run_cogames("new-command", "--flag", "value")
    result.assert_success()
    result.assert_output_contains("expected text")
```

### Test Categories

Tests are organized into classes matching the user journey:

1. **TestInstallVerification** - Command exists, help works
2. **TestExplore** - Discovery commands (missions, variants, etc.)
3. **TestValidate** - Configuration and environment checks
4. **TestPlay** - Core gameplay functionality
5. **TestCreate** - Policy and mission creation
6. **TestRun** - Evaluation functionality
7. **TestErrorHandling** - Graceful error messages

### Pytest Assert Reference

```python
# Using CommandResult helper methods
result.assert_success()          # Exit code 0
result.assert_failure()          # Non-zero exit code
result.assert_output_contains("substring")  # Output contains

# Standard pytest assertions
assert result.returncode == 0
assert "expected" in result.output
assert result.duration < 5.0  # Performance check
```

## Directory Structure

```
packages/cogames/devops/dx-qa/
├── README.md              # This file
├── conftest.py            # Pytest fixtures (copied to Docker)
├── test_dx_qa.py          # Test suite (copied to Docker)
├── __init__.py            # Package marker
├── run-dx-qa-local.sh     # Local dev wrapper script
├── Dockerfile.dx-qa       # CI container specification
└── entrypoint.sh          # CI container entrypoint

tests/dx_qa/               # Primary test location
├── __init__.py
├── conftest.py            # Pytest fixtures
└── test_dx_qa.py          # Test suite
```

## CI Integration

The DX QA tests integrate into the GitHub Actions workflow. See the release workflow for how the Docker container is
built and run as a release gate.

### Integration Point

```yaml
# In .github/workflows/release-cogames.yml
- name: Run DX QA tests
  run: |
    docker build -f packages/cogames/devops/dx-qa/Dockerfile.dx-qa \
      -t cogames-dx-qa packages/cogames/devops/dx-qa/
    docker run -v ${{ github.workspace }}/dist:/dist cogames-dx-qa
```

## Philosophy

**Why clean room testing?**

- Unit tests run in development environments with all dev dependencies
- CI tests run in environments with test fixtures and mocks
- Users run in fresh environments with only the published wheel

DX QA catches issues that slip through other testing:

- Missing package data files
- Incorrect entry point configuration
- Runtime dependencies not declared
- Import errors that only appear without dev dependencies
- CLI commands that fail when run standalone
