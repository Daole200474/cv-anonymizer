"""FastAPI wrapper for the local anonymization core.

The API deliberately keeps the storage implementation local and filesystem based for
the first boss-test milestone.  The directory layout mirrors the future MinIO
 buckets, so the worker can be moved behind an object-storage adapter later without
 changing the HTTP contract.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import multiprocessing
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import time
import threading
from typing import Any
from uuid import UUID, uuid4
import zipfile

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.background import BackgroundTask

from .intake import DocxConversionError, IntakeError, convert_docx_to_pdf, inspect_file
from .pipeline import create_anonymized_pdf
from .policy import Policy, load_policy
from .redaction import PdfRedactionError
from .storage import ObjectStorage


MAX_FILES_PER_JOB = 1000
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_BATCH_BYTES = 1024 * 1024 * 1024
SUPPORTED_EXTENSIONS = frozenset({".pdf", ".docx"})
SUPPORTED_ATTACHMENT_EXTENSIONS = frozenset({".pdf", ".docx", ".txt", ".md", ".xlsx", ".csv"})
PUBLIC_STATUSES = frozenset({"QUEUED", "PROCESSING", "DONE", "REVIEW_REQUIRED", "FAILED", "DELETED"})


class FileResponseModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    status: str
    output_name: str | None = None
    reason: str | None = None
    score_attachment_count: int = 0
    is_cached: bool = False


class AttachmentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    attachment_id: UUID
    extension: str


class JobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    status: str
    created_at: datetime
    policy: dict[str, bool]
    files: list[FileResponseModel]
    job_title: str | None = None
    jd: AttachmentResponse | None = None
    job_score_files: list[AttachmentResponse] = Field(default_factory=list)


class FileListResponse(BaseModel):
    job_id: UUID
    files: list[FileResponseModel]


class StorageFileResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    extension: str
    status: str
    original_name: str | None = None
    output_name: str | None = None
    reason: str | None = None
    push_status: str | None = None
    duplicate_group: str | None = None
    duplicate_count: int = 0
    is_duplicate: bool = False
    duplicate_of: UUID | None = None
    raw_available: bool
    anonymized_available: bool
    score_attachment_count: int = 0
    is_cached: bool = False
    cached_from_job: UUID | None = None


class StorageJobResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    job_id: UUID
    status: str
    created_at: datetime
    files: list[StorageFileResponse]
    job_title: str | None = None
    jd_available: bool = False
    job_score_file_count: int = 0
    is_pushing: bool = False
    push_progress: int = 0
    push_status_text: str | None = None
    push_total: int = 0
    push_done: int = 0
    push_failed: int = 0


class StorageJobListResponse(BaseModel):
    jobs: list[StorageJobResponse]


class CrossJobDuplicateItem(BaseModel):
    job_id: UUID
    job_title: str | None = None
    file_id: UUID
    filename: str | None = None
    output_name: str | None = None
    created_at: str | None = None
    push_status: str | None = None
    raw_available: bool = False
    anonymized_available: bool = False
    sha256: str


class CrossJobDuplicateGroup(BaseModel):
    group_id: str
    sha256: str
    file_count: int
    job_count: int
    is_cross_job: bool
    files: list[CrossJobDuplicateItem]


class CrossJobDuplicatesResponse(BaseModel):
    total_groups: int
    total_duplicates: int
    cross_job_groups_count: int
    groups: list[CrossJobDuplicateGroup]


class DownloadSelection(BaseModel):
    file_ids: list[UUID] = Field(default_factory=list)


class PushJobRequest(BaseModel):
    job_id: UUID
    actor: str | None = None
    file_ids: list[UUID] | None = None
    background: bool = False


class PushFileResult(BaseModel):
    filename: str
    status: str
    sha256: str | None = None
    error: str | None = None


class PushJobResponse(BaseModel):
    job_id: UUID
    results: list[PushFileResult]


def _runtime_root() -> Path:
    configured = os.environ.get("CV_ANONYMIZER_RUNTIME_DIR")
    if configured:
        return Path(configured).expanduser().resolve()
    return Path(__file__).resolve().parents[3] / "data" / "private"


def _policy_payload(policy: Policy) -> dict[str, bool]:
    return {
        "redact_school": policy.redact_school,
        "redact_company": policy.redact_company,
        "redact_dob": policy.redact_dob,
        "redact_gender": policy.redact_gender,
    }


def _public_status(record: dict[str, Any]) -> str:
    status = str(record.get("status", "FAILED"))
    return status if status in PUBLIC_STATUSES else "FAILED"


class JobStore:
    """Small persistent job store for one API process.

    Only UUIDs, statuses and policy flags are persisted.  Original filenames and
    source text never enter the metadata file or application logs.
    """

    def __init__(self, root: Path | None = None) -> None:
        runtime_root = _runtime_root()
        service_root = runtime_root / "services" / "api"
        legacy_root = runtime_root / "api"
        default_root = legacy_root if legacy_root.is_dir() and not service_root.exists() else service_root
        self.root = (root or default_root).resolve()
        self.jobs_dir = self.root / "jobs"
        self.raw_dir = self.root / "raw"
        self.output_dir = self.root / "anonymized"
        self.mapping_dir = self.root / "mappings"
        self.attachments_dir = self.root / "attachments"
        self.storage = ObjectStorage()
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.mapping_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._push_status: dict[UUID, dict[str, Any]] = {}

    def get_push_status(self, job_id: UUID) -> dict[str, Any]:
        with self._lock:
            return dict(self._push_status.get(job_id) or {
                "is_pushing": False,
                "progress": 0,
                "status_text": None,
                "total": 0,
                "current": 0,
                "failed": 0,
                "done": 0,
            })

    def start_push_job_background(
        self,
        job_id: UUID,
        actor: str | None = None,
        file_ids: list[UUID] | None = None,
    ) -> None:
        with self._lock:
            st = self._push_status.get(job_id)
            if st and st.get("is_pushing"):
                return
            self._push_status[job_id] = {
                "is_pushing": True,
                "progress": 0,
                "status_text": "Đang chuẩn bị đẩy lên AWS...",
                "total": 0,
                "current": 0,
                "failed": 0,
                "done": 0,
            }
        thread = threading.Thread(
            target=self.push_job,
            args=(job_id, actor, file_ids),
            daemon=True,
        )
        thread.start()

    def _metadata_path(self, job_id: UUID) -> Path:
        return self.jobs_dir / f"{job_id}.json"

    def _job_dir(self, job_id: UUID) -> Path:
        return self.raw_dir / str(job_id)

    def _load(self, job_id: UUID) -> dict[str, Any]:
        path = self._metadata_path(job_id)
        for attempt in range(10):
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                if attempt < 9:
                    time.sleep(0.05)
                    continue
                raise HTTPException(status_code=404, detail="Không tìm thấy job.") from None

    def _save(self, record: dict[str, Any]) -> None:
        target = self._metadata_path(UUID(record["job_id"]))
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        for attempt in range(10):
            try:
                temporary.replace(target)
                break
            except (PermissionError, OSError):
                if attempt == 9:
                    raise
                time.sleep(0.05)

    def create_job(
        self,
        policy: Policy,
        files: list[dict[str, Any]],
        job_id: UUID | None = None,
        *,
        job_title: str | None = None,
        attachments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        job_id = job_id or uuid4()
        record = {
            "job_id": str(job_id),
            "status": "QUEUED",
            "created_at": datetime.now(timezone.utc).isoformat(),
            "policy": _policy_payload(policy),
            "files": files,
            "job_title": job_title or None,
            "attachments": attachments or {"jd": None, "job_scores": [], "candidate_scores": {}},
        }
        with self._lock:
            self._save(record)
        return record

    def attachment_root(self, job_id: UUID) -> Path:
        return self.attachments_dir / str(job_id)

    def attachment_path(self, job_id: UUID, attachment: dict[str, Any]) -> Path:
        attachment_id = str(attachment.get("attachment_id", ""))
        extension = str(attachment.get("extension", ""))
        if not re.fullmatch(r"[0-9a-f-]{36}", attachment_id) or extension not in SUPPORTED_ATTACHMENT_EXTENSIONS:
            raise HTTPException(status_code=404, detail="KhÃ´ng tÃ¬m tháº¥y file Ä‘Ã­nh kÃ¨m.")
        scope = str(attachment.get("scope", ""))
        if scope == "jd":
            path = self.attachment_root(job_id) / "jd" / f"{attachment_id}{extension}"
        elif scope == "job_score":
            path = self.attachment_root(job_id) / "job-scores" / f"{attachment_id}{extension}"
        elif scope == "candidate_score":
            candidate_id = str(attachment.get("candidate_file_id", ""))
            path = self.attachment_root(job_id) / "candidate-scores" / candidate_id / f"{attachment_id}{extension}"
        else:
            raise HTTPException(status_code=404, detail="KhÃ´ng tÃ¬m tháº¥y file Ä‘Ã­nh kÃ¨m.")
        return path

    def enqueue(self, job_id: UUID) -> None:
        # A separate process keeps PDF/OCR native libraries isolated from the API
        # process and leaves the HTTP request responsive on the small test server.
        worker = multiprocessing.get_context("spawn").Process(
            target=_run_job_process,
            args=(str(self.root), str(job_id)),
            daemon=True,
        )
        worker.start()

    def get(self, job_id: UUID) -> dict[str, Any]:
        with self._lock:
            return self._load(job_id)

    def list_records(self) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        with self._lock:
            for path in sorted(self.jobs_dir.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
                try:
                    records.append(json.loads(path.read_text(encoding="utf-8")))
                except (OSError, ValueError):
                    continue
        return records

    def _file_record(self, job_id: UUID, file_id: UUID) -> tuple[dict[str, Any], dict[str, Any]]:
        record = self.get(job_id)
        for item in record.get("files", []):
            if item.get("file_id") == str(file_id):
                return record, item
        raise HTTPException(status_code=404, detail="Không tìm thấy file trong job.")

    def raw_path(self, job_id: UUID, file_id: UUID) -> Path:
        _record, item = self._file_record(job_id, file_id)
        if item.get("raw_deleted"):
            raise HTTPException(status_code=404, detail="Không tìm thấy CV gốc.")
        path = self._job_dir(job_id) / f"{file_id}{item.get('extension', '')}"
        if not path.is_file():
            raise HTTPException(status_code=404, detail="Không tìm thấy CV gốc.")
        return path

    def _rewrite_mapping(self, job_id: UUID, removed_file_id: UUID | None = None) -> None:
        mapping = self.mapping_path(job_id)
        if not mapping.is_file():
            return
        if removed_file_id is None:
            mapping.unlink(missing_ok=True)
        else:
            import csv

            kept: list[list[str]] = []
            with mapping.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.reader(handle):
                    if not row or row[0] == "anonymized_file":
                        if row:
                            kept.append(row)
                        continue
                    if row[0] != f"{removed_file_id}.pdf":
                        kept.append(row)
            if len(kept) <= 1:
                mapping.unlink(missing_ok=True)
            else:
                with mapping.open("w", encoding="utf-8", newline="") as handle:
                    csv.writer(handle, lineterminator="\n").writerows(kept)
        self.storage.delete(self.storage.anonymized_bucket, self.storage.mapping_key(str(job_id)))
        if mapping.is_file():
            self.storage.put_file(self.storage.anonymized_bucket, self.storage.mapping_key(str(job_id)), mapping)

    def delete_raw_file(self, job_id: UUID, file_id: UUID) -> None:
        record, item = self._file_record(job_id, file_id)
        if record.get("status") in {"QUEUED", "PROCESSING"}:
            raise HTTPException(status_code=409, detail="Job đang xử lý, chưa thể xóa CV gốc.")
        path = self._job_dir(job_id) / f"{file_id}{item.get('extension', '')}"
        path.unlink(missing_ok=True)
        self.storage.delete(self.storage.raw_bucket, self.storage.raw_key(str(job_id), str(file_id), item.get("extension", "")))
        self._rewrite_mapping(job_id, file_id)
        item["raw_deleted"] = True
        self._save(record)

    def delete_raw(self, job_id: UUID) -> None:
        record = self.get(job_id)
        if record.get("status") in {"QUEUED", "PROCESSING"}:
            raise HTTPException(status_code=409, detail="Job đang xử lý, chưa thể xóa CV gốc.")
        for item in record.get("files", []):
            file_id = item["file_id"]
            path = self._job_dir(job_id) / f"{file_id}{item.get('extension', '')}"
            path.unlink(missing_ok=True)
            self.storage.delete(self.storage.raw_bucket, self.storage.raw_key(str(job_id), file_id, item.get("extension", "")))
            item["raw_deleted"] = True
        self._rewrite_mapping(job_id)
        self._save(record)

    def delete_anonymized_file(self, job_id: UUID, file_id: UUID) -> None:
        record, item = self._file_record(job_id, file_id)
        path = self.output_dir / str(job_id) / f"{file_id}.pdf"
        path.unlink(missing_ok=True)
        self.storage.delete(self.storage.anonymized_bucket, self.storage.anonymized_key(str(job_id), str(file_id)))
        self._rewrite_mapping(job_id, file_id)
        (self.output_dir / f"{job_id}.zip").unlink(missing_ok=True)
        item["output_deleted"] = True
        item["output_name"] = None
        if item.get("status") == "DONE":
            item["status"] = "DELETED"
        self._save(record)

    def delete_anonymized(self, job_id: UUID) -> None:
        record = self.get(job_id)
        for item in record.get("files", []):
            file_id = item["file_id"]
            (self.output_dir / str(job_id) / f"{file_id}.pdf").unlink(missing_ok=True)
            self.storage.delete(self.storage.anonymized_bucket, self.storage.anonymized_key(str(job_id), file_id))
            item["output_deleted"] = True
            item["output_name"] = None
            if item.get("status") == "DONE":
                item["status"] = "DELETED"
        self._rewrite_mapping(job_id)
        (self.output_dir / f"{job_id}.zip").unlink(missing_ok=True)
        self._save(record)

    def delete(self, job_id: UUID) -> None:
        with self._lock:
            record = self._load(job_id)
            for path in (self._job_dir(job_id), self.output_dir / str(job_id)):
                if path.exists():
                    shutil.rmtree(path)
            shutil.rmtree(self.attachment_root(job_id), ignore_errors=True)
            self.mapping_path(job_id).unlink(missing_ok=True)
            for item in record.get("files", []):
                self.storage.delete(
                    self.storage.raw_bucket,
                    self.storage.raw_key(str(job_id), item["file_id"], item.get("extension", "")),
                )
                self.storage.delete(
                    self.storage.anonymized_bucket,
                    self.storage.anonymized_key(str(job_id), item["file_id"]),
                )
            self.storage.delete(
                self.storage.anonymized_bucket,
                self.storage.mapping_key(str(job_id)),
            )
            (self.output_dir / f"{job_id}.zip").unlink(missing_ok=True)
            self._metadata_path(job_id).unlink(missing_ok=True)

    def find_cached_anonymized(
        self,
        raw_sha256: str,
        policy: Policy,
        exclude_job_id: UUID | None = None,
    ) -> tuple[UUID, UUID, Path, str] | None:
        if not raw_sha256:
            return None
        policy_keys = ("redact_school", "redact_company", "redact_dob", "redact_gender")
        target_policy = {k: getattr(policy, k, None) for k in policy_keys}
        with self._lock:
            for record in self.list_records():
                rec_job_id_str = record.get("job_id")
                if not rec_job_id_str:
                    continue
                try:
                    rec_job_id = UUID(rec_job_id_str)
                except ValueError:
                    continue
                if exclude_job_id and rec_job_id == exclude_job_id:
                    continue
                rec_policy = record.get("policy") or {}
                if any(rec_policy.get(k) != target_policy.get(k) for k in policy_keys):
                    continue
                for item in record.get("files", []):
                    if item.get("status") != "DONE" or item.get("output_deleted", False):
                        continue
                    item_raw_sha = item.get("raw_sha256")
                    if not item_raw_sha:
                        raw_f = self._job_dir(rec_job_id) / f"{item['file_id']}{item.get('extension', '')}"
                        if raw_f.is_file():
                            try:
                                item_raw_sha = self._sha256(raw_f)
                                item["raw_sha256"] = item_raw_sha
                            except Exception:
                                pass
                    if item_raw_sha == raw_sha256:
                        out_file_id_str = item.get("file_id")
                        if not out_file_id_str:
                            continue
                        try:
                            out_file_id = UUID(out_file_id_str)
                        except ValueError:
                            continue
                        out_path = self.output_dir / str(rec_job_id) / f"{out_file_id}.pdf"
                        if not out_path.is_file():
                            try:
                                self.storage.download_file(
                                    self.storage.anonymized_bucket,
                                    self.storage.anonymized_key(str(rec_job_id), str(out_file_id)),
                                    out_path,
                                )
                            except Exception:
                                pass
                        if out_path.is_file() and out_path.stat().st_size > 0:
                            return (
                                rec_job_id,
                                out_file_id,
                                out_path,
                                item.get("anonymized_sha256") or "",
                            )
        return None

    def delete_job_file(self, job_id: UUID, file_id: UUID) -> None:
        try:
            self.delete_anonymized_file(job_id, file_id)
        except Exception:
            pass
        try:
            self.delete_raw_file(job_id, file_id)
        except Exception:
            pass

    def approve_file(self, job_id: UUID, file_id: UUID) -> dict[str, Any]:
        with self._lock:
            record, item = self._file_record(job_id, file_id)
            if record.get("status") in {"QUEUED", "PROCESSING"}:
                raise HTTPException(status_code=409, detail="Job đang xử lý, chưa thể duyệt.")
            policy = replace(load_policy(), **record.get("policy", {}))
            self._run_file(job_id, item, policy, manual_review_completed=True)
            statuses = {f.get("status") for f in record["files"]}
            if statuses == {"DONE"}:
                record["status"] = "DONE"
            elif "REVIEW_REQUIRED" in statuses:
                record["status"] = "REVIEW_REQUIRED"
            elif any(s == "DONE" for s in statuses):
                record["status"] = "DONE"
            else:
                record["status"] = "FAILED"
            self._save(record)
            return item

    def list_cross_job_duplicates(self) -> list[dict[str, Any]]:
        groups: dict[str, list[dict[str, Any]]] = {}
        with self._lock:
            for record in self.list_records():
                rec_job_id_str = record.get("job_id")
                if not rec_job_id_str or record.get("status") in {"DELETED", "FAILED"}:
                    continue
                try:
                    rec_job_id = UUID(rec_job_id_str)
                except ValueError:
                    continue
                job_title = record.get("job_title") or f"Job {rec_job_id_str[:8]}"
                created_at = record.get("created_at") or ""
                for item in record.get("files", []):
                    file_id_str = item.get("file_id")
                    if not file_id_str:
                        continue
                    try:
                        file_id = UUID(file_id_str)
                    except ValueError:
                        continue
                    raw_path = self._job_dir(rec_job_id) / f"{file_id}{item.get('extension', '')}"
                    output_path = self.output_dir / str(rec_job_id) / f"{file_id}.pdf"
                    raw_avail = raw_path.is_file() and not item.get("raw_deleted", False)
                    anon_avail = output_path.is_file() and not item.get("output_deleted", False)
                    if not raw_avail and not anon_avail:
                        continue

                    checksum = item.get("raw_sha256")
                    if not checksum and raw_avail:
                        try:
                            checksum = self._sha256(raw_path)
                            item["raw_sha256"] = checksum
                        except Exception:
                            pass
                    if not checksum:
                        checksum = item.get("anonymized_sha256")
                    if not checksum and anon_avail:
                        try:
                            checksum = self._sha256(output_path)
                            item["anonymized_sha256"] = checksum
                        except Exception:
                            pass

                    if not checksum:
                        continue

                    file_info = {
                        "job_id": rec_job_id,
                        "job_title": job_title,
                        "file_id": file_id,
                        "filename": item.get("output_name") or f"{file_id}.pdf",
                        "output_name": item.get("output_name"),
                        "created_at": created_at,
                        "push_status": item.get("push_status"),
                        "raw_available": raw_avail,
                        "anonymized_available": anon_avail,
                        "sha256": str(checksum),
                    }
                    groups.setdefault(str(checksum), []).append(file_info)

        result: list[dict[str, Any]] = []
        for checksum, files in groups.items():
            if len(files) > 1:
                jobs_in_group = {str(f["job_id"]) for f in files}
                result.append({
                    "group_id": checksum[:12],
                    "sha256": checksum,
                    "file_count": len(files),
                    "job_count": len(jobs_in_group),
                    "is_cross_job": len(jobs_in_group) > 1,
                    "files": files,
                })
        result.sort(key=lambda g: (not g["is_cross_job"], -g["file_count"]))
        return result

    def _run_job(self, job_id: UUID) -> None:
        with self._lock:
            try:
                record = self._load(job_id)
            except HTTPException:
                return
            record["status"] = "PROCESSING"
            self._save(record)

        policy = replace(load_policy(), **record["policy"])
        for file_record in record["files"]:
            if file_record["status"] == "FAILED":
                continue
            self._run_file(job_id, file_record, policy)
            with self._lock:
                self._save(record)

        with self._lock:
            statuses = {item["status"] for item in record["files"]}
            if "DONE" in statuses and statuses <= {"DONE"}:
                record["status"] = "DONE"
            elif "REVIEW_REQUIRED" in statuses:
                record["status"] = "REVIEW_REQUIRED"
            else:
                record["status"] = "FAILED"
            self._save(record)

    def _run_file(self, job_id: UUID, file_record: dict[str, Any], policy: Policy, manual_review_completed: bool = False) -> None:
        file_id = UUID(file_record["file_id"])
        source = self._job_dir(job_id) / f"{file_id}{file_record['extension']}"
        destination_dir = self.output_dir / str(job_id)
        destination = destination_dir / f"{file_id}.pdf"
        temporary_dir: Path | None = None
        try:
            destination_dir.mkdir(parents=True, exist_ok=True)
            raw_sha256 = file_record.get("raw_sha256")
            if not raw_sha256 and source.is_file():
                raw_sha256 = self._sha256(source)
                file_record["raw_sha256"] = raw_sha256

            cached = self.find_cached_anonymized(raw_sha256, policy, exclude_job_id=job_id) if raw_sha256 else None
            if cached is not None:
                cached_job_id, cached_file_id, cached_path, cached_anon_sha256 = cached
                shutil.copy2(cached_path, destination)
                self.storage.put_file(
                    self.storage.anonymized_bucket,
                    self.storage.anonymized_key(str(job_id), str(file_id)),
                    destination,
                )
                anon_sha = cached_anon_sha256 or self._sha256(destination)
                mapping_path = self.mapping_path(job_id)
                mapping_path.parent.mkdir(parents=True, exist_ok=True)
                write_header = not mapping_path.is_file() or mapping_path.stat().st_size == 0
                with mapping_path.open("a", encoding="utf-8", newline="") as handle:
                    import csv
                    writer = csv.writer(handle, lineterminator="\n")
                    if write_header:
                        writer.writerow(["anonymized_file", "original_file", "document_id", "timestamp"])
                    writer.writerow(
                        [
                            f"{file_id}.pdf",
                            file_record.get("original_name", "upload"),
                            f"cached:{cached_file_id}",
                            datetime.now(timezone.utc).isoformat(),
                        ]
                    )
                self.storage.put_file(
                    self.storage.anonymized_bucket,
                    self.storage.mapping_key(str(job_id)),
                    mapping_path,
                )
                file_record.update(
                    status="DONE",
                    output_name=f"{file_id}.pdf",
                    reason=None,
                    raw_sha256=raw_sha256,
                    anonymized_sha256=anon_sha,
                    is_cached=True,
                    cached_from_job=str(cached_job_id),
                    cached_from_file=str(cached_file_id),
                )
                return

            intake = inspect_file(source, policy, self._job_dir(job_id))
            pdf_source = source
            if intake.source_format == "docx":
                temporary_dir = self._job_dir(job_id) / "tmp"
                temporary_dir.mkdir(parents=True, exist_ok=True)
                pdf_source = temporary_dir / f"{file_id}.pdf"
                convert_docx_to_pdf(source, pdf_source)
            create_anonymized_pdf(
                pdf_source,
                destination,
                policy,
                allowed_root=pdf_source.parent,
                manual_review_completed=manual_review_completed,
            )
            self.storage.put_file(
                self.storage.anonymized_bucket,
                self.storage.anonymized_key(str(job_id), str(file_id)),
                destination,
            )
            mapping_path = self.mapping_path(job_id)
            mapping_path.parent.mkdir(parents=True, exist_ok=True)
            write_header = not mapping_path.is_file() or mapping_path.stat().st_size == 0
            with mapping_path.open("a", encoding="utf-8", newline="") as handle:
                import csv

                writer = csv.writer(handle, lineterminator="\n")
                if write_header:
                    writer.writerow(["anonymized_file", "original_file", "document_id", "timestamp"])
                writer.writerow(
                    [
                        f"{file_id}.pdf",
                        file_record.get("original_name", "upload"),
                        str(intake.document_id),
                        datetime.now(timezone.utc).isoformat(),
                    ]
                )
            self.storage.put_file(
                self.storage.anonymized_bucket,
                self.storage.mapping_key(str(job_id)),
                mapping_path,
            )
            file_record.update(
                status="DONE",
                output_name=f"{file_id}.pdf",
                reason=None,
                raw_sha256=raw_sha256 or (self._sha256(source) if source.is_file() else None),
                anonymized_sha256=self._sha256(destination),
                is_cached=False,
            )
        except (IntakeError, PdfRedactionError) as exc:
            code = exc.code if isinstance(exc, IntakeError) else str(exc)
            file_record["status"] = "REVIEW_REQUIRED" if self._needs_review(code) else "FAILED"
            file_record["reason"] = code
            destination.unlink(missing_ok=True)
        except Exception:
            file_record["status"] = "FAILED"
            file_record["reason"] = "PROCESSING_ERROR"
            destination.unlink(missing_ok=True)
        finally:
            if temporary_dir and temporary_dir.exists():
                shutil.rmtree(temporary_dir, ignore_errors=True)

    @staticmethod
    def _needs_review(code: str) -> bool:
        return any(marker in code for marker in ("REVIEW", "OCR_CONFIDENCE", "SCAN"))

    def output_path(self, job_id: UUID, file_id: UUID) -> Path:
        record = self.get(job_id)
        for item in record["files"]:
            if item["file_id"] == str(file_id) and item["status"] == "DONE":
                path = self.output_dir / str(job_id) / f"{file_id}.pdf"
                if not path.is_file():
                    self.storage.download_file(
                        self.storage.anonymized_bucket,
                        self.storage.anonymized_key(str(job_id), str(file_id)),
                        path,
                    )
                if path.is_file():
                    return path
        raise HTTPException(status_code=404, detail="Không tìm thấy file đã che.")


    def mapping_path(self, job_id: UUID) -> Path:
        return self.mapping_dir / f"{job_id}.csv"

    def push_log_path(self) -> Path:
        return self.root / "push_log.jsonl"

    def _push_config(self) -> dict[str, str]:
        values = {
            "host": os.environ.get("PUSH_AWS_HOST", "").strip(),
            "user": os.environ.get("PUSH_AWS_USER", "").strip(),
            "remote_dir": os.environ.get("PUSH_AWS_DIR", "").strip(),
            "key_path": os.environ.get("PUSH_KEY_PATH", "").strip(),
            "known_hosts_path": os.environ.get(
                "PUSH_KNOWN_HOSTS_PATH", "/run/secrets/company-known_hosts"
            ).strip(),
        }
        if any(not value for value in values.values()):
            raise HTTPException(status_code=503, detail="Push AWS chưa được cấu hình trên server công ty.")
        if any("\n" in value or "\r" in value for value in values.values()):
            raise HTTPException(status_code=503, detail="Cấu hình push AWS không hợp lệ.")
        if not values["remote_dir"].startswith("/") or any(char in values["remote_dir"] for char in "`$;|&"):
            raise HTTPException(status_code=503, detail="PUSH_AWS_DIR không hợp lệ.")
        if not re.fullmatch(r"[A-Za-z0-9_.@:-]+", values["host"]):
            raise HTTPException(status_code=503, detail="PUSH_AWS_HOST không hợp lệ.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]+", values["user"]):
            raise HTTPException(status_code=503, detail="PUSH_AWS_USER không hợp lệ.")
        if not values["known_hosts_path"] or "\n" in values["known_hosts_path"] or "\r" in values["known_hosts_path"]:
            raise HTTPException(status_code=503, detail="PUSH_KNOWN_HOSTS_PATH không hợp lệ.")
        return values

    @staticmethod
    def _sha256(path: Path) -> str:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _safe_output_path(job_id: UUID, item: dict[str, Any], output_dir: Path) -> Path:
        filename = str(item.get("output_name") or "")
        if Path(filename).name != filename or Path(filename).suffix.lower() != ".pdf":
            raise ValueError("INVALID_ANONYMIZED_FILENAME")
        job_output_dir = (output_dir / str(job_id)).resolve()
        candidate = job_output_dir / filename
        if candidate.is_symlink():
            raise ValueError("ANONYMIZED_FILE_NOT_FOUND")
        path = candidate.resolve()
        if not path.is_relative_to(job_output_dir) or not path.is_file():
            raise ValueError("ANONYMIZED_FILE_NOT_FOUND")
        return path

    @staticmethod
    def _ssh_base(config: dict[str, str]) -> list[str]:
        return [
            "ssh",
            "-i",
            config["key_path"],
            "-o",
            "BatchMode=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={config['known_hosts_path']}",
            "-o",
            "ConnectTimeout=10",
            f"{config['user']}@{config['host']}",
        ]

    def _remote_sha256(self, config: dict[str, str], remote_path: str) -> str | None:
        command = f"sha256sum -- {shlex.quote(remote_path)}"
        try:
            result = subprocess.run(
                self._ssh_base(config) + [command],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        match = re.search(r"\b([0-9a-fA-F]{64})\b", result.stdout or "")
        return match.group(1).lower() if match else None

    def _scp(self, config: dict[str, str], source: Path, remote_path: str) -> tuple[bool, str | None]:
        destination = f"{config['user']}@{config['host']}:{remote_path}"
        try:
            result = subprocess.run(
                [
                    "scp",
                    "-i",
                    config["key_path"],
                    "-o",
                    "BatchMode=yes",
                    "-o",
                    "StrictHostKeyChecking=yes",
                    "-o",
                    f"UserKnownHostsFile={config['known_hosts_path']}",
                    "-o",
                    "ConnectTimeout=10",
                    str(source),
                    destination,
                ],
                capture_output=True,
                text=True,
                timeout=120,
                check=False,
            )
        except FileNotFoundError:
            return False, "SCP_NOT_AVAILABLE"
        except subprocess.TimeoutExpired:
            return False, "SCP_TIMEOUT"
        if result.returncode != 0:
            return False, "SCP_FAILED"
        return True, None

    def _remote_mkdir(self, config: dict[str, str], remote_dir: str) -> bool:
        try:
            result = subprocess.run(
                self._ssh_base(config) + [f"mkdir -p -- {shlex.quote(remote_dir)}"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    def _append_push_log(self, job_id: UUID, filename: str, sha256: str | None, actor: str, status: str, error: str | None = None) -> None:
        payload = {
            "job_id": str(job_id),
            "filename": filename,
            "sha256": sha256,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "actor": actor[:100],
            "status": status,
        }
        if error:
            payload["error"] = error
        path = self.push_log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False) + "\n")

    def push_job(self, job_id: UUID, actor: str | None = None, file_ids: list[UUID] | None = None) -> list[PushFileResult]:
        config = self._push_config()
        record = self.get(job_id)
        if record.get("status") == "DELETED":
            raise HTTPException(status_code=404, detail="Job đã bị xóa.")
        if record.get("status") in {"QUEUED", "PROCESSING"}:
            raise HTTPException(status_code=409, detail="Job đang được xử lý, vui lòng chờ hoàn tất.")
        actor_name = (actor or os.environ.get("PUSH_ACTOR", "unknown")).strip() or "unknown"
        if "\n" in actor_name or "\r" in actor_name:
            actor_name = "unknown"
        attachments = record.get("attachments") or {}
        base_dir = f"{config['remote_dir'].rstrip('/')}/jobs/{job_id}"
        assets: list[tuple[Path, str, dict[str, Any] | None]] = []
        manifest: dict[str, Any] = {
            "schema_version": 1,
            "job_id": str(job_id),
            "job_title": record.get("job_title"),
            "created_at": record.get("created_at"),
            "jd": None,
            "job_score_files": [],
            "candidates": [],
        }
        allowed_file_ids = set(file_ids) if file_ids is not None else None
        for item in record.get("files", []):
            if item.get("status") != "DONE":
                continue
            item_file_id = UUID(item["file_id"])
            if allowed_file_ids is not None and item_file_id not in allowed_file_ids:
                continue
            try:
                source = self._safe_output_path(job_id, item, self.output_dir)
            except ValueError:
                continue
            item["anonymized_sha256"] = self._sha256(source)
            relative = f"candidates/{item['file_id']}.pdf"
            assets.append((source, relative, item))
            manifest["candidates"].append({
                "file_id": item["file_id"],
                "cv": relative,
                "score_files": [],
                "raw_sha256": item.get("raw_sha256"),
                "anonymized_sha256": item.get("anonymized_sha256"),
            })
        for item in record.get("files", []):
            if item.get("status") != "DONE":
                continue
            if item.get("push_status") in {"pushed", "skipped_already_pushed"} and not item.get("output_deleted", False):
                if not any(c["file_id"] == item["file_id"] for c in manifest["candidates"]):
                    manifest["candidates"].append({
                        "file_id": item["file_id"],
                        "cv": f"candidates/{item['file_id']}.pdf",
                        "score_files": [],
                        "raw_sha256": item.get("raw_sha256"),
                        "anonymized_sha256": item.get("anonymized_sha256"),
                    })
        candidate_manifest = {item["file_id"]: item for item in manifest["candidates"]}

        def add_attachment(attachment: dict[str, Any], relative: str, collection: list[dict[str, Any]] | None = None) -> None:
            source = self.attachment_path(job_id, attachment)
            if not source.is_file():
                return
            assets.append((source, relative, attachment))
            entry = {"attachment_id": attachment["attachment_id"], "path": relative}
            if collection is not None:
                collection.append(entry)
            elif attachment.get("scope") == "jd":
                manifest["jd"] = entry

        if attachments.get("jd"):
            jd = attachments["jd"]
            add_attachment(jd, f"jd/{jd['attachment_id']}{jd['extension']}")
        for attachment in attachments.get("job_scores", []):
            add_attachment(attachment, f"score-reports/job/{attachment['attachment_id']}{attachment['extension']}", manifest["job_score_files"])
        for candidate_id, score_files in (attachments.get("candidate_scores") or {}).items():
            if allowed_file_ids is not None and UUID(candidate_id) not in allowed_file_ids:
                continue
            target = candidate_manifest.get(candidate_id)
            if target is None:
                continue
            for attachment in score_files:
                add_attachment(
                    attachment,
                    f"score-reports/candidates/{candidate_id}/{attachment['attachment_id']}{attachment['extension']}",
                    target["score_files"],
                )

        if not assets:
            raise HTTPException(status_code=409, detail="Job không có CV đã che hoặc tệp đính kèm nào để đẩy lên AWS.")
        remote_dirs = {str(Path(relative).parent).replace("\\", "/") for _source, relative, _owner in assets}
        if not all(self._remote_mkdir(config, f"{base_dir}/{directory}") for directory in remote_dirs):
            raise HTTPException(status_code=502, detail="Không thể tạo thư mục job trên AWS.")
        # Push manifest FIRST so the job appears immediately on AWS viewer with metadata and candidate list
        manifest_path = self.attachment_root(job_id) / "manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        manifest_remote = f"{base_dir}/manifest.json"
        manifest_checksum = self._sha256(manifest_path)
        manifest_existing = self._remote_sha256(config, manifest_remote)
        if manifest_existing == manifest_checksum:
            manifest_result = PushFileResult(filename="manifest.json", status="skipped_already_pushed", sha256=manifest_checksum)
        else:
            pushed, error = self._scp(config, manifest_path, manifest_remote)
            if pushed and self._remote_sha256(config, manifest_remote) == manifest_checksum:
                manifest_result = PushFileResult(filename="manifest.json", status="pushed", sha256=manifest_checksum)
            else:
                manifest_result = PushFileResult(filename="manifest.json", status="failed", error=error or "CHECKSUM_MISMATCH")

        total_assets = len(assets)
        with self._lock:
            self._push_status[job_id] = {
                "is_pushing": True,
                "progress": 0,
                "status_text": f"Đang chuẩn bị đẩy {total_assets} CV lên AWS...",
                "total": total_assets,
                "current": 0,
                "failed": 0,
                "done": 0,
            }
        results: list[PushFileResult] = []
        try:
            for idx, (source, relative, owner) in enumerate(assets):
                filename = relative
                checksum = self._sha256(source)
                remote_path = f"{base_dir}/{relative}"
                status = "failed"
                error: str | None = None
                try:
                    existing = self._remote_sha256(config, remote_path)
                    if existing == checksum:
                        status = "skipped_already_pushed"
                    elif existing:
                        error = "REMOTE_CHECKSUM_MISMATCH"
                    else:
                        pushed, error = self._scp(config, source, remote_path)
                        if pushed and self._remote_sha256(config, remote_path) == checksum:
                            status = "pushed"
                        elif pushed:
                            error = "CHECKSUM_MISMATCH"
                    if owner is not None:
                        owner["push_status"] = status
                    self._append_push_log(job_id, filename, checksum, actor_name, status, error)
                    results.append(PushFileResult(filename=filename, status=status, sha256=checksum, error=error))
                except (OSError, ValueError) as exc:
                    error = str(exc) or "PUSH_VALIDATION_FAILED"
                    if owner is not None:
                        owner["push_status"] = "failed"
                    self._append_push_log(job_id, filename, checksum, actor_name, "failed", error)
                    results.append(PushFileResult(filename=filename, status="failed", sha256=checksum, error=error))
                current = idx + 1
                percent = int((current / total_assets) * 100)
                with self._lock:
                    st = self._push_status.get(job_id)
                    if st:
                        st["current"] = current
                        st["progress"] = percent
                        st["status_text"] = f"Đang đẩy CV {current}/{total_assets}..."
                        if status in {"pushed", "skipped_already_pushed"}:
                            st["done"] += 1
                        else:
                            st["failed"] += 1
            results.append(manifest_result)
            self._save(record)
            failed_count = sum(1 for r in results if r.status == "failed")
            done_count = sum(1 for r in results if r.status in {"pushed", "skipped_already_pushed"})
            msg = f"Đã đẩy một phần ({failed_count} file lỗi)" if failed_count else f"Hoàn tất đẩy toàn bộ {done_count} CV lên AWS!"
            with self._lock:
                self._push_status[job_id] = {
                    "is_pushing": False,
                    "progress": 100,
                    "status_text": msg,
                    "total": total_assets,
                    "current": total_assets,
                    "failed": failed_count,
                    "done": done_count,
                }
            return results
        finally:
            with self._lock:
                if self._push_status.get(job_id, {}).get("is_pushing"):
                    self._push_status[job_id]["is_pushing"] = False


def _run_job_process(root: str, job_id: str) -> None:
    store = JobStore(Path(root))
    store._run_job(UUID(job_id))


def _response(record: dict[str, Any]) -> JobResponse:
    attachments = record.get("attachments") or {}

    def attachment_response(item: dict[str, Any]) -> AttachmentResponse:
        return AttachmentResponse(
            attachment_id=UUID(item["attachment_id"]),
            extension=item["extension"],
        )

    def file_response(item: dict[str, Any]) -> FileResponseModel:
        return FileResponseModel(
            file_id=UUID(item["file_id"]),
            status=item["status"],
            output_name=item.get("output_name"),
            reason=item.get("reason"),
            score_attachment_count=len((attachments.get("candidate_scores") or {}).get(item["file_id"], [])),
            is_cached=bool(item.get("is_cached", False)),
        )

    return JobResponse(
        job_id=UUID(record["job_id"]),
        status=_public_status(record),
        created_at=datetime.fromisoformat(record["created_at"]),
        policy=record["policy"],
        files=[file_response(item) for item in record["files"]],
        job_title=record.get("job_title"),
        jd=attachment_response(attachments["jd"]) if attachments.get("jd") else None,
        job_score_files=[attachment_response(item) for item in attachments.get("job_scores", [])],
    )


def _storage_response(record: dict[str, Any], store: JobStore) -> StorageJobResponse:
    files: list[StorageFileResponse] = []
    job_id = UUID(record["job_id"])
    attachments = record.get("attachments") or {}
    candidate_scores = attachments.get("candidate_scores") or {}
    duplicate_groups: dict[str, list[dict[str, Any]]] = {}
    for item in record.get("files", []):
        file_id = UUID(item["file_id"])
        raw_path = store._job_dir(job_id) / f"{file_id}{item.get('extension', '')}"
        output_path = store.output_dir / str(job_id) / f"{file_id}.pdf"
        if not item.get("raw_sha256") and raw_path.is_file():
            item["raw_sha256"] = store._sha256(raw_path)
        if not item.get("anonymized_sha256") and output_path.is_file():
            item["anonymized_sha256"] = store._sha256(output_path)
        checksum = item.get("raw_sha256") or item.get("anonymized_sha256")
        is_active = (raw_path.is_file() and not item.get("raw_deleted", False)) or (output_path.is_file() and not item.get("output_deleted", False))
        if checksum and is_active:
            duplicate_groups.setdefault(str(checksum), []).append(item)

    for item in record.get("files", []):
        file_id = UUID(item["file_id"])
        raw_path = store._job_dir(job_id) / f"{file_id}{item.get('extension', '')}"
        output_path = store.output_dir / str(job_id) / f"{file_id}.pdf"
        checksum = item.get("raw_sha256") or item.get("anonymized_sha256")
        is_active = (raw_path.is_file() and not item.get("raw_deleted", False)) or (output_path.is_file() and not item.get("output_deleted", False))
        group = duplicate_groups.get(str(checksum), []) if checksum else []
        is_dup = is_active and len(group) > 1
        other_dup_id = next((UUID(other["file_id"]) for other in group if other["file_id"] != item["file_id"]), None) if is_dup else None

        files.append(
            StorageFileResponse(
                file_id=file_id,
                extension=item.get("extension", ""),
                status=item.get("status", "FAILED"),
                original_name=item.get("original_name"),
                output_name=item.get("output_name"),
                reason=item.get("reason"),
                push_status=item.get("push_status"),
                duplicate_group=(str(checksum)[:12] if is_dup else None),
                duplicate_count=len(group),
                is_duplicate=is_dup,
                duplicate_of=other_dup_id,
                raw_available=raw_path.is_file() and not item.get("raw_deleted", False),
                anonymized_available=output_path.is_file() and not item.get("output_deleted", False),
                score_attachment_count=len(candidate_scores.get(item["file_id"], [])),
                is_cached=bool(item.get("is_cached", False)),
                cached_from_job=UUID(item["cached_from_job"]) if item.get("cached_from_job") else None,
            )
        )
    push_state = store.get_push_status(job_id)
    return StorageJobResponse(
        job_id=job_id,
        status=_public_status(record),
        created_at=datetime.fromisoformat(record["created_at"]),
        files=files,
        job_title=record.get("job_title"),
        jd_available=bool(attachments.get("jd")),
        job_score_file_count=len(attachments.get("job_scores", [])),
        is_pushing=push_state.get("is_pushing", False),
        push_progress=push_state.get("progress", 0),
        push_status_text=push_state.get("status_text"),
        push_total=push_state.get("total", 0),
        push_done=push_state.get("done", 0),
        push_failed=push_state.get("failed", 0),
    )


def create_app(store: JobStore | None = None) -> FastAPI:
    job_store = store or JobStore()
    app = FastAPI(title="CV Anonymizer API", version="0.1.0")

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/storage/jobs", response_model=StorageJobListResponse)
    def list_storage_jobs() -> StorageJobListResponse:
        return StorageJobListResponse(jobs=[_storage_response(record, job_store) for record in job_store.list_records()])

    @app.get("/storage/jobs/{job_id}", response_model=StorageJobResponse)
    def get_storage_job(job_id: UUID) -> StorageJobResponse:
        record = job_store.get(job_id)
        return _storage_response(record, job_store)

    @app.get("/storage/duplicates", response_model=CrossJobDuplicatesResponse)
    def list_storage_duplicates() -> CrossJobDuplicatesResponse:
        groups_data = job_store.list_cross_job_duplicates()
        total_dups = sum(g["file_count"] for g in groups_data)
        cross_count = sum(1 for g in groups_data if g["is_cross_job"])
        return CrossJobDuplicatesResponse(
            total_groups=len(groups_data),
            total_duplicates=total_dups,
            cross_job_groups_count=cross_count,
            groups=[CrossJobDuplicateGroup(**g) for g in groups_data],
        )

    @app.delete("/jobs/{job_id}/files/{file_id}", status_code=204)
    def delete_job_file(job_id: UUID, file_id: UUID) -> None:
        job_store.delete_job_file(job_id, file_id)

    @app.post("/jobs/{job_id}/files/{file_id}/approve", response_model=FileResponseModel)
    def approve_job_file(job_id: UUID, file_id: UUID) -> FileResponseModel:
        item = job_store.approve_file(job_id, file_id)
        attachments = job_store.get(job_id).get("attachments") or {}
        return FileResponseModel(
            file_id=UUID(item["file_id"]),
            status=item["status"],
            output_name=item.get("output_name"),
            reason=item.get("reason"),
            score_attachment_count=len((attachments.get("candidate_scores") or {}).get(item["file_id"], [])),
            is_cached=bool(item.get("is_cached", False)),
        )

    @app.post("/storage/push", response_model=PushJobResponse)
    def push_storage_job(payload: PushJobRequest) -> PushJobResponse:
        if payload.background:
            job_store.start_push_job_background(payload.job_id, payload.actor, payload.file_ids)
            return PushJobResponse(
                job_id=payload.job_id,
                results=[PushFileResult(filename="background", status="started")],
            )
        results = job_store.push_job(payload.job_id, payload.actor, payload.file_ids)
        return PushJobResponse(job_id=payload.job_id, results=results)

    @app.post("/jobs", response_model=JobResponse, status_code=202)
    async def create_job(
        background_tasks: BackgroundTasks,
        files: list[UploadFile] = File(...),
        job_title: str | None = Form(None),
        jd_file: UploadFile | None = File(None),
        job_score_files: list[UploadFile] | None = File(None),
        candidate_score_files: list[UploadFile] | None = File(None),
        candidate_score_for: list[int] | None = Form(None),
        redact_school: bool | None = Form(None),
        redact_company: bool | None = Form(None),
        redact_dob: bool | None = Form(None),
        redact_gender: bool | None = Form(None),
    ) -> JobResponse:
        if not files or len(files) > MAX_FILES_PER_JOB:
            raise HTTPException(status_code=400, detail="Mỗi đợt phải có từ 1 đến 1000 file.")
        policy_values = {
            "redact_school": redact_school,
            "redact_company": redact_company,
            "redact_dob": redact_dob,
            "redact_gender": redact_gender,
        }
        missing = [key for key, value in policy_values.items() if value is None]
        if missing:
            raise HTTPException(
                status_code=422,
                detail=f"Thiếu policy redact: {', '.join(missing)}.",
            )
        base_policy = load_policy()
        # City redaction is intentionally out of scope for the boss-test API.
        # The legacy CLI policy field remains available for existing local jobs.
        policy = replace(
            base_policy,
            redact_city=False,
            **{key: bool(value) for key, value in policy_values.items()},
        )
        title = (job_title or "").strip() or None
        if title and ("\n" in title or "\r" in title):
            raise HTTPException(status_code=422, detail="TÃªn job khÃ´ng há»£p lá»‡.")
        if title:
            title = title[:160]
        score_files = candidate_score_files or []
        score_for = candidate_score_for or []
        if len(score_files) != len(score_for):
            raise HTTPException(status_code=422, detail="Thiáº¿u liÃªn káº¿t giá»¯a CV vÃ  file score.")
        job_id = uuid4()
        job_dir = job_store._job_dir(job_id)
        job_dir.mkdir(parents=True, exist_ok=True)
        file_records: list[dict[str, Any]] = []
        attachments: dict[str, Any] = {"jd": None, "job_scores": [], "candidate_scores": {}}
        total_size = 0
        try:
            for upload in files:
                suffix = Path(upload.filename or "").suffix.lower()
                file_id = uuid4()
                item = {
                    "file_id": str(file_id),
                    "status": "QUEUED",
                    "extension": suffix,
                    "original_name": Path(upload.filename or "upload").name,
                    "reason": None,
                }
                file_records.append(item)
                if suffix not in SUPPORTED_EXTENSIONS:
                    item.update(status="FAILED", reason="UNSUPPORTED_FORMAT")
                    continue
                target = job_dir / f"{file_id}{suffix}"
                size = 0
                hasher = hashlib.sha256()
                with target.open("wb") as handle:
                    while chunk := await upload.read(1024 * 1024):
                        size += len(chunk)
                        total_size += len(chunk)
                        if size > MAX_UPLOAD_BYTES:
                            target.unlink(missing_ok=True)
                            item.update(status="FAILED", reason="FILE_TOO_LARGE")
                            break
                        if total_size > MAX_BATCH_BYTES:
                            raise HTTPException(status_code=413, detail="Tổng dung lượng mỗi đợt tối đa là 1 GB.")
                        handle.write(chunk)
                        hasher.update(chunk)
                await upload.close()
                if item["status"] != "FAILED":
                    item["raw_sha256"] = hasher.hexdigest()
                    job_store.storage.put_file(
                        job_store.storage.raw_bucket,
                        job_store.storage.raw_key(str(job_id), str(file_id), suffix),
                        target,
                    )
            async def save_attachment(upload: UploadFile, scope: str, candidate_index: int | None = None) -> dict[str, Any]:
                nonlocal total_size
                suffix = Path(upload.filename or "").suffix.lower()
                if suffix not in SUPPORTED_ATTACHMENT_EXTENSIONS:
                    await upload.close()
                    raise HTTPException(status_code=422, detail="Äá»‹nh dáº¡ng JD/score khÃ´ng Ä‘Æ°á»£c há»— trá»£.")
                attachment_id = uuid4()
                item: dict[str, Any] = {"attachment_id": str(attachment_id), "extension": suffix, "scope": scope}
                if candidate_index is not None:
                    if candidate_index < 0 or candidate_index >= len(file_records):
                        await upload.close()
                        raise HTTPException(status_code=422, detail="File score khÃ´ng gÃ¡n Ä‘Æ°á»£c vÃ o CV.")
                    item["candidate_file_id"] = file_records[candidate_index]["file_id"]
                target = job_store.attachment_path(job_id, item)
                target.parent.mkdir(parents=True, exist_ok=True)
                size = 0
                try:
                    with target.open("wb") as handle:
                        while chunk := await upload.read(1024 * 1024):
                            size += len(chunk)
                            total_size += len(chunk)
                            if size > MAX_UPLOAD_BYTES:
                                raise HTTPException(status_code=413, detail="File JD/score quÃ¡ lÃ³n.")
                            if total_size > MAX_BATCH_BYTES:
                                raise HTTPException(status_code=413, detail="Tá»•ng dung lÆ°á»£ng má»—i Ä‘á»£t tá»‘i Ä‘a lÃ  1 GB.")
                            handle.write(chunk)
                except Exception:
                    target.unlink(missing_ok=True)
                    raise
                finally:
                    await upload.close()
                return item

            if jd_file is not None and jd_file.filename:
                attachments["jd"] = await save_attachment(jd_file, "jd")
            for upload in job_score_files or []:
                if upload.filename:
                    attachments["job_scores"].append(await save_attachment(upload, "job_score"))
            for upload, candidate_index in zip(score_files, score_for, strict=True):
                if not upload.filename:
                    continue
                score = await save_attachment(upload, "candidate_score", candidate_index)
                attachments["candidate_scores"].setdefault(score["candidate_file_id"], []).append(score)
            record = job_store.create_job(
                policy, file_records, job_id=job_id, job_title=title, attachments=attachments
            )
        except HTTPException:
            shutil.rmtree(job_dir, ignore_errors=True)
            shutil.rmtree(job_store.attachment_root(job_id), ignore_errors=True)
            raise
        except Exception:
            shutil.rmtree(job_dir, ignore_errors=True)
            shutil.rmtree(job_store.attachment_root(job_id), ignore_errors=True)
            raise HTTPException(status_code=500, detail="Không thể nhận file.") from None
        background_tasks.add_task(job_store.enqueue, UUID(record["job_id"]))
        return _response(record)

    @app.get("/jobs/{job_id}", response_model=JobResponse)
    def get_job(job_id: UUID) -> JobResponse:
        return _response(job_store.get(job_id))

    @app.get("/jobs/{job_id}/files", response_model=FileListResponse)
    def list_files(job_id: UUID) -> FileListResponse:
        record = job_store.get(job_id)
        return FileListResponse(
            job_id=job_id,
            files=[
                FileResponseModel(
                    file_id=UUID(item["file_id"]),
                    status=item["status"],
                    output_name=item.get("output_name"),
                    reason=item.get("reason"),
                )
                for item in record["files"]
                if item["status"] == "DONE"
            ],
        )

    @app.get("/jobs/{job_id}/raw/{file_id}")
    def download_raw_file(job_id: UUID, file_id: UUID) -> FileResponse:
        path = job_store.raw_path(job_id, file_id)
        media_types = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        return FileResponse(path, media_type=media_types.get(path.suffix.lower(), "application/octet-stream"), filename=path.name)

    @app.get("/jobs/{job_id}/raw/{file_id}/view")
    def view_raw_file(job_id: UUID, file_id: UUID) -> FileResponse:
        path = job_store.raw_path(job_id, file_id)
        if path.suffix.lower() == ".docx":
            # Browsers download DOCX files instead of rendering them in the internal
            # comparison iframe. Render a short-lived local PDF instead; the original
            # remains untouched and the preview is removed after the response.
            preview_dir = Path(tempfile.mkdtemp(prefix="preview-", dir=path.parent))
            preview_path = preview_dir / "original.pdf"
            try:
                convert_docx_to_pdf(path, preview_path)
            except DocxConversionError:
                shutil.rmtree(preview_dir, ignore_errors=True)
                raise HTTPException(status_code=422, detail="Không thể tạo bản xem trước PDF cho CV DOCX.") from None
            return FileResponse(
                preview_path,
                media_type="application/pdf",
                filename=f"{path.stem}.pdf",
                content_disposition_type="inline",
                headers={"Cache-Control": "no-store, private"},
                background=BackgroundTask(shutil.rmtree, preview_dir, ignore_errors=True),
            )
        media_types = {".pdf": "application/pdf", ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        return FileResponse(
            path,
            media_type=media_types.get(path.suffix.lower(), "application/octet-stream"),
            filename=path.name,
            content_disposition_type="inline",
        )

    @app.delete("/jobs/{job_id}/raw/{file_id}", status_code=204)
    def delete_raw_file(job_id: UUID, file_id: UUID) -> None:
        job_store.delete_raw_file(job_id, file_id)

    @app.delete("/jobs/{job_id}/raw", status_code=204)
    def delete_raw_files(job_id: UUID) -> None:
        job_store.delete_raw(job_id)

    @app.delete("/jobs/{job_id}/anonymized/{file_id}", status_code=204)
    def delete_anonymized_file(job_id: UUID, file_id: UUID) -> None:
        job_store.delete_anonymized_file(job_id, file_id)

    @app.delete("/jobs/{job_id}/anonymized", status_code=204)
    def delete_anonymized_files(job_id: UUID) -> None:
        job_store.delete_anonymized(job_id)

    def _zip_response(job_id: UUID, selected_ids: set[UUID] | None = None) -> FileResponse:
        record = job_store.get(job_id)
        completed = [
            item
            for item in record["files"]
            if item["status"] == "DONE"
            and (selected_ids is None or UUID(item["file_id"]) in selected_ids)
        ]
        if not completed:
            raise HTTPException(status_code=409, detail="Job chưa có file đã che để tải.")
        zip_path = job_store.output_dir / f"{job_id}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for item in completed:
                file_id = UUID(item["file_id"])
                path = job_store.output_path(job_id, file_id)
                archive.write(path, arcname=f"{file_id}.pdf")
            mapping = job_store.mapping_path(job_id)
            if mapping.is_file():
                archive.write(mapping, arcname="anonymize-mapping.csv")
        return FileResponse(zip_path, media_type="application/zip", filename=f"{job_id}.zip")

    @app.get("/jobs/{job_id}/download")
    def download_zip(job_id: UUID) -> FileResponse:
        return _zip_response(job_id)

    @app.post("/jobs/{job_id}/download")
    def download_selected_zip(job_id: UUID, selection: DownloadSelection) -> FileResponse:
        selected_ids = set(selection.file_ids) if selection.file_ids else None
        return _zip_response(job_id, selected_ids)

    @app.get("/jobs/{job_id}/download/{file_id}")
    def download_file(job_id: UUID, file_id: UUID) -> FileResponse:
        path = job_store.output_path(job_id, file_id)
        return FileResponse(path, media_type="application/pdf", filename=f"{file_id}.pdf")

    @app.get("/jobs/{job_id}/anonymized/{file_id}/view")
    def view_anonymized_file(job_id: UUID, file_id: UUID) -> FileResponse:
        path = job_store.output_path(job_id, file_id)
        return FileResponse(
            path,
            media_type="application/pdf",
            filename=f"{file_id}.pdf",
            content_disposition_type="inline",
        )

    @app.delete("/jobs/{job_id}", status_code=204)
    def delete_job(job_id: UUID) -> None:
        job_store.delete(job_id)

    # The plain HTML UI is optional for library users but is included in the
    # repository so the same FastAPI process can serve the boss-test page.
    from fastapi.staticfiles import StaticFiles

    ui_candidates = [
        Path(os.environ["CV_ANONYMIZER_UI_DIR"]).expanduser()
        if os.environ.get("CV_ANONYMIZER_UI_DIR")
        else Path("/nonexistent"),
        Path("/app/ui/anonymizer"),
        Path(__file__).resolve().parents[1] / "ui" / "anonymizer",
        Path(__file__).resolve().parents[2] / "ui" / "anonymizer",
    ]
    ui_dir = next((candidate for candidate in ui_candidates if candidate.is_dir()), None)
    if ui_dir is not None:
        @app.get("/", include_in_schema=False)
        def ui_index() -> FileResponse:
            return FileResponse(ui_dir / "index.html", media_type="text/html")

        app.mount("/", StaticFiles(directory=ui_dir, html=True), name="ui")

    return app


app = create_app()
