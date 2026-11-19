from pathlib import Path

import pytest

from src.ui.file_storage import FileStorage


class FakeS3:
    def __init__(self):
        self.objects = {}

    def put_object(self, *, Bucket, Key, Body, ServerSideEncryption):
        assert ServerSideEncryption == "AES256"
        self.objects[(Bucket, Key)] = Body

    def download_file(self, bucket, key, destination):
        Path(destination).write_bytes(self.objects[(bucket, key)])

    def get_object(self, *, Bucket, Key):
        from io import BytesIO

        return {"Body": BytesIO(self.objects[(Bucket, Key)])}

    def head_object(self, *, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise FileNotFoundError

    def delete_object(self, *, Bucket, Key):
        self.objects.pop((Bucket, Key), None)


def test_filesystem_storage_writes_local_file(tmp_path, monkeypatch):
    monkeypatch.setenv("OBJECT_STORAGE_BACKEND", "filesystem")
    storage = FileStorage()
    destination = tmp_path / "uploads" / "sample.pdf"

    result = storage.store_bytes(b"synthetic", "unused/key", destination)

    assert result == str(destination)
    assert destination.read_bytes() == b"synthetic"


def test_s3_storage_keeps_objects_private_and_validates_bucket(tmp_path, monkeypatch):
    monkeypatch.setenv("OBJECT_STORAGE_BACKEND", "s3")
    monkeypatch.setenv("S3_BUCKET", "synthetic-private-bucket")
    storage = FileStorage()
    client = FakeS3()
    storage._client = client
    local_path = tmp_path / "candidate.pdf"

    stored_ref = storage.store_bytes(
        b"synthetic-cv", "jobs/job-1/submissions/submission-1/raw.pdf", local_path
    )
    restored_path = storage.materialize(stored_ref, tmp_path / "restored.pdf")

    assert stored_ref == "s3://synthetic-private-bucket/jobs/job-1/submissions/submission-1/raw.pdf"
    assert storage.read_bytes(stored_ref) == b"synthetic-cv"
    assert restored_path.read_bytes() == b"synthetic-cv"
    assert storage.exists(stored_ref)
    with pytest.raises(ValueError, match="outside the configured private bucket"):
        storage.read_bytes("s3://public-other-bucket/candidate.pdf")
