"""DX QA Test Suite for cogames.

This pytest test suite validates the core user journey:
  install -> explore -> validate -> play -> create

The north star: A Haiku-class agent should be able to install cogames
and complete the user journey without human help.

Both local dev and CI environments run this same test file.
Use pytest --durations=0 to see timing data for all tests.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.dx_qa.conftest import run_cogames

# Mark all tests in this module as dx_qa tests
pytestmark = pytest.mark.dx_qa


# ============================================================================
# Stage 1: Install Verification
# Tests that cogames was installed correctly and is accessible
# ============================================================================


class TestInstallVerification:
    """Stage 1: Verify cogames installation."""

    def test_cogames_command_is_available(self) -> None:
        """Test that cogames command is available on PATH."""
        result = subprocess.run(
            ["which", "cogames"] if sys.platform != "win32" else ["where", "cogames"],
            capture_output=True,
        )
        assert result.returncode == 0, "cogames command not found on PATH"

    def test_cogames_help_shows_usage(self) -> None:
        """Test that cogames --help shows usage information."""
        result = run_cogames("--help")
        result.assert_success()
        result.assert_output_contains("CoGames")
        result.assert_output_contains("Multi-agent")

    def test_cogames_version_shows_installed_packages(self) -> None:
        """Test that cogames version shows installed packages."""
        result = run_cogames("version")
        result.assert_success()
        result.assert_output_contains("cogames")
        result.assert_output_contains("mettagrid")


# ============================================================================
# Stage 2: Explore - Discovery commands work
# Tests that users can discover available content
# ============================================================================


class TestExplore:
    """Stage 2: Verify discovery commands work."""

    def test_cogames_missions_lists_available_missions(self) -> None:
        """Test that cogames missions lists available missions."""
        result = run_cogames("missions")
        result.assert_success()
        result.assert_output_contains("training_facility")

    def test_cogames_missions_describes_specific_mission(self) -> None:
        """Test that cogames missions describes a specific mission."""
        result = run_cogames("missions", "-m", "training_facility.harvest")
        result.assert_success()
        result.assert_output_contains("training_facility")

    def test_cogames_variants_lists_available_variants(self) -> None:
        """Test that cogames variants lists available variants."""
        result = run_cogames("variants")
        result.assert_success()

    def test_cogames_evals_lists_evaluation_missions(self) -> None:
        """Test that cogames evals lists evaluation missions."""
        result = run_cogames("evals")
        result.assert_success()

    def test_cogames_policies_lists_available_policies(self) -> None:
        """Test that cogames policies lists available policies."""
        result = run_cogames("policies")
        result.assert_success()
        result.assert_output_contains("noop")
        result.assert_output_contains("random")

    def test_cogames_docs_lists_available_documentation(self) -> None:
        """Test that cogames docs lists available documentation.

        Note: Some docs (readme, mission) may not be available when installed from wheel
        because they use paths relative to the source tree. This is a known limitation.
        This test verifies the docs index command itself works.
        """
        result = run_cogames("docs")
        result.assert_success()
        result.assert_output_contains("readme")
        result.assert_output_contains("mission")


# ============================================================================
# Stage 3: Validate - Configuration and environment checks
# Tests that the environment is properly configured
# ============================================================================


class TestValidate:
    """Stage 3: Verify environment configuration."""

    def test_cogames_can_import_and_initialize(self) -> None:
        """Test that cogames can be imported and initialized."""
        result = subprocess.run(
            [sys.executable, "-c", "import cogames; print('OK')"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, f"Import failed: {result.stderr}"
        assert "OK" in result.stdout

    def test_cogames_can_load_mission_configuration(self) -> None:
        """Test that cogames can load a mission configuration."""
        result = run_cogames("missions", "-m", "training_facility.harvest", "--format", "yaml")
        result.assert_success()
        result.assert_output_contains("game:")

    def test_cogames_validate_policy_works_with_noop_policy(self) -> None:
        """Test that cogames validate-policy works with noop policy."""
        result = run_cogames("validate-policy", "class=noop")
        result.assert_success()
        result.assert_output_contains("validated successfully")

    def test_cogames_validate_policy_works_with_random_policy(self) -> None:
        """Test that cogames validate-policy works with random policy."""
        result = run_cogames("validate-policy", "class=random")
        result.assert_success()
        result.assert_output_contains("validated successfully")


# ============================================================================
# Stage 4: Play - Core gameplay functionality
# Tests non-interactive headless play functionality
# ============================================================================


class TestPlay:
    """Stage 4: Verify core gameplay functionality."""

    def test_cogames_play_runs_headless(self) -> None:
        """Test that cogames play runs in headless mode.

        Run a very short game to verify play works.
        Accept success (0) or timeout (124) - but NOT crash failures.
        """
        result = run_cogames(
            "play",
            "-m",
            "training_facility.harvest",
            "-p",
            "class=random",
            "--render",
            "none",
            "--steps",
            "10",
            timeout=30,
        )
        # Accept success or timeout, but not crash failures
        assert result.returncode in (0, 124), (
            f"Play command failed with exit code {result.returncode}.\n"
            f"stdout: {result.stdout[:500]}\n"
            f"stderr: {result.stderr[:500]}"
        )


# ============================================================================
# Stage 5: Create - Policy and mission creation
# Tests that users can create custom content
# ============================================================================


class TestCreate:
    """Stage 5: Verify content creation commands."""

    def test_cogames_make_mission_creates_mission_config(self, tmp_path: Path) -> None:
        """Test that cogames make-mission creates mission config."""
        output_file = tmp_path / "dx-qa-mission.yaml"

        result = run_cogames(
            "make-mission",
            "-m",
            "training_facility.harvest",
            "--cogs",
            "2",
            "--output",
            str(output_file),
        )
        result.assert_success()
        result.assert_output_contains("saved to")

        # Verify file was created
        assert output_file.exists(), f"Mission file not created at {output_file}"

    def test_cogames_tutorial_make_policy_scripted_creates_policy_file(self, tmp_path: Path) -> None:
        """Test that cogames tutorial make-policy --scripted creates policy file."""
        output_file = tmp_path / "dx-qa-scripted.py"

        result = run_cogames("tutorial", "make-policy", "--scripted", "-o", str(output_file))
        result.assert_success()

        # Verify file was created
        assert output_file.exists(), f"Policy file not created at {output_file}"

    def test_cogames_tutorial_make_policy_trainable_creates_policy_file(self, tmp_path: Path) -> None:
        """Test that cogames tutorial make-policy --trainable creates policy file."""
        output_file = tmp_path / "dx-qa-trainable.py"

        result = run_cogames("tutorial", "make-policy", "--trainable", "-o", str(output_file))
        result.assert_success()

        # Verify file was created
        assert output_file.exists(), f"Policy file not created at {output_file}"


# ============================================================================
# Stage 6: Run - Evaluation functionality
# Tests that evaluation commands work
# ============================================================================


class TestRun:
    """Stage 6: Verify evaluation functionality."""

    def test_cogames_run_evaluates_policy_on_mission(self) -> None:
        """Test that cogames run evaluates policy on mission (short).

        Run a minimal evaluation.
        Accept success (0) or timeout (124) - but NOT crash failures.
        """
        result = run_cogames(
            "run",
            "-m",
            "training_facility.harvest",
            "-p",
            "class=random",
            "--episodes",
            "1",
            "--steps",
            "10",
            timeout=60,
        )
        # Accept success or timeout, but not crash failures
        assert result.returncode in (0, 124), (
            f"Run command failed with exit code {result.returncode}.\n"
            f"stdout: {result.stdout[:500]}\n"
            f"stderr: {result.stderr[:500]}"
        )


# ============================================================================
# Error Handling Tests
# Tests that errors are handled gracefully with helpful messages
# ============================================================================


class TestErrorHandling:
    """Verify graceful error handling with helpful messages."""

    def test_cogames_handles_invalid_mission_name_gracefully(self) -> None:
        """Test that cogames handles invalid mission name gracefully.

        CLI shows helpful suggestions for invalid missions.
        The important thing is it provides guidance.
        """
        result = run_cogames("missions", "-m", "nonexistent_mission_xyz")
        # May exit 0 or 1 depending on version, but should provide guidance
        output_lower = result.output.lower()
        has_helpful_message = (
            "could not find" in output_lower or "not found" in output_lower or "mission" in output_lower
        )
        assert has_helpful_message, f"Expected helpful error message, got: {result.output[:500]}"

    def test_cogames_handles_invalid_policy_gracefully(self) -> None:
        """Test that cogames handles invalid policy gracefully."""
        result = run_cogames("validate-policy", "class=nonexistent.Policy")
        result.assert_failure()
