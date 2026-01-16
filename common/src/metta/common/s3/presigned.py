import boto3


def generate_presigned_put_url(
    bucket: str,
    key: str,
    expiration_seconds: int = 3600,
    content_type: str | None = None,
) -> str:
    s3_client = boto3.client("s3")
    params = {"Bucket": bucket, "Key": key}
    if content_type:
        params["ContentType"] = content_type
    return s3_client.generate_presigned_url(
        "put_object",
        Params=params,
        ExpiresIn=expiration_seconds,
    )


def generate_presigned_get_url(
    bucket: str,
    key: str,
    expiration_seconds: int = 3600,
) -> str:
    s3_client = boto3.client("s3")
    return s3_client.generate_presigned_url(
        "get_object",
        Params={"Bucket": bucket, "Key": key},
        ExpiresIn=expiration_seconds,
    )
