from metta.common.s3.presigned import generate_presigned_put_url, generate_presigned_get_url


def _has_signature(url: str) -> bool:
    return "X-Amz-Signature" in url or "Signature=" in url


def test_generate_presigned_put_url():
    url = generate_presigned_put_url(
        bucket="test-bucket",
        key="jobs/123/results.json",
        expiration_seconds=3600,
    )
    assert "test-bucket" in url
    assert "jobs/123/results.json" in url
    assert _has_signature(url)


def test_generate_presigned_get_url():
    url = generate_presigned_get_url(
        bucket="test-bucket",
        key="policies/v1.pt",
        expiration_seconds=3600,
    )
    assert "test-bucket" in url
    assert "policies/v1.pt" in url
    assert _has_signature(url)
