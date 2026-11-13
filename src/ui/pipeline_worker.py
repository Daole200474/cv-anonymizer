"""Local submission worker for the recruiter UI.

The worker is deliberately fail-closed: each stage persists its status before
doing work, and a failure keeps artifacts from earlier successful stages.
"""

from __future__ import annotations

import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path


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


def _remove_artifacts(*paths: Path) -> None:
    for path in paths:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def process_submission(submission_id: str, *, db_path: Path, runtime: Path, start_at: str = "ANONYMIZING") -> None:
    """Process one submission synchronously in a background task."""
    import sqlite3

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    row = _load_row(conn, submission_id)
    if row is None:
        conn.close()
        return
    source = Path(row["path"])
    anonymized = runtime / "cv" / "anonymized" / f"{submission_id}.pdf"
    extracted = runtime / "cv" / "extracted" / f"{submission_id}.json"
    try:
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
                "and id<>? and extracted_path is not null order by updated_at desc limit 1",
                (row["file_sha256"], submission_id),
            ).fetchone()
            if cached and Path(cached["anonymized_path"] or "").is_file() and Path(cached["extracted_path"] or "").is_file():
                shutil.copy2(cached["anonymized_path"], anonymized)
                if not _submission_exists(conn, submission_id):
                    _remove_artifacts(anonymized, extracted)
                    return
                conn.execute("update submissions set anonymized_path=?,updated_at=? where id=?", (str(anonymized), _now(), submission_id))
                conn.commit()
            else:
                source_pdf = source
                converted_pdf: Path | None = None
                if source.suffix.lower() == ".docx":
                    source_pdf = runtime / "cv" / "converted" / f"{submission_id}.pdf"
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
                    create_anonymized_pdf(source_pdf, anonymized, load_policy(), allowed_root=runtime)
                finally:
                    if converted_pdf is not None:
                        converted_pdf.unlink(missing_ok=True)
                if not _submission_exists(conn, submission_id):
                    _remove_artifacts(anonymized, extracted)
                    return
                conn.execute("update submissions set anonymized_path=?,updated_at=? where id=?", (str(anonymized), _now(), submission_id))
                conn.commit()
            _set_status(conn, submission_id, "ANONYMIZED")

        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            _set_status(conn, submission_id, "EXTRACTING")
        extract_src = _repo_root() / "src" / "extract" / "src"
        if str(extract_src) not in sys.path:
            sys.path.insert(0, str(extract_src))
        from cv_extraction.extractor import SectionClassifier, extract_document_canonical
        from cv_extraction.schema import normalize_payload, preserve_placeholders, validate_payload
        from cv_extraction.timeline_v2 import validate_timeline_v2

        payload = None
        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            cached = conn.execute(
                "select extracted_path from submissions where file_sha256=? and id<>? "
                "and extracted_path is not null order by updated_at desc limit 1",
                (row["file_sha256"], submission_id),
            ).fetchone()
            if cached and Path(cached["extracted_path"] or "").is_file():
                payload = json.loads(Path(cached["extracted_path"]).read_text(encoding="utf-8"))
            else:
                payload = extract_document_canonical(anonymized, SectionClassifier(None), reader="pymupdf")
        else:
            stored = conn.execute("select extracted_json from submissions where id=?", (submission_id,)).fetchone()
            payload = json.loads(stored["extracted_json"] or "{}") if stored else {}
            if not isinstance(payload, dict) or not payload:
                raise RuntimeError("EXTRACTED_JSON_MISSING")
        if "schema_version" not in payload:
            errors = validate_timeline_v2(payload)
        else:
            # Existing persisted v1 output remains readable for scoring retry;
            # every newly extracted submission is v2.0.
            payload = preserve_placeholders(normalize_payload(payload, document_id=submission_id), "")
            errors = validate_payload(payload, "")
        if errors:
            raise RuntimeError("INVALID_EXTRACTION: " + "; ".join(errors))
        if start_at in {"ANONYMIZING", "EXTRACTING"}:
            if not _submission_exists(conn, submission_id):
                _remove_artifacts(anonymized, extracted)
                return
            extracted.parent.mkdir(parents=True, exist_ok=True)
            extracted.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            conn.execute(
                "update submissions set extracted_json=?,extracted_path=?,updated_at=? where id=?",
                (json.dumps(payload, ensure_ascii=False), str(extracted), _now(), submission_id),
            )
            conn.commit()
            _set_status(conn, submission_id, "EXTRACTED")

        _set_status(conn, submission_id, "SCORING")
        scoring_src = _repo_root() / "src"
        if str(scoring_src) not in sys.path:
            sys.path.insert(0, str(scoring_src))
        from scoring.rubric import score_cv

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
            failed_status = "EXTRACT_FAILED"
        _set_status(conn, submission_id, failed_status, error=str(exc))
    finally:
        conn.close()
