"""Private file storage for CV submissions and derived artifacts.

Local mode keeps the existing runtime-folder workflow. S3 mode stores objects
in a private AWS bucket and uses short-lived local files only while processing.
"""

from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import urlparse


class FileStorage:
    def __init__(self) -> None:
        self.backend = os.getenv("OBJECT_STORAGE_BACKEND", "filesystem").strip().casefold()
        if self.backend not in {"filesystem", "s3"}:
            raise ValueError("Recruiter UI OBJECT_STORAGE_BACKEND must be filesystem or s3")
        self.bucket = os.getenv("S3_BUCKET", "").strip()
        if self.backend == "s3" and not self.bucket:
            raise RuntimeError("S3_BUCKET is required when OBJECT_STORAGE_BACKEND=s3")
        self.region = os.getenv("AWS_REGION", "ap-southeast-2")
        self._client = None

    @property
    def remote(self) -> bool:
        return self.backend == "s3"

    def _s3(self):
        if self._client is None:
            import boto3

            self._client = boto3.client("s3", region_name=self.region)
        return self._client

    def store_bytes(self, data: bytes, key: str, local_path: Path) -> str:
        if not self.remote:
            local_path.parent.mkdir(parents=True, exist_ok=True)
            local_path.write_bytes(data)
            return str(local_path)
        self._s3().put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ServerSideEncryption="AES256",
        )
        return f"s3://{self.bucket}/{key}"

    def store_file(self, path: Path, key: str) -> str:
        if not self.remote:
            return str(path)
        self._s3().upload_file(
            str(path),
            self.bucket,
            key,
            ExtraArgs={"ServerSideEncryption": "AES256"},
        )
        return f"s3://{self.bucket}/{key}"

    def materialize(self, stored_path: str, destination: Path) -> Path:
        """Return a local file for processing; S3 downloads go to a temp path."""
        parsed = urlparse(stored_path)
        if parsed.scheme != "s3":
            path = Path(stored_path)
            if not path.is_file():
                raise FileNotFoundError("STORED_FILE_MISSING")
            return path
        self._validate_s3_uri(parsed.netloc)
        destination.parent.mkdir(parents=True, exist_ok=True)
        self._s3().download_file(parsed.netloc, parsed.path.lstrip("/"), str(destination))
        return destination

    def read_bytes(self, stored_path: str) -> bytes:
        parsed = urlparse(stored_path)
        if parsed.scheme == "s3":
            self._validate_s3_uri(parsed.netloc)
            response = self._s3().get_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
            return response["Body"].read()
        return Path(stored_path).read_bytes()

    def exists(self, stored_path: str | None) -> bool:
        if not stored_path:
            return False
        parsed = urlparse(stored_path)
        if parsed.scheme != "s3":
            return Path(stored_path).is_file()
        try:
            self._validate_s3_uri(parsed.netloc)
            self._s3().head_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
        except Exception:
            return False
        return True

    def delete(self, stored_path: str | None) -> None:
        if not stored_path:
            return
        parsed = urlparse(stored_path)
        if parsed.scheme == "s3":
            self._validate_s3_uri(parsed.netloc)
            self._s3().delete_object(Bucket=parsed.netloc, Key=parsed.path.lstrip("/"))
        else:
            Path(stored_path).unlink(missing_ok=True)

    def _validate_s3_uri(self, bucket: str) -> None:
        if not self.remote or bucket != self.bucket:
            raise ValueError("Stored object is outside the configured private bucket")

