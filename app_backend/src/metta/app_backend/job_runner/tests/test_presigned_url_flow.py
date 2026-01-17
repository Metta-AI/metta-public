import json
from unittest.mock import MagicMock, patch
from uuid import uuid4

from pytest_httpserver import HTTPServer

from metta.sim.single_episode_runner import load_job_spec_from_url, upload_results_to_url


def test_load_job_spec_from_url(httpserver: HTTPServer):
    test_spec = {
        "policy_uris": ["s3://test/policy.zip"],
        "assignments": [0, 1],
        "env": {"game": "test"},
        "seed": 42,
    }
    httpserver.expect_request("/spec.json").respond_with_json(test_spec)

    loaded_spec = load_job_spec_from_url(httpserver.url_for("/spec.json"))
    assert loaded_spec == test_spec


def test_upload_results_to_url(httpserver: HTTPServer):
    test_results = {"scores": [100, 200], "episode_length": 500}

    httpserver.expect_request(
        "/results.json",
        method="PUT",
        data=json.dumps(test_results),
    ).respond_with_data("", status=200)

    upload_results_to_url(httpserver.url_for("/results.json"), test_results)


def test_generate_presigned_urls():
    from metta.app_backend.job_runner.dispatcher import generate_job_presigned_urls

    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://s3.example.com/presigned"

    with patch("metta.app_backend.job_runner.dispatcher.boto3.client", return_value=mock_s3):
        job_id = uuid4()
        urls = generate_job_presigned_urls(
            job_id=job_id,
            policy_s3_paths=["policies/test-policy.zip"],
            eval_bucket="test-eval-bucket",
            policy_bucket="test-policy-bucket",
            expiration=3600,
        )

    assert "spec_put_uri" in urls
    assert "spec_get_uri" in urls
    assert "results_uri" in urls
    assert "replay_uri" in urls
    assert "policy_uris" in urls
    assert len(urls["policy_uris"]) == 1

    assert mock_s3.generate_presigned_url.call_count == 5


def test_watcher_reads_results_from_s3():
    from metta.app_backend.job_runner.watcher import read_results_from_s3

    job_id = uuid4()
    test_results = {"scores": [100, 200], "episode_length": 500}

    mock_s3 = MagicMock()
    mock_body = MagicMock()
    mock_body.read.return_value = json.dumps(test_results).encode("utf-8")
    mock_s3.get_object.return_value = {"Body": mock_body}

    with (
        patch("metta.app_backend.job_runner.watcher.get_dispatch_config") as mock_config,
        patch("metta.app_backend.job_runner.watcher.boto3.client", return_value=mock_s3),
    ):
        mock_config.return_value.RESULTS_S3_BUCKET = "test-results-bucket"
        results = read_results_from_s3(job_id)

    assert results == test_results
    mock_s3.get_object.assert_called_once_with(
        Bucket="test-results-bucket",
        Key=f"jobs/{job_id}/results.json",
    )


def test_watcher_returns_none_when_no_bucket_configured():
    from metta.app_backend.job_runner.watcher import read_results_from_s3

    job_id = uuid4()

    with patch("metta.app_backend.job_runner.watcher.get_dispatch_config") as mock_config:
        mock_config.return_value.RESULTS_S3_BUCKET = ""
        results = read_results_from_s3(job_id)

    assert results is None


def test_watcher_returns_none_when_no_results_in_s3():
    from metta.app_backend.job_runner.watcher import read_results_from_s3

    job_id = uuid4()

    mock_s3 = MagicMock()
    mock_s3.exceptions.NoSuchKey = type("NoSuchKey", (Exception,), {})
    mock_s3.get_object.side_effect = mock_s3.exceptions.NoSuchKey()

    with (
        patch("metta.app_backend.job_runner.watcher.get_dispatch_config") as mock_config,
        patch("metta.app_backend.job_runner.watcher.boto3.client", return_value=mock_s3),
    ):
        mock_config.return_value.RESULTS_S3_BUCKET = "test-results-bucket"
        results = read_results_from_s3(job_id)

    assert results is None


def test_dispatcher_uses_presigned_urls_when_configured():
    import requests as requests_module

    from metta.app_backend.job_runner.dispatcher import create_episode_job
    from metta.app_backend.models.job_request import JobRequest, JobType

    job = JobRequest(
        id=uuid4(),
        job_type=JobType.episode,
        job={"policy_uris": [], "assignments": [], "env": {}},
    )

    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://s3.example.com/presigned"

    mock_batch_v1 = MagicMock()
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()

    with (
        patch("metta.app_backend.job_runner.dispatcher.get_dispatch_config") as mock_config,
        patch("metta.app_backend.job_runner.dispatcher.get_k8s_client", return_value=mock_batch_v1),
        patch("metta.app_backend.job_runner.dispatcher.boto3.client", return_value=mock_s3),
        patch.object(requests_module, "put", return_value=mock_response) as mock_put,
    ):
        mock_cfg = mock_config.return_value
        mock_cfg.EVAL_S3_BUCKET = "eval-bucket"
        mock_cfg.POLICY_S3_BUCKET = "policy-bucket"
        mock_cfg.PRESIGNED_URL_EXPIRATION = 3600
        mock_cfg.EPISODE_RUNNER_IMAGE = "test-image:latest"
        mock_cfg.LOCAL_DEV = True
        mock_cfg.LOCAL_DEV_MOUNTS = ""
        mock_cfg.LOCAL_DEV_AWS_PROFILE = ""
        mock_cfg.JOB_NAMESPACE = "jobs"

        job_name = create_episode_job(job)

    assert job_name.startswith("job-")
    mock_batch_v1.create_namespaced_job.assert_called_once()

    call_args = mock_batch_v1.create_namespaced_job.call_args
    k8s_job = call_args.kwargs["body"]
    env_vars = k8s_job.spec.template.spec.containers[0].env

    env_names = [e.name for e in env_vars]
    assert "JOB_SPEC_URI" in env_names
    assert "RESULTS_URI" in env_names
    assert "REPLAY_URI" in env_names
