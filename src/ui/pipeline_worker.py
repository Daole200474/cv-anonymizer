"""Local submission worker for the recruiter UI.

The worker is deliberately fail-closed: each stage persists its status before
doing work, and a failure keeps artifacts from earlier successful stages.
"""

from __future__ import annotations

import json
import sqlite3
import shutil
import sys
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from .database import connect as connect_database
from .file_storage import FileStorage

EXTRACTION_READER = "layout-gemini"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _set_status(conn, submission_id: str, status: str, *, error: str | None = None) -> None:
    conn.execute(
        "update submissions set status=?,last_error=?,updated_at=? where id=?",
        (status, error, _now(), submission_id),
    )
    conn.commit()


def _load_row(conn, submission_id: str):
    return conn.execute(
        "select submissions.*, jobs.jd_input, jobs.jd_version from submissions "
        "join jobs on jobs.id=submissions.job_id where submissions.id=?",
        (submission_id,),
    ).fetchone()


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _submission_exists(conn, submission_id: str) -> bool:
    return conn.execute("select 1 from submissions where id=?", (submission_id,)).fetchone() is not None


def _has_outbound_consent(row) -> bool:
    """Old submissions without an explicit consent record are fail-closed."""
    return "gemini_consent" in row.keys() and bool(row["gemini_consent"])


def _is_usable_cached_extraction(payload: object) -> bool:
    """Reject stale cached JSON that captured zero CV content (e.g. pre-OCR scan runs)."""
    if not isinstance(payload, dict) or not payload.get("document_id"):
        return False
    skills = payload.get("skills") if isinstance(payload.get("skills"), dict) else {}
    if skills.get("technical_skills") or skills.get("tools") or skills.get("languages"):
        return True
    if payload.get("work_experience") or payload.get("projects") or payload.get("certifications"):
        return True
    for edu in payload.get("education") or []:
        if isinstance(edu, dict) and any(
            str(edu.get(k) or "").strip() not in {"", "Not specified", "None"}
            for k in ("degree", "major", "gpa")
        ):
            return True
    return False


def _remove_artifacts(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def process_submission(
    submission_id: str,
    *,
    db_path: Path | str,
    runtime: Path,
    start_at: str = "ANONYMIZING",
    force_extract: bool = False,
) -> None:
    """Process one submission synchronously in a background task."""
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url and str(db_path) == database_url:
        conn = connect_database(database_url, None)
    else:
        conn = connect_database(None, db_path)
    row = _load_row(conn, submission_id)
    if row is None:
        conn.close()
        return
    storage = FileStorage()
    temporary_root: Path | None = None
    if storage.remote:
        temporary_root = Path(tempfile.mkdtemp(prefix="cv-anonymizer-"))
        work_root = temporary_root
    else:
        work_root = runtime
    source = Path(row["path"]) if not storage.remote else work_root / "raw" / f"{submission_id}{Path(row['filename']).suffix}"
    anonymized = (work_root / "cv" / "anonymized" / f"{submission_id}.pdf") if not storage.remote else work_root / "anonymized.pdf"
    extracted = (work_root / "cv" / "extracted" / f"{submission_id}.json") if not storage.remote else work_root / "extracted.json"
    anonymized_ref = row["anonymized_path"] if "anonymized_path" in row.keys() else None
    try:
        if storage.remote:
            if start_at == "ANONYMIZING":
                storage.materialize(row["path"], source)
            if start_at == "EXTRACTING" and anonymized_ref:
                storage.materialize(anonymized_ref, anonymized)
        if start_at == "ANONYMIZING":
            _set_status(conn, submission_id, "ANONYMIZING")
        if start_at == "ANONYMIZING":
            if not source.is_file():
                raise RuntimeError("SOURCE_FILE_MISSING")
            # Import the anonymizer only for the first stage so scoring retry
            # does not depend on the converter package being available. Later
            # retries consume persisted anonymized/extracted artifacts and must
            # remain possible after raw-upload retention removes the source.
            anonymize_src = _repo_root() / "src" / "anonymize" / "src"
            if str(anonymize_src) not in sys.path:
                sys.path.insert(0, str(anonymize_src))
            if "anonymize" not in sys.modules or getattr(sys.modules["anonymize"], "__file__", None) is None:
                import importlib.util

                init_file = anonymize_src / "__init__.py"
                spec = importlib.util.spec_from_file_location(
                    "anonymize", init_file, submodule_search_locations=[str(anonymize_src)]
                )
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    sys.modules["anonymize"] = mod
                    spec.loader.exec_module(mod)
            try:
                from anonymize.intake import convert_docx_to_pdf
                from anonymize.pipeline import create_anonymized_pdf
                from anonymize.policy import load_policy
            except ImportError:
                from intake import convert_docx_to_pdf
                from pipeline import create_anonymized_pdf
                from policy import load_policy

            anonymized.parent.mkdir(parents=True, exist_ok=True)
            cached = conn.execute(
                "select anonymized_path,extracted_path from submissions where file_sha256=? "
                "and id<>? and extracted_path is not null and extraction_reader=? "
                "and outbound_processing=1 order by updated_at desc limit 1",
                (row["file_sha256"], submission_id, EXTRACTION_READER),
            ).fetchone()
            cached_anonymized = None
            cached_extracted = None
            if cached:
                try:
                    cached_anonymized = storage.materialize(
                        cached["anonymized_path"], work_root / "cache-anonymized.pdf"
                    )
                except Exception:
                    cached_anonymized = None
                try:
                    if cached["extracted_path"]:
                        cand_ext = storage.materialize(
                            cached["extracted_path"], work_root / "cache-extracted.json"
                        )
                        if _is_usable_cached_extraction(json.loads(cand_ext.read_text(encoding="utf-8"))):
                            cached_extracted = cand_ext
                except Exception:
                    cached_extracted = None
            if cached_anonymized:
                anonymized.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(cached_anonymized, anonymized)
                if cached_extracted:
                    shutil.copy2(cached_extracted, extracted)
                if not _submission_exists(conn, submission_id):
                    _remove_artifacts(anonymized, extracted)
                    return
                anonymized_ref = storage.store_file(anonymized, f"jobs/{row['job_id']}/submissions/{submission_id}/anonymized.pdf")
                conn.execute("update submissions set anonymized_path=?,updated_at=? where id=?", (anonymized_ref, _now(), submission_id))
                conn.commit()
            else:
                source_pdf = source
                converted_pdf: Path | None = None
                if source.suffix.lower() == ".docx":
                    source_pdf = work_root / "cv" / "converted" / f"{submission_id}.pdf"
                    converted_pdf = source_pdf
                    converted_pdf.parent.mkdir(parents=True, exist_ok=True)
                    converted_pdf.unlink(missing_ok=True)
                    try:
                        convert_docx_to_pdf(source, converted_pdf)
                    except Exception:
                        converted_pdf.unlink(missing_ok=True)
                        raise
                if source_pdf.suffix.lower() != ".pdf":
                    raise RuntimeError("UNSUPPORTED_SOURCE_FORMAT")
                try:
                    create_anonymized_pdf(source_pdf, anonymized, load_policy(), allowed_root=work_root)
                finally:
                    if converted_pdf is not None:
                        converted_pdf.unlink(missing_ok=True)
                if not _submission_exists(conn, submission_id):
                    _remove_artifacts(anonymized, extracted)
                    return
                anonymized_ref = storage.store_file(anonymized, f"jobs/{row['job_id']}/submissions/{submission_id}/anonymized.pdf")
                conn.execute("update submissions set anonymized_path=?,updated_at=? where id=?", (anonymized_ref, _now(), submission_id))
                conn.commit()
            _set_status(conn, submission_id, "ANONYMIZED")

        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            _set_status(conn, submission_id, "EXTRACTING")
        extract_src = _repo_root() / "src" / "extract" / "src"
        if str(extract_src) not in sys.path:
            sys.path.insert(0, str(extract_src))
        from cv_extraction.contract.schema import validate_payload
        from cv_extraction.pipeline.document import (
            SectionClassifier,
            extract_blocks,
            extract_document,
            has_meaningful_cv_text,
        )
        from cv_extraction.pipeline.stages import (
            enrich_payload,
            extract_coordinate_rules,
            validate_canonical_payload,
        )

        payload = None
        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            if not _has_outbound_consent(row):
                raise RuntimeError("GEMINI_CONSENT_REQUIRED")
            cached = None if force_extract else conn.execute(
                "select extracted_path from submissions where file_sha256=? and id<>? "
                "and extracted_path is not null and extraction_reader=? "
                "and outbound_processing=1 order by updated_at desc limit 1",
                (row["file_sha256"], submission_id, EXTRACTION_READER),
            ).fetchone()
            cached_payload_path = None
            if cached:
                try:
                    cached_payload_path = storage.materialize(
                        cached["extracted_path"], work_root / "cache-extracted.json"
                    )
                except Exception:
                    cached_payload_path = None
            if cached_payload_path:
                candidate_payload = json.loads(cached_payload_path.read_text(encoding="utf-8"))
                if _is_usable_cached_extraction(candidate_payload):
                    payload = candidate_payload
            if payload is None:
                # Stage 01 stays local. Only the already anonymized text and its
                # coordinate-backed evidence are passed to Gemini in Stage 02.
                classifier = SectionClassifier(None)
                # Remote object storage materializes the file under the neutral
                # temporary name ``anonymized.pdf``. Keep the stable submission
                # UUID in the extracted contract instead of deriving one from
                # that temporary filename.
                payload = extract_document(
                    anonymized,
                    classifier,
                    reader="pymupdf",
                    document_id=submission_id,
                )
                source_text = "\n".join(extract_blocks(anonymized, reader="pymupdf"))
                if not has_meaningful_cv_text(source_text):
                    raise RuntimeError("OCR_REQUIRED")
                payload = enrich_payload(
                    payload,
                    source_text,
                    deterministic_evidence=extract_coordinate_rules(anonymized),
                )
                payload = validate_canonical_payload(
                    payload,
                    source_text=source_text,
                    document_id=submission_id,
                    reader=EXTRACTION_READER,
                )
        else:
            stored = conn.execute("select extracted_json from submissions where id=?", (submission_id,)).fetchone()
            payload = json.loads(stored["extracted_json"] or "{}") if stored else {}
            if not isinstance(payload, dict) or not payload:
                raise RuntimeError("EXTRACTED_JSON_MISSING")
        # The extractor writes one canonical contract.  Old extracted JSON is
        # deliberately rejected instead of silently entering scoring.
        errors = validate_payload(payload, "")
        if errors:
            raise RuntimeError("INVALID_EXTRACTION: " + "; ".join(errors))
        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            if not _submission_exists(conn, submission_id):
                _remove_artifacts(anonymized, extracted)
                return
            extracted.parent.mkdir(parents=True, exist_ok=True)
            extracted.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            extracted_ref = storage.store_file(extracted, f"jobs/{row['job_id']}/submissions/{submission_id}/extracted.json")
            conn.execute(
                "update submissions set extracted_json=?,extracted_path=?,extraction_reader=?,outbound_processing=1,updated_at=? where id=?",
                (json.dumps(payload, ensure_ascii=False), extracted_ref, EXTRACTION_READER, _now(), submission_id),
            )
            conn.commit()
            _set_status(conn, submission_id, "EXTRACTED")

        _set_status(conn, submission_id, "SCORING")
        scoring_src = _repo_root() / "src"
        if str(scoring_src) not in sys.path:
            sys.path.insert(0, str(scoring_src))
        from scoring.rubric import score_cv

        jd = None
        if "jd_version_id" in row.keys() and row["jd_version_id"]:
            try:
                version_row = conn.execute(
                    "select normalized_json from jd_versions where id=?", (row["jd_version_id"],)
                ).fetchone()
                if version_row and version_row["normalized_json"]:
                    jd = json.loads(version_row["normalized_json"])
            except sqlite3.OperationalError:
                # Synthetic legacy test databases may not contain jd_versions.
                jd = None
        if not isinstance(jd, dict):
            jd_input = json.loads(row["jd_input"] or "{}")
            jd = jd_input.get("normalized") if isinstance(jd_input, dict) else None
        if not isinstance(jd, dict):
            raise RuntimeError("JD_NOT_NORMALIZED")
        score = score_cv(payload, jd)
        if not _submission_exists(conn, submission_id):
            _remove_artifacts(anonymized, extracted)
            return
        conn.execute(
            "update submissions set score=?,score_json=?,status=?,last_error=null,updated_at=? where id=?",
            (score.get("score"), json.dumps(score, ensure_ascii=False), "DONE", _now(), submission_id),
        )
        conn.commit()
    except Exception as exc:  # noqa: BLE001 - persisted failure is the contract
        current = conn.execute("select status from submissions where id=?", (submission_id,)).fetchone()
        status = str(current["status"]) if current else "RECEIVED"
        failed_status = "EXTRACT_FAILED" if status in {"EXTRACTING", "ANONYMIZED"} else "SCORING_FAILED"
        if status == "ANONYMIZING":
            failed_status = "ANONYMIZATION_FAILED"
        _set_status(conn, submission_id, failed_status, error=str(exc))
    finally:
        conn.close()
        if temporary_root:
            shutil.rmtree(temporary_root, ignore_errors=True)
