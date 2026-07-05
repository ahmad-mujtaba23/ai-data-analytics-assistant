from functools import lru_cache
from typing import BinaryIO

import boto3
from botocore.client import BaseClient
from botocore.config import Config

from app.core.config import settings


@lru_cache
def get_r2_client() -> BaseClient:
    return boto3.client(
        "s3",
        endpoint_url=settings.R2_ENDPOINT_URL,
        aws_access_key_id=settings.R2_ACCESS_KEY_ID,
        aws_secret_access_key=settings.R2_SECRET_ACCESS_KEY,
        config=Config(signature_version="s3v4"),
    )


def upload_file(key: str, fileobj: BinaryIO, content_type: str = "text/csv") -> str:
    client = get_r2_client()
    client.upload_fileobj(
        fileobj,
        settings.R2_BUCKET_NAME,
        key,
        ExtraArgs={"ContentType": content_type},
    )
    return key


def delete_file(key: str) -> None:
    client = get_r2_client()
    client.delete_object(Bucket=settings.R2_BUCKET_NAME, Key=key)


def download_file(key: str, dest_path: str) -> None:
    client = get_r2_client()
    client.download_file(settings.R2_BUCKET_NAME, key, dest_path)


def move_file(src_key: str, dest_key: str) -> str:
    client = get_r2_client()
    client.copy_object(
        Bucket=settings.R2_BUCKET_NAME,
        Key=dest_key,
        CopySource={"Bucket": settings.R2_BUCKET_NAME, "Key": src_key},
    )
    client.delete_object(Bucket=settings.R2_BUCKET_NAME, Key=src_key)
    return dest_key


def generate_presigned_url(key: str, expires_in: int = 3600) -> str:
    client = get_r2_client()
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": settings.R2_BUCKET_NAME, "Key": key},
        ExpiresIn=expires_in,
    )