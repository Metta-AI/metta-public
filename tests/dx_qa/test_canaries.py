"""Nightly Canary Tests for cogames.

These tests hit live infrastructure to validate that prod actually works
from a user's perspective. They run nightly via GitHub Actions.

Key user journeys tested:
- Server reachability (can we connect?)
- Season discovery (can users see available tournaments?)
- Leaderboard viewing (can users see rankings?)
- Policy upload (can users submit policies?) [requires auth]

These are NOT clean room tests - they test against real production services.
Use `pytest -m nightly` to run these tests.

Environment variables:
- COGAMES_AUTH_TOKEN: Authentication token for the cogames server
  (optional - some tests work without auth, others will be skipped)
"""

from __future__ import annotations

import os
from pathlib import Path

import httpx
import pytest

from tests.dx_qa.conftest import run_cogames

# Mark all tests in this module as nightly canaries
pytestmark = [pytest.mark.nightly, pytest.mark.dx_qa]

# Production server URLs (from cogames defaults)
COGAMES_LOGIN_SERVER = "https://softmax.com/api"
OBSERVATORY_API_SERVER = "https://api.observatory.softmax-research.net"


def _setup_auth_token() -> bool:
    """Set up authentication token from environment variable.

    Returns True if token was set up successfully, False otherwise.
    """
    token = os.environ.get("COGAMES_AUTH_TOKEN")
    if not token:
        return False

    # Write token to the cogames config file
    metta_dir = Path.home() / ".metta"
    metta_dir.mkdir(exist_ok=True)

    config_file = metta_dir / "cogames.yaml"
    config_content = f"""login_tokens:
  {COGAMES_LOGIN_SERVER}: {token}
"""
    config_file.write_text(config_content)
    config_file.chmod(0o600)
    return True


def _has_auth_token() -> bool:
    """Check if authentication token is available."""
    # Check environment variable
    if os.environ.get("COGAMES_AUTH_TOKEN"):
        return True

    # Check existing config file
    config_file = Path.home() / ".metta" / "cogames.yaml"
    if config_file.exists():
        content = config_file.read_text()
        return COGAMES_LOGIN_SERVER in content and "login_tokens" in content

    return False


@pytest.fixture(scope="module", autouse=True)
def setup_auth():
    """Set up authentication for the test module."""
    _setup_auth_token()


# ============================================================================
# Infrastructure Health Tests
# These test basic connectivity to production servers
# ============================================================================


class TestServerReachability:
    """Test that production servers are reachable."""

    def test_observatory_api_server_responds(self) -> None:
        """Test that the Observatory API server is reachable and responds.

        This is a basic health check - we just verify the server responds.
        SLO: Response within 10 seconds.
        """
        with httpx.Client(timeout=10.0) as client:
            # Try to hit a lightweight endpoint
            response = client.get(f"{OBSERVATORY_API_SERVER}/health", follow_redirects=True)
            # Accept any 2xx or even 404 (endpoint exists, just not found)
            # We just want to verify the server is up
            assert response.status_code < 500, (
                f"Server returned error status {response.status_code}. Observatory API may be down."
            )

    def test_cogames_login_server_responds(self) -> None:
        """Test that the CoGames login server is reachable.

        SLO: Response within 10 seconds.
        """
        with httpx.Client(timeout=10.0) as client:
            # The login server might redirect or return various status codes
            # We just want to verify it's reachable
            try:
                response = client.get(COGAMES_LOGIN_SERVER, follow_redirects=True)
                assert response.status_code < 500, (
                    f"Server returned error status {response.status_code}. Login server may be down."
                )
            except httpx.HTTPError as e:
                pytest.fail(f"Failed to reach login server: {e}")


# ============================================================================
# Tournament Season Tests
# These test the tournament discovery functionality
# ============================================================================


class TestSeasons:
    """Test tournament season functionality."""

    @pytest.mark.skipif(not _has_auth_token(), reason="No auth token available")
    def test_cogames_seasons_lists_tournaments(self) -> None:
        """Test that cogames seasons command lists available tournaments.

        This is a core user journey - discovering what tournaments are available.
        SLO: Response within 30 seconds.
        """
        result = run_cogames("seasons", timeout=30)

        # The command should succeed
        result.assert_success()

        # Should show either seasons or a message about no seasons
        assert "Tournament Seasons" in result.output or "No seasons found" in result.output, (
            f"Unexpected output from seasons command:\n{result.output[:500]}"
        )

    @pytest.mark.skipif(not _has_auth_token(), reason="No auth token available")
    def test_cogames_seasons_json_output(self) -> None:
        """Test that cogames seasons --json returns valid JSON.

        SLO: Response within 30 seconds.
        """
        result = run_cogames("seasons", "--json", timeout=30)
        result.assert_success()

        # Output should be valid JSON (starts with [ for list)
        output = result.stdout.strip()
        assert output.startswith("["), f"Expected JSON array, got: {output[:100]}"


# ============================================================================
# Leaderboard Tests
# These test the leaderboard viewing functionality
# ============================================================================


class TestLeaderboard:
    """Test leaderboard functionality."""

    @pytest.mark.skipif(not _has_auth_token(), reason="No auth token available")
    def test_cogames_leaderboard_with_valid_season(self) -> None:
        """Test that cogames leaderboard works for an existing season.

        First we need to find a valid season name, then query its leaderboard.
        SLO: Response within 30 seconds per command.
        """
        # First, get available seasons
        seasons_result = run_cogames("seasons", "--json", timeout=30)
        if seasons_result.returncode != 0:
            pytest.skip("Could not fetch seasons list")

        import json

        try:
            seasons = json.loads(seasons_result.stdout)
        except json.JSONDecodeError:
            pytest.skip("Could not parse seasons JSON")

        if not seasons:
            pytest.skip("No seasons available to test leaderboard")

        # Use the first season
        season_name = seasons[0].get("name")
        if not season_name:
            pytest.skip("Season has no name")

        # Now test the leaderboard
        result = run_cogames("leaderboard", "--season", season_name, timeout=30)
        result.assert_success()

        # Should show leaderboard or empty message
        assert f"Leaderboard: {season_name}" in result.output or "No leaderboard entries" in result.output, (
            f"Unexpected leaderboard output:\n{result.output[:500]}"
        )

    @pytest.mark.skipif(not _has_auth_token(), reason="No auth token available")
    def test_cogames_leaderboard_invalid_season_fails_gracefully(self) -> None:
        """Test that cogames leaderboard handles invalid season gracefully.

        SLO: Response within 30 seconds.
        """
        result = run_cogames("leaderboard", "--season", "nonexistent_season_xyz_12345", timeout=30)

        # Should fail with helpful error
        assert result.returncode != 0, "Expected failure for invalid season"
        assert "not found" in result.output.lower() or "404" in result.output, (
            f"Expected 'not found' error, got:\n{result.output[:500]}"
        )


# ============================================================================
# Authentication Tests
# These verify the auth flow works
# ============================================================================


class TestAuthentication:
    """Test authentication functionality."""

    @pytest.mark.skipif(not _has_auth_token(), reason="No auth token available")
    def test_cogames_submissions_requires_valid_auth(self) -> None:
        """Test that cogames submissions command works with valid auth.

        This verifies the auth token is accepted by the server.
        SLO: Response within 30 seconds.
        """
        result = run_cogames("submissions", timeout=30)

        # Should succeed (may show empty list or actual submissions)
        result.assert_success()

        # Should show table header or empty message
        assert "Your Uploaded Policies" in result.output or "No uploads found" in result.output, (
            f"Unexpected submissions output:\n{result.output[:500]}"
        )


# ============================================================================
# Version Command Tests (No Auth Required)
# These can run without authentication
# ============================================================================


class TestVersionNoAuth:
    """Test commands that don't require authentication."""

    def test_cogames_version_shows_packages(self) -> None:
        """Test that cogames version command works.

        This doesn't hit live servers but verifies the CLI is working.
        """
        result = run_cogames("version", timeout=10)
        result.assert_success()
        result.assert_output_contains("cogames")
        result.assert_output_contains("mettagrid")

    def test_cogames_help_works(self) -> None:
        """Test that cogames --help works.

        Basic smoke test for CLI functionality.
        """
        result = run_cogames("--help", timeout=10)
        result.assert_success()
        result.assert_output_contains("CoGames")


# ============================================================================
# Upload Tests (Placeholder for Rhys)
# These will test policy upload functionality
# ============================================================================


class TestUpload:
    """Test policy upload functionality.

    These tests require authentication and will upload test policies.
    TODO: Rhys to implement actual upload tests.
    """

    @pytest.mark.skip(reason="Upload tests not yet implemented - placeholder for Rhys")
    def test_cogames_upload_dry_run(self) -> None:
        """Test that cogames upload --dry-run validates without uploading.

        Placeholder test for upload functionality.
        """
        pass

    @pytest.mark.skip(reason="Upload tests not yet implemented - placeholder for Rhys")
    def test_cogames_upload_and_submit(self) -> None:
        """Test full upload and submit flow.

        Placeholder test for end-to-end upload workflow.
        """
        pass
