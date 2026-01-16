from unittest.mock import MagicMock, patch
from uuid import uuid4

from metta.app_backend.job_runner.dispatcher import generate_job_presigned_urls


def test_generate_job_presigned_urls():
    job_id = uuid4()
    policy_s3_paths = ["policies/v1.pt", "policies/v2.pt"]

    with patch("metta.app_backend.job_runner.dispatcher.boto3.client") as mock_boto:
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

    assert "spec_put_uri" in urls
    assert "spec_get_uri" in urls
    assert "results_uri" in urls
    assert "replay_uri" in urls
    assert len(urls["policy_uris"]) == 2
