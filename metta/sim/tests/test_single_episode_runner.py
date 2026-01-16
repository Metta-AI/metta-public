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
