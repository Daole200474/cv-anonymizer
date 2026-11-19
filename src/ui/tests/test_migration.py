import sqlite3
from pathlib import Path

import pytest

from src.ui.migration import MigrationError, build_plan, migrate_rows


class FakeStorage:
    bucket = "synthetic-private-bucket"

    def __init__(self):
        self.objects = {}

    def exists(self, stored_ref):
        return stored_ref in self.objects

    def store_file(self, path: Path, key: str):
        self.objects[f"s3://{self.bucket}/{key}"] = Path(path).read_bytes()

    def delete(self, stored_ref):
        self.objects.pop(stored_ref, None)


class FailingJobsDestination:
    """Fail one write without exposing a driver error through migration output."""

    def __init__(self, connection):
        self.connection = connection

    def execute(self, query, parameters=()):
        if query.casefold().lstrip().startswith("insert into jobs"):
            raise sqlite3.OperationalError("sensitive driver detail")
        return self.connection.execute(query, parameters)

    def commit(self):
        return self.connection.commit()


def _connection(path):
    return sqlite3.connect(path)


def _schema(connection):
    connection.executescript(
        """
        create table recruiters (id text primary key, username text, password_hash text);
        create table jobs (id text primary key, recruiter_id text, title text);
        create table submissions (
            id text primary key, job_id text, filename text, path text,
            anonymized_path text, extracted_path text, extracted_json text, status text
        );
        """
    )
    connection.commit()


def test_migration_preflight_and_copy_preserve_source_and_upload_artifacts(tmp_path):
    source_path = tmp_path / "source.sqlite3"
    destination_path = tmp_path / "destination.sqlite3"
    raw_path = tmp_path / "synthetic.pdf"
    anon_path = tmp_path / "synthetic-anonymized.pdf"
    raw_path.write_bytes(b"synthetic raw PDF")
    anon_path.write_bytes(b"synthetic anonymized PDF")
    source = _connection(source_path)
    destination = _connection(destination_path)
    _schema(source)
    _schema(destination)
    source.execute("insert into recruiters values ('r1', 'synthetic', 'hash')")
    source.execute("insert into jobs values ('j1', 'r1', 'Synthetic role')")
    source.execute(
        "insert into submissions values (?, ?, ?, ?, ?, ?, ?, ?)",
        ("s1", "j1", raw_path.name, str(raw_path), str(anon_path), "", '{"skills": []}', "DONE"),
    )
    source.commit()

    plan = build_plan(
        source,
        destination,
        bucket="synthetic-private-bucket",
        source_data_root=None,
        allow_missing_raw=False,
    )
    assert plan.source_counts["submissions"] == 1
    assert plan.generated_extraction_count == 1
    assert source.execute("select path from submissions where id='s1'").fetchone()[0] == str(raw_path)

    storage = FakeStorage()
    copied = migrate_rows(source, destination, storage, plan)

    assert copied["submissions"] == 1
    row = destination.execute("select path, anonymized_path, extracted_path from submissions").fetchone()
    assert row[0].startswith("s3://synthetic-private-bucket/")
    assert storage.objects[row[0]] == b"synthetic raw PDF"
    assert storage.objects[row[1]] == b"synthetic anonymized PDF"
    assert storage.objects[row[2]] == b'{"skills": []}'
    assert source.execute("select path from submissions where id='s1'").fetchone()[0] == str(raw_path)

    source.close()
    destination.close()


def test_migration_preflight_refuses_nonempty_destination(tmp_path):
    source = _connection(tmp_path / "source.sqlite3")
    destination = _connection(tmp_path / "destination.sqlite3")
    _schema(source)
    _schema(destination)
    source.execute("insert into recruiters values ('r1', 'synthetic', 'hash')")
    destination.execute("insert into recruiters values ('r2', 'existing', 'hash')")
    source.commit()
    destination.commit()

    with pytest.raises(MigrationError, match="DESTINATION_NOT_EMPTY"):
        build_plan(
            source,
            destination,
            bucket="synthetic-private-bucket",
            source_data_root=None,
            allow_missing_raw=False,
        )

    source.close()
    destination.close()


def test_missing_raw_artifact_requires_explicit_opt_in(tmp_path):
    source = _connection(tmp_path / "source.sqlite3")
    destination = _connection(tmp_path / "destination.sqlite3")
    _schema(source)
    _schema(destination)
    source.execute("insert into jobs values ('j1', 'r1', 'Synthetic role')")
    source.execute(
        "insert into submissions values (?, ?, ?, ?, ?, ?, ?, ?)",
        ("s1", "j1", "missing.pdf", str(tmp_path / "missing.pdf"), "", "", None, "DONE"),
    )
    source.commit()

    with pytest.raises(MigrationError, match="RAW_ARTIFACTS_MISSING"):
        build_plan(
            source,
            destination,
            bucket="synthetic-private-bucket",
            source_data_root=None,
            allow_missing_raw=False,
        )

    plan = build_plan(
        source,
        destination,
        bucket="synthetic-private-bucket",
        source_data_root=None,
        allow_missing_raw=True,
    )
    assert plan.missing_raw_count == 1
    source.close()
    destination.close()


def test_migration_write_failure_reports_only_safe_table_and_error_type(tmp_path):
    source = _connection(tmp_path / "source.sqlite3")
    destination = _connection(tmp_path / "destination.sqlite3")
    _schema(source)
    _schema(destination)
    source.execute("insert into recruiters values ('r1', 'synthetic', 'hash')")
    source.execute("insert into jobs values ('j1', 'r1', 'Synthetic role')")
    source.commit()

    plan = build_plan(
        source,
        destination,
        bucket="synthetic-private-bucket",
        source_data_root=None,
        allow_missing_raw=False,
    )

    with pytest.raises(MigrationError, match=r"MIGRATION_WRITE_FAILED:jobs:OperationalError") as error:
        migrate_rows(source, FailingJobsDestination(destination), FakeStorage(), plan)

    assert "sensitive driver detail" not in str(error.value)
    source.close()
    destination.close()
