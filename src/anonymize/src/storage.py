"""S3-compatible object storage adapter for MinIO or Amazon S3."""

from __future__ import annotations

import os
from pathlib import Path


class ObjectStorage:
    """Optional MinIO storage; disabled when MINIO_ENDPOINT is unset."""

    def __init__(self) -> None:
        self.endpoint = os.environ.get("MINIO_ENDPOINT", "").strip()
        self.enabled = bool(self.endpoint)
        self.raw_bucket = os.environ.get("MINIO_RAW_BUCKET", "cv-raw")
        self.anonymized_bucket = os.environ.get("MINIO_ANONYMIZED_BUCKET", "cv-anonymized")
        self._client = None

    def _client_or_none(self):
        if not self.enabled:
            return None
        if self._client is None:
            import boto3
            from botocore.client import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint,
                aws_access_key_id=os.environ.get("MINIO_ROOT_USER"),
                aws_secret_access_key=os.environ.get("MINIO_ROOT_PASSWORD"),
                region_name=os.environ.get("AWS_REGION", "us-east-1"),
                config=Config(signature_version="s3v4"),
            )
            for bucket in (self.raw_bucket, self.anonymized_bucket):
                try:
                    self._client.head_bucket(Bucket=bucket)
                except Exception:
                    self._client.create_bucket(Bucket=bucket)
        return self._client

    def put_file(self, bucket: str, key: str, path: Path) -> None:
        client = self._client_or_none()
        if client:
            client.upload_file(str(path), bucket, key)

    def download_file(self, bucket: str, key: str, path: Path) -> bool:
        client = self._client_or_none()
        if not client:
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            client.download_file(bucket, key, str(path))
        except Exception:
            return False
        return True

    def delete(self, bucket: str, key: str) -> None:
        client = self._client_or_none()
        if client:
            client.delete_object(Bucket=bucket, Key=key)

    @staticmethod
    def raw_key(job_id: str, file_id: str, extension: str) -> str:
        return f"jobs/{job_id}/raw/{file_id}{extension}"

    @staticmethod
    def anonymized_key(job_id: str, file_id: str) -> str:
        return f"jobs/{job_id}/anonymized/{file_id}.pdf"

    @staticmethod
    def mapping_key(job_id: str) -> str:
        return f"jobs/{job_id}/anonymized/anonymize-mapping.csv"
