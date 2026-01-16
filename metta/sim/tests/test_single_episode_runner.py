import json
import pytest
from unittest.mock import patch, MagicMock
from metta.sim.single_episode_runner import load_job_spec_from_url, upload_results_to_url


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


def test_upload_results_to_url():
    results = {"scores": [100, 200]}

    with patch("requests.put") as mock_put:
        mock_put.return_value = MagicMock(status_code=200, raise_for_status=lambda: None)
        upload_results_to_url("https://s3.amazonaws.com/bucket/results.json?signature=xxx", results)

    mock_put.assert_called_once()
    call_args = mock_put.call_args
    assert "results.json" in call_args[0][0]
