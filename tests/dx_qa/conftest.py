"""DX QA pytest fixtures and configuration.

This module provides fixtures for the DX QA test suite, which validates
the cogames user journey: install -> explore -> validate -> play -> create.

The north star: A Haiku-class agent should be able to install cogames
and complete the user journey without human help.
"""

from __future__ import annotations

import subprocess
import time
from collections.abc import Callable, Generator
from dataclasses import dataclass

import pytest


@dataclass
class CommandResult:
    """Result from running a CLI command."""

    returncode: int
    stdout: str
    stderr: str
    duration: float

    @property
    def output(self) -> str:
        """Combined stdout and stderr."""
        return self.stdout + self.stderr

    def assert_success(self) -> None:
        """Assert the command succeeded (exit code 0)."""
        assert self.returncode == 0, (
            f"Command failed with exit code {self.returncode}.\n"
            f"stdout: {self.stdout[:1000]}\n"
            f"stderr: {self.stderr[:1000]}"
        )

    def assert_failure(self) -> None:
        """Assert the command failed (non-zero exit code)."""
        assert self.returncode != 0, f"Expected failure but command succeeded.\nstdout: {self.stdout[:500]}"

    def assert_output_contains(self, substring: str) -> None:
        """Assert the output contains a substring."""
        assert substring in self.output, (
            f"Output does not contain '{substring}'.\n" f"stdout: {self.stdout[:1000]}\n" f"stderr: {self.stderr[:1000]}"
        )


def run_cogames(*args: str, timeout: int = 60) -> CommandResult:
    """Run a cogames CLI command and return the result.

    Args:
        *args: Command arguments to pass to cogames
        timeout: Maximum time to wait for command completion (seconds)

    Returns:
        CommandResult with stdout, stderr, returncode and duration
    """
    start_time = time.time()
    try:
        result = subprocess.run(
            ["cogames", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration = time.time() - start_time
        return CommandResult(
            returncode=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
            duration=duration,
        )
    except subprocess.TimeoutExpired:
        duration = time.time() - start_time
        return CommandResult(
            returncode=124,  # Standard timeout exit code
            stdout="",
            stderr=f"Command timed out after {timeout} seconds",
            duration=duration,
        )


@pytest.fixture
def cogames() -> Callable[..., CommandResult]:
    """Fixture providing a function to run cogames commands.

    Usage:
        def test_help(cogames):
            result = cogames("--help")
            result.assert_success()
            result.assert_output_contains("CoGames")
    """
    return run_cogames


@pytest.fixture
def timing_tracker(request: pytest.FixtureRequest) -> Generator[dict[str, float], None, None]:
    """Track test timing for SLO monitoring.

    Yields a dict that the test can populate with timing data.
    After the test, logs the timing information.
    """
    timing_data: dict[str, float] = {}
    yield timing_data

    # Log timing after test completes
    test_name = request.node.name
    for key, duration in timing_data.items():
        print(f"[TIMING] {test_name}.{key}: {duration:.3f}s")
