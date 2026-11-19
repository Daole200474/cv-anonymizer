"""One-way migration helpers for moving the recruiter UI from SQLite to PG/S3."""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from urllib.parse import urlparse


TABLE_ORDER = (
    "recruiters",
    "sessions",
    "jobs",
    "jd_versions",
    "submissions",
    "candidate_access_tokens",
    "audit_events",
    "field_reviews",
    "contact_reveal_audits",
)
ARTIFACT_FIELDS = ("path", "anonymized_path", "extracted_path")


class MigrationError(RuntimeError):
    """Safe migration error whose message never includes a stored CV path."""


@dataclass(frozen=True)
class ArtifactPlan:
    submission_id: str
    field: str
    stored_ref: str
    local_path: Path | None
    synthesize_json: bool = False
    missing_raw: bool = False


@dataclass(frozen=True)
class MigrationPlan:
    source_counts: dict[str, int]
    artifacts: dict[tuple[str, str], ArtifactPlan]
    missing_raw_count: int
    generated_extraction_count: int


def resolve_source_file(value: str, source_data_root: Path | None) -> Path | None:
    """Resolve old absolute paths directly or relative to a copied data/private tree."""
    path = Path(value)
    if path.is_file():
        return path
    if source_data_root is None:
        return None

    windows_parts = PureWindowsPath(value).parts
    lowered_parts = [part.casefold() for part in windows_parts]
    if "private" in lowered_parts:
        index = lowered_parts.index("private")
        candidate = source_data_root.joinpath(*windows_parts[index + 1 :])
        if candidate.is_file():
            return candidate

    posix_parts = PurePosixPath(value).parts
    lowered_posix = [part.casefold() for part in posix_parts]
    if "runtime" in lowered_posix:
        index = lowered_posix.index("runtime")
        candidate = source_data_root.joinpath(*posix_parts[index + 1 :])
        if candidate.is_file():
            return candidate

    if not path.is_absolute():
        candidate = source_data_root / path
        if candidate.is_file():
            return candidate
    return None


def artifact_key(job_id: str, submission_id: str, field: str, filename: str = "") -> str:
    prefix = f"jobs/{job_id}/submissions/{submission_id}"
    if field == "path":
        suffix = Path(filename).suffix.casefold()
        if suffix not in {".pdf", ".docx"}:
            raise MigrationError("UNSUPPORTED_RAW_EXTENSION")
        return f"{prefix}/raw{suffix}"
    if field == "anonymized_path":
        return f"{prefix}/anonymized.pdf"
    if field == "extracted_path":
        return f"{prefix}/extracted.json"
    raise MigrationError("UNKNOWN_ARTIFACT_FIELD")


def _s3_reference(value: str, bucket: str) -> str | None:
    parsed = urlparse(value)
    if parsed.scheme != "s3":
        return None
    if parsed.netloc != bucket or not parsed.path.lstrip("/"):
        raise MigrationError("SOURCE_S3_BUCKET_MISMATCH")
    return value


def build_plan(
    source: sqlite3.Connection,
    destination,
    *,
    bucket: str,
    source_data_root: Path | None,
    allow_missing_raw: bool,
) -> MigrationPlan:
    """Validate an empty destination and preflight every file without uploading."""
    source_tables = {
        row[0]
        for row in source.execute("select name from sqlite_master where type='table'").fetchall()
    }
    source_counts: dict[str, int] = {}
    table_columns: dict[str, list[str]] = {}
    for table in TABLE_ORDER:
        if table not in source_tables:
            continue
        source_columns = [row[1] for row in source.execute(f"pragma table_info({table})").fetchall()]
        destination_columns = {row[1] for row in destination.execute(f"pragma table_info({table})").fetchall()}
        if not destination_columns:
            raise MigrationError("DESTINATION_SCHEMA_MISSING")
        common_columns = [column for column in source_columns if column in destination_columns]
        if not common_columns:
            raise MigrationError("NO_COMPATIBLE_COLUMNS")
        table_columns[table] = common_columns
        source_counts[table] = source.execute(f"select count(*) from {table}").fetchone()[0]
        if destination.execute(f"select count(*) from {table}").fetchone()[0]:
            raise MigrationError("DESTINATION_NOT_EMPTY")

    if "submissions" not in table_columns:
        raise MigrationError("SOURCE_SUBMISSIONS_TABLE_MISSING")

    artifacts: dict[tuple[str, str], ArtifactPlan] = {}
    missing_raw_count = 0
    generated_extraction_count = 0
    submission_columns = table_columns["submissions"]
    if "id" not in submission_columns or "job_id" not in submission_columns:
        raise MigrationError("SOURCE_SUBMISSION_COLUMNS_MISSING")

    all_source_columns = {row[1] for row in source.execute("pragma table_info(submissions)").fetchall()}
    all_destination_columns = {
        row[1] for row in destination.execute("pragma table_info(submissions)").fetchall()
    }
    query_columns = [column for column in submission_columns if column in ARTIFACT_FIELDS]
    if (
        "extracted_path" not in query_columns
        and "extracted_path" in all_destination_columns
        and "extracted_json" in all_source_columns
    ):
        query_columns.append("extracted_path")
    supplemental = [
        column
        for column in ("id", "job_id", "filename", "extracted_json")
        if column in all_source_columns and column not in query_columns
    ]
    if not {"id", "job_id"}.issubset(set(query_columns + supplemental)):
        raise MigrationError("SOURCE_SUBMISSION_COLUMNS_MISSING")
    select_columns = list(
        dict.fromkeys(column for column in [*query_columns, *supplemental] if column in all_source_columns)
    )
    rows = source.execute(f"select {','.join(select_columns)} from submissions").fetchall()
    for row in rows:
        record = dict(zip(select_columns, row))
        record.setdefault("extracted_path", None)
        submission_id = str(record["id"])
        job_id = str(record["job_id"])
        for field in query_columns:
            value = record.get(field)
            if not value:
                if field == "extracted_path" and record.get("extracted_json"):
                    key = artifact_key(job_id, submission_id, field)
                    artifacts[(submission_id, field)] = ArtifactPlan(
                        submission_id,
                        field,
                        f"s3://{bucket}/{key}",
                        None,
                        synthesize_json=True,
                    )
                    generated_extraction_count += 1
                continue
            value = str(value)
            already_in_bucket = _s3_reference(value, bucket)
            if already_in_bucket:
                artifacts[(submission_id, field)] = ArtifactPlan(
                    submission_id, field, already_in_bucket, None
                )
                continue
            key = artifact_key(job_id, submission_id, field, str(record.get("filename") or value))
            local_path = resolve_source_file(value, source_data_root)
            synthesize_json = field == "extracted_path" and local_path is None and bool(record.get("extracted_json"))
            missing_raw = field == "path" and local_path is None
            if missing_raw:
                missing_raw_count += 1
                if not allow_missing_raw:
                    raise MigrationError("RAW_ARTIFACTS_MISSING; use allow-missing-raw only after review")
            elif local_path is None and not synthesize_json:
                raise MigrationError("REFERENCED_ARTIFACT_MISSING")
            if synthesize_json:
                generated_extraction_count += 1
            artifacts[(submission_id, field)] = ArtifactPlan(
                submission_id,
                field,
                f"s3://{bucket}/{key}",
                local_path,
                synthesize_json=synthesize_json,
                missing_raw=missing_raw,
            )

    return MigrationPlan(source_counts, artifacts, missing_raw_count, generated_extraction_count)


def migrate_rows(
    source: sqlite3.Connection,
    destination,
    storage,
    plan: MigrationPlan,
) -> dict[str, int]:
    """Copy records and referenced artifacts; rollback rows and new objects on failure."""
    uploaded_refs: list[str] = []
    copied_counts: dict[str, int] = {}
    current_table = "initialization"
    import tempfile

    try:
        with tempfile.TemporaryDirectory(prefix="cv-migration-") as temp_dir:
            temp_root = Path(temp_dir)
            for table in TABLE_ORDER:
                current_table = table
                expected_count = plan.source_counts.get(table)
                if expected_count is None:
                    continue
                source_columns = [row[1] for row in source.execute(f"pragma table_info({table})").fetchall()]
                destination_columns = {row[1] for row in destination.execute(f"pragma table_info({table})").fetchall()}
                columns = [column for column in source_columns if column in destination_columns]
                if (
                    table == "submissions"
                    and "extracted_path" not in columns
                    and "extracted_path" in destination_columns
                    and "extracted_json" in source_columns
                ):
                    columns.append("extracted_path")
                rows = source.execute(f"select {','.join(columns)} from {table}").fetchall()
                placeholder_sql = ",".join("?" for _ in columns)
                insert_sql = f"insert into {table} ({','.join(columns)}) values ({placeholder_sql})"
                copied = 0
                for raw_row in rows:
                    record = dict(zip(columns, raw_row))
                    if table == "submissions":
                        submission_id = str(record["id"])
                        for field in ARTIFACT_FIELDS:
                            item = plan.artifacts.get((submission_id, field))
                            if item is None:
                                continue
                            if item.missing_raw:
                                record[field] = item.stored_ref
                                continue
                            if item.local_path is None and not item.synthesize_json:
                                if not storage.exists(item.stored_ref):
                                    raise MigrationError("SOURCE_S3_ARTIFACT_MISSING")
                            else:
                                if storage.exists(item.stored_ref):
                                    raise MigrationError("DESTINATION_OBJECT_ALREADY_EXISTS")
                                upload_path = item.local_path
                                if item.synthesize_json:
                                    upload_path = temp_root / f"{submission_id}-extracted.json"
                                    upload_path.write_text(
                                        str(record.get("extracted_json") or "{}"), encoding="utf-8"
                                    )
                                if upload_path is None:
                                    raise MigrationError("ARTIFACT_SOURCE_MISSING")
                                uploaded_refs.append(item.stored_ref)
                                storage.store_file(upload_path, item.stored_ref.removeprefix(f"s3://{storage.bucket}/"))
                            record[field] = item.stored_ref
                    destination.execute(insert_sql, tuple(record[column] for column in columns))
                    copied += 1
                copied_counts[table] = copied
                if copied != expected_count:
                    raise MigrationError("ROW_COUNT_MISMATCH")
        destination.commit()
        return copied_counts
    except Exception as exc:
        try:
            destination.execute("ROLLBACK")
        except Exception:
            pass
        for stored_ref in uploaded_refs:
            try:
                storage.delete(stored_ref)
            except Exception:
                pass
        if isinstance(exc, MigrationError):
            raise
        sqlstate = getattr(exc, "sqlstate", None)
        state_suffix = f":{sqlstate}" if isinstance(sqlstate, str) and sqlstate else ""
        error_name = type(exc).__name__
        raise MigrationError(
            f"MIGRATION_WRITE_FAILED:{current_table}:{error_name}{state_suffix}"
        ) from exc
