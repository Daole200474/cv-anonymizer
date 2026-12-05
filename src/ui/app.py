"""Local recruiter/candidate MVP for the CV anonymization workflow.

This module owns the UI workflow and persistence. Processing workers can attach
to the explicit submission lifecycle without changing the recruiter contract.
"""

from __future__ import annotations

import asyncio
import json
import hashlib
import logging
import os
import re
import secrets
import base64
import sqlite3
import uuid
import zipfile
import pymupdf
from io import BytesIO
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional
from urllib.parse import urlencode

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
from src.scoring.jd import JDParserBlocked, JDValidationError, active_criteria, equal_active_weights, normalize_jd_json, normalize_jd_text, validate_jd, jd_is_publishable
from src.common.language_capabilities import SKILL_LABELS, expand_language_requirements, language_mentions
from .auth import (
    LOGIN_LOCKOUT_MINUTES,
    MAX_FAILED_LOGIN_ATTEMPTS,
    RESET_TOKEN_EXPIRE_MINUTES,
    generate_reset_token,
    hash_token,
    normalize_email,
    normalize_username,
    send_password_reset_email,
    smtp_is_configured,
    validate_email,
    validate_password_strength,
    validate_username,
)
from .database import connect as connect_database
from .file_storage import FileStorage
from .job_rounds import RoundConflict, create_round
from .comparison import build_comparison_summary, comparison_links, experience_comparisons, matched_evidence_paths, path_was_used
from fastapi import BackgroundTasks, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.getenv("CV_ANONYMIZER_RUNTIME_DIR", ROOT / "data" / "private"))
_configured_db_path = os.getenv("DATABASE_PATH")
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
_service_db_path = RUNTIME / "services" / "ui.sqlite3"
_legacy_db_path = RUNTIME / "ui.sqlite3"
DB_PATH = Path(_configured_db_path) if _configured_db_path else (
    _legacy_db_path if _legacy_db_path.exists() and not _service_db_path.exists() else _service_db_path
)
_service_upload_root = RUNTIME / "services" / "uploads"
_legacy_upload_root = RUNTIME / "uploads"
UPLOAD_ROOT = _legacy_upload_root if _legacy_upload_root.is_dir() and not _service_upload_root.exists() else _service_upload_root
FILE_STORAGE = FileStorage()
templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))


def _has_configured_database() -> bool:
    return bool(DATABASE_URL or os.getenv("PGHOST", "").strip() or DB_PATH.exists())


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .pipeline_worker import (
        recover_pending_submissions,
        start_submission_worker,
        stop_submission_worker,
    )

    if os.environ.get("SCORING_REQUIRE_SEMANTIC", "").strip().lower() in {"1", "true", "yes"}:
        from src.scoring.semantic import require_semantic_matcher

        matcher = await asyncio.to_thread(require_semantic_matcher)
        logging.getLogger("uvicorn.error").info("Semantic matching ready: %s", matcher.backend_name)
    cleanup_expired_uploads()
    if _has_configured_database():
        close_expired_jobs()
    start_submission_worker()
    if _has_configured_database():
        recovered = recover_pending_submissions(db_path=DATABASE_URL or DB_PATH, runtime=RUNTIME)
        if recovered:
            logging.getLogger("uvicorn.error").info("Recovered %d pending CV submission(s) into sequential queue", recovered)
    cleanup_task = asyncio.create_task(scheduled_cleanup_loop())
    expiration_task = asyncio.create_task(scheduled_job_expiration_loop())
    try:
        yield
    finally:
        cleanup_task.cancel()
        expiration_task.cancel()
        for task in (cleanup_task, expiration_task):
            try:
                await task
            except asyncio.CancelledError:
                pass
        stop_submission_worker()


app = FastAPI(title="CV Anonymizer Local MVP", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(Path(__file__).with_name("static"))), name="static")


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    return response

JOB_STATUSES = {"draft", "open", "closed", "archived"}
# Job lifecycle and CV-processing lifecycle are intentionally separate.
SUBMISSION_STATUSES = {
    "RECEIVED", "ANONYMIZING", "ANONYMIZED", "EXTRACTING", "EXTRACTED",
    "SCORING", "DONE", "ANONYMIZATION_FAILED", "EXTRACT_FAILED", "SCORING_FAILED", "REVIEW_REQUIRED",
}
MAX_CV_BYTES = 10 * 1024 * 1024
MAX_SUBMISSIONS_PER_JOB = 100
# Temporary testing flag: allow deleting a job together with all of its
# candidate submissions and artifacts. Set to False to restore strict blocking.
ALLOW_CASCADE_JOB_DELETE = True
def contact_cipher_from_environment(environment: str | None = None) -> Fernet:
    """Load the contact cipher and reject missing keys in production."""
    key_material = os.getenv("CONTACT_ENCRYPTION_KEY")
    current_environment = (environment or os.getenv("APP_ENV", "development")).casefold()
    if key_material:
        try:
            return Fernet(key_material.encode("ascii"))
        except (UnicodeEncodeError, ValueError) as exc:
            raise RuntimeError("CONTACT_ENCRYPTION_KEY is not a valid Fernet key") from exc
    if current_environment in {"production", "prod"}:
        raise RuntimeError("CONTACT_ENCRYPTION_KEY is required when APP_ENV=production")
    # Local development keeps a deterministic fallback so tests and a fresh
    # offline setup work without creating a secret before first use.
    fallback = hashlib.sha256(os.getenv("RECRUITER_PASSWORD", "demo-local-only").encode()).digest()
    return Fernet(base64.urlsafe_b64encode(fallback))


CONTACT_CIPHER = contact_cipher_from_environment()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def local_datetime_iso(value: str) -> str | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone(timedelta(hours=7)))
    return parsed.isoformat()


def opened_timestamp(scheduled: str | None) -> str:
    if scheduled:
        opening = datetime.fromisoformat(scheduled)
        if opening > datetime.now(timezone.utc):
            return scheduled
    return now_iso()


def display_datetime(value: str | None) -> str:
    if not value:
        return "Chưa ghi nhận"
    try:
        return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=7))).strftime("%H:%M %d/%m/%Y")
    except ValueError:
        return "Chưa ghi nhận"


def display_date(value: str | None) -> str:
    if not value:
        return "Chưa ghi nhận"
    try:
        return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=7))).strftime("%d/%m/%Y")
    except ValueError:
        return "Chưa ghi nhận"


def datetime_local_value(value: str | None) -> str:
    if not value:
        return ""
    try:
        return datetime.fromisoformat(value).astimezone(timezone(timedelta(hours=7))).strftime("%Y-%m-%dT%H:%M")
    except ValueError:
        return ""


def db() -> sqlite3.Connection:
    conn = connect_database(DATABASE_URL or None, DB_PATH)
    conn.execute("create table if not exists recruiters (id text primary key, username text unique, password_hash text not null)")
    recruiter_columns = {row[1] for row in conn.execute("pragma table_info(recruiters)").fetchall()}
    for name, definition in {
        "email": "text",
        "full_name": "text",
        "created_at": "text",
        "updated_at": "text",
        "password_changed_at": "text",
        "failed_login_attempts": "integer not null default 0",
        "locked_until": "text",
    }.items():
        if name not in recruiter_columns:
            conn.execute(f"alter table recruiters add column {name} {definition}")
    conn.execute(
        """create table if not exists password_reset_tokens (
            token_hash text primary key, recruiter_id text not null,
            expires_at text not null, used_at text, created_at text not null
        )"""
    )
    conn.execute("""create table if not exists sessions (
        id text primary key, recruiter_id text not null, created_at text not null,
        last_seen_at text not null, expires_at text not null, ip text
    )""")
    conn.execute(
        """create table if not exists jobs (
            id text primary key, recruiter_id text not null, title text not null,
            description text not null, jd_input text not null default '{}',
            status text not null default 'draft', open_at text, close_at text, last_opened_at text,
            max_submissions integer, scoring_weights text not null default '{}',
            version integer not null default 1,
            jd_version integer not null default 1, jd_confirmed integer not null default 0,
            updated_at text, updated_by text
        )"""
    )
    columns = {row[1] for row in conn.execute("pragma table_info(jobs)").fetchall()}
    # Drop legacy/unused job columns defensively from databases created before removal.
    for legacy_column in ("close_when_qualified", "qualified_threshold", "qualified_target", "visibility"):
        if legacy_column in columns:
            try:
                conn.execute(f"alter table jobs drop column {legacy_column}")
            except Exception:
                conn.rollback()
            columns.discard(legacy_column)
    migrations = {
        "jd_input": "text not null default '{}'",
        "status": "text not null default 'draft'",
        "open_at": "text",
        "close_at": "text",
        "last_opened_at": "text",
        "max_submissions": "integer",
        "scoring_weights": "text not null default '{}'",
        "version": "integer not null default 1", "updated_at": "text", "updated_by": "text",
        "jd_version": "integer not null default 1",
        "jd_confirmed": "integer not null default 0",
        "recruitment_group_id": "text",
        "round_number": "integer not null default 1",
    }
    for name, definition in migrations.items():
        if name not in columns:
            conn.execute(f"alter table jobs add column {name} {definition}")
    conn.execute("create table if not exists recruitment_round_groups (id text primary key, recruiter_id text not null, base_title text not null, next_round integer not null default 2)")
    conn.execute("create unique index if not exists jobs_recruitment_round on jobs(recruitment_group_id,round_number)")
    conn.execute(
        """create table if not exists submissions (
            id text primary key, job_id text not null, filename text not null,
            path text not null, status text not null, score real,
            extracted_json text, score_json text, contact_json text,
            contact_consent integer not null default 0,
            gemini_consent integer not null default 0,
            extraction_reader text, outbound_processing integer not null default 0,
            file_sha256 text, email_hash text,
            jd_version_id text, is_superseded integer not null default 0,
            shortlisted integer not null default 0,
            review_state text not null default 'unreviewed',
            retry_count integer not null default 0, last_error text,
            created_at text not null default '', updated_at text not null default ''
        )"""
    )
    submission_columns = {row[1] for row in conn.execute("pragma table_info(submissions)").fetchall()}
    for legacy_sub_col in ("possible_duplicate", "custom_weights_json"):
        if legacy_sub_col in submission_columns:
            try:
                conn.execute(f"alter table submissions drop column {legacy_sub_col}")
            except Exception:
                conn.rollback()
            submission_columns.discard(legacy_sub_col)
    for name, definition in {
        "score": "real", "extracted_json": "text", "score_json": "text",
        "contact_json": "text", "contact_consent": "integer not null default 0", "gemini_consent": "integer not null default 0", "extraction_reader": "text", "outbound_processing": "integer not null default 0", "created_at": "text not null default ''", "updated_at": "text not null default ''",
        "file_sha256": "text", "email_hash": "text", "jd_version_id": "text", "is_superseded": "integer not null default 0", "shortlisted": "integer not null default 0", "review_state": "text not null default 'unreviewed'", "retry_count": "integer not null default 0", "last_error": "text", "anonymized_path": "text", "extracted_path": "text",
        "contact_revealed": "integer not null default 0",
    }.items():
        if name not in submission_columns:
            conn.execute(f"alter table submissions add column {name} {definition}")
    # Earlier releases recorded a post-redaction verification failure as an
    # extraction failure. Preserve its actual pipeline stage for existing rows.
    conn.execute(
        "update submissions set status='ANONYMIZATION_FAILED' "
        "where status='EXTRACT_FAILED' and "
        "substr(last_error, 1, 34)='PDF_REDACTION_VERIFICATION_FAILED:'"
    )
    conn.execute(
        """create table if not exists jd_versions (
            id text primary key, job_id text not null, version integer not null,
            normalized_json text not null, source_json text, created_at text not null, created_by text not null,
            unique(job_id, version)
        )"""
    )
    jd_version_columns = {row[1] for row in conn.execute("pragma table_info(jd_versions)").fetchall()}
    if "source_json" not in jd_version_columns:
        conn.execute("alter table jd_versions add column source_json text")
    conn.execute(
        """create table if not exists candidate_access_tokens (
            token_hash text primary key, submission_id text not null,
            expires_at text not null, created_at text not null
        )"""
    )
    conn.execute(
        """create table if not exists audit_events (
            id text primary key, actor text, session_id text, ip text,
            action text not null, object_type text, object_id text,
            result text, created_at text not null
        )"""
    )
    conn.execute("drop table if exists field_reviews")
    conn.execute(
        """create table if not exists contact_reveal_audits (
            id text primary key, submission_id text not null, recruiter_id text not null,
            revealed_at text not null, session_id text, ip text
        )"""
    )
    cra_columns = {row[1] for row in conn.execute("pragma table_info(contact_reveal_audits)").fetchall()}
    for name in ("session_id", "ip"):
        if name not in cra_columns:
            conn.execute(f"alter table contact_reveal_audits add column {name} text")
    if "reason" in cra_columns:
        try:
            conn.execute("alter table contact_reveal_audits drop column reason")
        except Exception:
            conn.rollback()
    conn.commit()
    return conn


def audit_event(conn: sqlite3.Connection, request: Request | None, action: str, object_type: str | None = None, object_id: str | None = None, actor: str | None = None, result: str = "ok") -> None:
    conn.execute(
        "insert into audit_events (id,actor,session_id,ip,action,object_type,object_id,result,created_at) values (?,?,?,?,?,?,?,?,?)",
        (str(uuid.uuid4()), actor, request.cookies.get("session_id") if request else None, request.client.host if request and request.client else None, action, object_type, object_id, result, now_iso()),
    )


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, stored: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), stored.encode())
    except ValueError:
        return False


def recruiter_id(request: Request) -> str | None:
    token = request.cookies.get("session_id")
    if not token:
        return None
    conn = db()
    row = conn.execute("select recruiter_id, expires_at from sessions where id=?", (token,)).fetchone()
    if row is None:
        return None
    try:
        if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            conn.execute("delete from sessions where id=?", (token,))
            conn.commit()
            return None
    except ValueError:
        return None
    conn.execute("update sessions set last_seen_at=?, expires_at=? where id=?", (now_iso(), (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat(), token))
    conn.commit()
    return row["recruiter_id"]


def valid_cv_signature(data: bytes, suffix: str) -> bool:
    if suffix == ".pdf":
        # Some valid PDF producers add a whitespace/preamble before the header.
        # Keep the accepted window narrow: a PDF header must be near the start,
        # then PyMuPDF still performs the authoritative parse below.
        if data.find(b"%PDF-", 0, 1024) < 0:
            return False
        try:
            with pymupdf.open(stream=data, filetype="pdf") as doc:
                return doc.page_count > 0 and not doc.is_encrypted
        except Exception:
            return False
    if suffix == ".docx":
        if not data.startswith(b"PK"):
            return False
        try:
            with zipfile.ZipFile(BytesIO(data)) as zf:
                names = zf.namelist()
                return "[Content_Types].xml" in names and any(n.startswith("word/") for n in names)
        except Exception:
            return False
    return False


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def encrypt_contact(value: dict[str, str]) -> str:
    return CONTACT_CIPHER.encrypt(json.dumps(value, ensure_ascii=False).encode("utf-8")).decode("ascii")


def decrypt_contact(value: str | None) -> dict[str, str]:
    if not value:
        return {}
    try:
        return json.loads(CONTACT_CIPHER.decrypt(value.encode("ascii")).decode("utf-8"))
    except (InvalidToken, ValueError, UnicodeError, json.JSONDecodeError):
        # Backward compatibility for pre-encryption local records.
        parsed = parse_json(value, {})
        return parsed if isinstance(parsed, dict) else {}


def cleanup_expired_uploads() -> None:
    """Apply the 14-day raw-upload retention rule on app startup and periodic schedule."""
    if FILE_STORAGE.remote:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=14)).isoformat()
        conn = db()
        try:
            expired = conn.execute(
                "select id, path from submissions where created_at < ? and path like 's3://%'",
                (cutoff,),
            ).fetchall()
            for row in expired:
                try:
                    FILE_STORAGE.delete(row["path"])
                except Exception:
                    continue
        finally:
            conn.close()
        return
    if not UPLOAD_ROOT.exists():
        return
    cutoff = datetime.now(timezone.utc).timestamp() - timedelta(days=14).total_seconds()
    for path in UPLOAD_ROOT.rglob("*"):
        if path.is_file():
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
            except OSError:
                continue
    for path in sorted(UPLOAD_ROOT.glob("**/*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass


def delete_runtime_artifacts(*path_values: str | None) -> None:
    """Delete only files inside the local runtime directory."""
    runtime_root = RUNTIME.resolve()
    for value in path_values:
        if not value:
            continue
        if value.startswith("s3://"):
            try:
                FILE_STORAGE.delete(value)
            except Exception:
                continue
            continue
        try:
            artifact = Path(value).resolve()
            artifact.relative_to(runtime_root)
            artifact.unlink(missing_ok=True)
        except (OSError, ValueError):
            # A deletion request must not follow paths outside the runtime area.
            continue


async def scheduled_cleanup_loop(interval_seconds: int = 3600) -> None:
    """Periodically execute raw CV cleanup in the background."""
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            cleanup_expired_uploads()
        except asyncio.CancelledError:
            break
        except Exception:
            pass


async def scheduled_job_expiration_loop(interval_seconds: int = 60) -> None:
    """Periodically close open jobs whose application deadline has passed."""
    while True:
        try:
            await asyncio.sleep(interval_seconds)
            if _has_configured_database():
                close_expired_jobs()
        except asyncio.CancelledError:
            break
        except Exception:
            pass


def parse_json(value: str | None, default: object) -> object:
    try:
        return json.loads(value) if value else default
    except json.JSONDecodeError:
        return default


def extraction_summary(payload: object, *, matched_paths: set[str] | None = None,
                       matched_values: set[str] | None = None) -> dict[str, object]:
    """Convert validated extraction JSON into a concise recruiter-facing CV profile."""
    if not isinstance(payload, dict):
        return {}

    def marked(label: str, path: str, aliases=()) -> dict:
        used = path_was_used(path, matched_paths) if matched_paths else any(
            str(value).strip().casefold() in (matched_values or set()) for value in (label, *aliases))
        return {"label":label, "path":path, "matched":used}

    def value_of(value: object) -> str:
        if isinstance(value, dict):
            value = value.get("value") or value.get("name") or value.get("label") or value.get("text")
        return str(value).strip() if value not in (None, "") else ""

    def text_list(value: object) -> list[str]:
        values = value if isinstance(value, list) else []
        return [item for item in (value_of(entry) for entry in values) if item]

    def named_items(values: object, path: str) -> list[dict]:
        return [marked(value_of(item), f"{path}[{index}]")
                for index, item in enumerate(values if isinstance(values, list) else []) if value_of(item)]

    profile = payload.get("candidate_profile") if isinstance(payload.get("candidate_profile"), dict) else {}
    skills = payload.get("skills") if isinstance(payload.get("skills"), dict) else {}
    languages = []
    language_items = []
    for index, item in enumerate(skills.get("languages", []) if isinstance(skills.get("languages"), list) else []):
        if isinstance(item, dict):
            name = value_of(item.get("language"))
            level = value_of(item.get("proficiency"))
            label = " · ".join(part for part in (name, level) if part)
            languages.append(label)
            language_items.append(marked(label, f"skills.languages[{index}]", (name,)))
        else:
            languages.append(value_of(item))
            language_items.append(marked(value_of(item), f"skills.languages[{index}]"))

    def build_entries(items: object, *, kind: str) -> list[dict[str, object]]:
        result: list[dict[str, object]] = []
        for index, item in enumerate(items if isinstance(items, list) else []):
            if not isinstance(item, dict):
                continue
            if kind == "work":
                title = value_of(item.get("role")) or "Kinh nghiệm làm việc"
                subtitle = " · ".join(part for part in (value_of(item.get("start_date")), value_of(item.get("end_date")) or ("Hiện tại" if item.get("is_current") else "")) if part)
            elif kind == "education":
                parts = [part for part in (value_of(item.get("degree")), value_of(item.get("major"))) if part]
                title = " · ".join(parts) or "Học vấn"
                subtitle = " · ".join(part for part in (value_of(item.get("start_year")), value_of(item.get("end_year"))) if part)
                entry = {"title": title, "subtitle": subtitle, "parts": parts, "path": f"education[{index}]", "evidence": text_list(item.get("responsibilities"))[:3]}
                if matched_paths is not None:
                    entry["matched"] = marked(title, f"education[{index}]", parts)["matched"]
                result.append(entry)
                continue
            else:
                title = value_of(item.get("name")) or value_of(item.get("project_name")) or value_of(item.get("label")) or "Dự án"
                subtitle = value_of(item.get("role"))
            entry = {"title": title, "subtitle": subtitle, "evidence": text_list(item.get("responsibilities"))[:3]}
            if matched_paths is not None:
                base = f"{'work_experience' if kind == 'work' else ('personal_projects' if payload.get('personal_projects') else 'projects')}[{index}]"
                evidence_items = [marked(value_of(value), f"{base}.responsibilities[{child_index}]")
                                  for child_index, value in enumerate(item.get("responsibilities") or []) if value_of(value)]
                selected = [value for child_index, value in enumerate(evidence_items) if child_index < 3 or value["matched"]]
                entry.update(path=base, matched=base in matched_paths, evidence_items=selected,
                             evidence=[value["label"] for value in selected])
            result.append(entry)
        return result

    certifications, certification_items = [], []
    for index, item in enumerate(payload.get("certifications", []) if isinstance(payload.get("certifications"), list) else []):
        if isinstance(item, dict):
            certifications.append(" · ".join(part for part in (value_of(item.get("name")), value_of(item.get("issuer")), value_of(item.get("year"))) if part))
        else:
            certifications.append(value_of(item))
        certification_items.append(marked(certifications[-1], f"certifications[{index}]",
                                          (value_of(item.get("name")),) if isinstance(item, dict) else ()))

    return {
        "target_role": value_of(profile.get("target_role")), "years": value_of(profile.get("total_years_experience")),
        "skills": text_list(skills.get("technical_skills")), "tools": text_list(skills.get("tools")) + text_list(skills.get("tools_and_frameworks")),
        "skill_items": named_items(skills.get("technical_skills"), "skills.technical_skills"),
        "tool_items": named_items(skills.get("tools"), "skills.tools") + named_items(skills.get("tools_and_frameworks"), "skills.tools_and_frameworks"),
        "certification_items": certification_items, "language_items": language_items,
        "languages": [item for item in languages if item], "work": build_entries(payload.get("work_experience"), kind="work"),
        "projects": build_entries(payload.get("personal_projects") or payload.get("projects"), kind="project"), "education": build_entries(payload.get("education"), kind="education"),
        "certifications": [item for item in certifications if item],
    }


DEFAULT_WEIGHTS = {
    "experience": 0.20,
    "skills": 0.30,
    "tools": 0.25,
    "education": 0.10,
    "certifications": 0.10,
    "languages": 0.05,
}

WEIGHT_CRITERIA = tuple(DEFAULT_WEIGHTS)


def parse_weight_percentages(values: dict[str, str], active: list[str] | None = None) -> dict[str, float]:
    """Validate recruiter percentages and return decimal weights."""
    active_keys = set(active) if active is not None else set(WEIGHT_CRITERIA)
    try:
        raw_values = {key: float(values[key]) for key in WEIGHT_CRITERIA if key in values and str(values[key]).strip()}
    except (TypeError, ValueError) as exc:
        raise ValueError("Tỷ trọng phải là số") from exc
    if any(value < 0 or value > 100 for value in raw_values.values()):
        raise ValueError("Mỗi tỷ trọng phải nằm trong khoảng 0 đến 100")
    if abs(sum(raw_values.get(k, 0.0) for k in WEIGHT_CRITERIA) - 100) <= 0.01:
        percentages = {key: raw_values.get(key, 0.0) for key in WEIGHT_CRITERIA}
    elif active_keys and abs(sum(raw_values.get(k, 0.0) for k in active_keys) - 100) <= 0.01:
        percentages = {key: raw_values.get(key, 0.0) if key in active_keys else 0.0 for key in WEIGHT_CRITERIA}
    else:
        raise ValueError("Tổng tỷ trọng phải bằng 100%")
    return {key: round(value / 100, 6) for key, value in percentages.items()}


def recompute_score_with_weights(score: dict[str, object], weights: dict[str, float]) -> dict[str, object]:
    """Reweight persisted axis scores without altering extracted evidence."""
    axis_scores = score.get("axis_scores") if isinstance(score.get("axis_scores"), dict) else {}
    active = [key for key in WEIGHT_CRITERIA if isinstance(axis_scores.get(key), (int, float))]
    active_weight = sum(weights.get(key, 0.0) for key in active)
    effective = {key: round(weights.get(key, 0.0) / active_weight, 6) if key in active and active_weight else 0.0 for key in WEIGHT_CRITERIA}
    total = round(sum(float(axis_scores[key]) * effective[key] for key in active), 2) if active_weight else None
    result = dict(score)
    result["weights"] = {key: weights.get(key, 0.0) for key in WEIGHT_CRITERIA}
    result["effective_weights"] = effective
    result["active_criteria"] = active
    result["active_weight"] = round(active_weight, 6)
    result["overall_fit_percent"] = total
    result["score"] = total
    return result


def experience_duration_parts(value: object) -> dict[str, int | str]:
    """Convert a decimal-year duration to editable whole years and months."""
    try:
        total_months = max(0, round(float(value) * 12))
    except (TypeError, ValueError):
        return {"years": "", "months": ""}
    if total_months == 0:
        return {"years": "", "months": ""}
    return {"years": total_months // 12, "months": total_months % 12}


def format_experience_duration(value: object) -> str:
    parts = experience_duration_parts(value)
    years, months = parts["years"], parts["months"]
    if years == "" or months == "":
        return ""
    labels = []
    if years:
        labels.append(f"{years} năm")
    if months:
        labels.append(f"{months} tháng")
    return " ".join(labels) or "0 tháng"


def jd_for_display(jd: object) -> dict[str, object]:
    """Add non-persisted presentation groups for job and candidate page displays."""
    source = jd if isinstance(jd, dict) else {}
    result = dict(source)
    result["profile_display"] = {
        "role": None,
        "target_level": None,
    }
    normalized = source.get("normalized")
    if not isinstance(normalized, dict) or not isinstance(normalized.get("requirements"), list):
        if isinstance(source.get("requirements"), list):
            normalized = source
        else:
            return result
    profile = normalized.get("job_profile") if isinstance(normalized.get("job_profile"), dict) else {}
    result["profile_display"] = {
        "role": profile.get("role"),
        "target_level": profile.get("target_level"),
    }
    display = {
        "required": {"skills": [], "tools": [], "experience_requirements": [], "min_years_experience": None, "education": [], "certifications": [], "languages": []},
        "preferred": {"skills": [], "tools": [], "experience_requirements": [], "min_years_experience": None, "education": [], "certifications": [], "languages": []},
    }
    display_items = {
        "required": {"skills": [], "tools": [], "education": [], "certifications": [], "languages": []},
        "preferred": {"skills": [], "tools": [], "education": [], "certifications": [], "languages": []},
    }
    required_count = 0
    preferred_count = 0
    for item in expand_language_requirements(normalized["requirements"]):
        if not isinstance(item, dict):
            continue
        priority = item.get("priority")
        criterion = item.get("criterion")
        if priority not in display:
            continue
        if priority == "required":
            required_count += 1
        else:
            preferred_count += 1
        group = display[priority]
        item_group = display_items[priority]
        req_id = item.get("id")
        alternatives = item.get("alternatives") if isinstance(item.get("alternatives"), list) else []
        minimum_matches = item.get("minimum_matches")
        if alternatives:
            matches_count = minimum_matches if isinstance(minimum_matches, int) and minimum_matches > 0 else 1
            choice_value = f"Ít nhất {matches_count} trong: {', '.join(str(option) for option in alternatives)}"
        else:
            choice_value = None
        if criterion == "experience":
            years = item.get("minimum_years")
            raw_name = item.get("name") or item.get("canonical_name") or item.get("domain")
            if choice_value and raw_name and raw_name != choice_value:
                label = f"{raw_name} ({choice_value})"
            elif choice_value:
                label = choice_value
            else:
                label = raw_name or "Kinh nghiệm liên quan"
            group["experience_requirements"].append({
                "id": req_id,
                "label": label,
                "minimum_years": years,
                "minimum_duration_label": format_experience_duration(years),
                "experience_scope": item.get("experience_scope"),
                "domain": item.get("domain"),
            })
            if group["min_years_experience"] is None and years is not None:
                group["min_years_experience"] = years
        elif criterion == "languages":
            value = choice_value or item.get("language") or item.get("name") or item.get("canonical_name")
            if value:
                abilities = item.get("language_skills") or []
                if abilities:
                    value = f"{value} · {', '.join(SKILL_LABELS[skill] for skill in abilities)}"
                level_record = item.get("language_level") or {}
                level = item.get("minimum_cefr")
                if level_record.get("system") in {"JLPT", "TOPIK", "HSK"}:
                    value = f"{value} · {level_record['system']} {level_record['value']}"
                score_type = str(item.get("score_type") or "").strip()
                minimum_score = item.get("minimum_score")
                if level:
                    value = f"{value} · tối thiểu {level}"
                elif score_type and isinstance(minimum_score, (int, float)):
                    score = f"{minimum_score:g}"
                    value = f"{value} · {score_type.upper()} tối thiểu {score}"
                group["languages"].append(value)
                item_group["languages"].append({"id": req_id, "label": value})
        elif criterion == "education":
            if choice_value:
                value = choice_value
            else:
                label = item.get("name") or item.get("canonical_name")
                degree_val = str(item.get("degree") or "").strip()
                major_val = str(item.get("major") or "").strip()
                details = [detail for detail in (degree_val, major_val) if detail]
                if label and details:
                    normalized_label = str(label).casefold()
                    mentions_degree = any(
                        token in normalized_label
                        for token in ("degree", "bachelor", "master", "associate", "phd", "đại học", "cao đẳng", "cử nhân", "kỹ sư", "thạc sĩ", "tiến sĩ")
                    )
                    if major_val and major_val.casefold() not in normalized_label:
                        value = f"{label} ({major_val})"
                    elif mentions_degree or all(detail.casefold() in normalized_label for detail in details):
                        value = label
                    else:
                        value = f"{label} ({' · '.join(details)})"
                else:
                    value = label or " · ".join(details)
            if value:
                group["education"].append(value)
                item_group["education"].append({"id": req_id, "label": value})
        elif criterion in {"skills", "tools", "certifications"}:
            value = choice_value or item.get("canonical_name") or item.get("name") or item.get("degree") or item.get("major")
            if criterion == "tools" and not choice_value:
                value = item.get("name") or value
            if value:
                group[criterion].append(value)
                item_group[criterion].append({"id": req_id, "label": value})
    responsibilities = [
        str(entry).strip()
        for entry in (normalized.get("responsibilities") or [])
        if str(entry or "").strip()
    ]
    review_items = [
        {
            "text": str(item.get("text") or "").strip(),
            "priority": item.get("priority"),
            "category": item.get("category"),
        }
        for item in normalized.get("review_requirements", [])
        if isinstance(item, dict) and str(item.get("text") or "").strip()
    ]
    normalized_view = dict(normalized)
    normalized_view["must_have"] = display["required"]
    normalized_view["nice_to_have"] = display["preferred"]
    normalized_view["must_have_items"] = display_items["required"]
    normalized_view["nice_to_have_items"] = display_items["preferred"]
    normalized_view["responsibilities"] = responsibilities
    normalized_view["active_criteria"] = active_criteria(normalized.get("requirements"))
    normalized_view["target_level_needs_confirmation"] = any(
        isinstance(item, dict) and item.get("reason_code") == "CONFLICTING_TARGET_LEVEL"
        for item in normalized.get("uncertain_fields", [])
    )
    normalized_view["review_requirements"] = review_items
    normalized_view["jd_summary"] = {
        "required_count": required_count,
        "preferred_count": preferred_count,
        "responsibilities_count": len(responsibilities),
        "review_count": len(review_items),
    }
    result["normalized"] = normalized_view
    return result


def jd_source_for_display(jd_input: object, title: str, description: str) -> dict[str, object]:
    """Return the recruiter-entered JD source without discarding text, Markdown, or JSON."""
    source = jd_input if isinstance(jd_input, dict) else {}
    source_type = str(source.get("source_type") or "text")
    file_name = str(source.get("file_name") or "")
    raw_text = source.get("raw_text")
    if isinstance(raw_text, str) and raw_text.strip():
        content = raw_text.strip()
    elif source_type == "structured":
        fields = source.get("fields") if isinstance(source.get("fields"), dict) else {}
        content = json.dumps(
            {"title": title, "description": description, "fields": fields},
            ensure_ascii=False,
            indent=2,
        )
    elif isinstance(description, str) and description.strip():
        content = description.strip()
    else:
        content = ""
    labels = {
        "structured": "Nhập từng trường",
        "json": "JSON",
        "text": "Văn bản hoặc Markdown",
    }
    return {
        "content": content,
        "label": labels.get(source_type, "Nguồn JD"),
        "file_name": file_name,
    }


def normalized_jd_preview(title: str, fields: dict[str, object], raw_text: str, source_type: str, weights: dict[str, float] | None = None) -> dict[str, object]:
    """Normalize explicitly labelled form fields without an LLM call."""
    years = fields.get("min_years_experience")
    try:
        years = float(years) if years not in (None, "") else None
    except (TypeError, ValueError):
        years = None
    requirements: list[dict[str, object]] = []
    for criterion, field_name in (("skills", "skills"), ("tools", "tools"), ("certifications", "certifications")):
        for value in fields.get(field_name, []) if isinstance(fields.get(field_name), list) else []:
            requirements.append({"id": f"{criterion}-{len(requirements) + 1}", "criterion": criterion, "priority": "required", "name": value})
    for value in fields.get("education", []) if isinstance(fields.get("education"), list) else []:
        requirements.append({"id": f"education-{len(requirements) + 1}", "criterion": "education", "priority": "required", "name": value})
    for value in fields.get("languages", []) if isinstance(fields.get("languages"), list) else []:
        requirements.append({"id": f"language-{len(requirements) + 1}", "criterion": "languages", "priority": "required", "language": value})
    if years is not None and years > 0:
        requirements.append({"id": f"experience-{len(requirements) + 1}", "criterion": "experience", "priority": "required", "minimum_years": years})
    return validate_jd({
        "jd_id": f"ui-preview-{uuid.uuid4()}",
        "job_profile": {"title": title.strip(), "role": fields.get("role") or None, "target_level": None},
        "requirements": requirements, "responsibilities": [], "weights": weights or equal_active_weights(requirements),
        "scoring_policy": {}, "uncertain_fields": [],
        "source": {"type": source_type, "parser": "structured-form", "confidence": 1.0},
    })


def _parse_utc_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def is_job_expired(close_at: str | None, *, now: datetime | None = None) -> bool:
    closing = _parse_utc_datetime(close_at)
    if closing is None:
        return False
    current = now or datetime.now(timezone.utc)
    return closing <= current


def close_expired_jobs(conn: sqlite3.Connection | None = None, *, job_id: str | None = None) -> int:
    """Auto-close open jobs whose close_at deadline has passed."""
    own_conn = conn is None
    active_conn = conn or db()
    now = datetime.now(timezone.utc)
    try:
        if job_id:
            rows = active_conn.execute(
                "select id, close_at from jobs where id=? and status='open' and close_at is not null and close_at<>''",
                (job_id,),
            ).fetchall()
        else:
            rows = active_conn.execute(
                "select id, close_at from jobs where status='open' and close_at is not null and close_at<>''"
            ).fetchall()
        expired_ids = [row["id"] for row in rows if is_job_expired(row["close_at"], now=now)]
        if not expired_ids:
            return 0
        updated_at = now.isoformat()
        closed_count = 0
        for expired_id in expired_ids:
            cur = active_conn.execute(
                "update jobs set status='closed', updated_at=? where id=? and status='open'",
                (updated_at, expired_id),
            )
            if cur.rowcount == 1:
                closed_count += 1
                audit_event(
                    active_conn,
                    None,
                    "job_auto_closed",
                    "job",
                    expired_id,
                    actor="system",
                    result="deadline_expired",
                )
        if own_conn and closed_count > 0:
            active_conn.commit()
        return closed_count
    finally:
        if own_conn:
            active_conn.close()


def job_is_open(job: sqlite3.Row, conn: sqlite3.Connection | None = None) -> bool:
    if job["status"] != "open":
        return False
    if "jd_input" in job.keys():
        source = parse_json(job["jd_input"], {})
        if isinstance(source, dict) and not jd_is_publishable(source.get("normalized")):
            return False
    now = datetime.now(timezone.utc)
    if job["open_at"]:
        opening = _parse_utc_datetime(job["open_at"])
        if opening is None or opening > now:
            return False
    own_conn = conn is None
    active_conn = conn or db()
    try:
        if job["close_at"]:
            closing = _parse_utc_datetime(job["close_at"])
            if closing is None:
                return False
            if closing <= now:
                cur = active_conn.execute(
                    "update jobs set status='closed',updated_at=? where id=? and status='open'",
                    (now.isoformat(), job["id"]),
                )
                if cur.rowcount == 1:
                    audit_event(
                        active_conn,
                        None,
                        "job_auto_closed",
                        "job",
                        job["id"],
                        actor="system",
                        result="deadline_expired",
                    )
                if own_conn:
                    active_conn.commit()
                return False
        if job["max_submissions"] is not None:
            count = active_conn.execute("select count(*) from submissions where job_id=? and is_superseded=0", (job["id"],)).fetchone()[0]
            if count >= job["max_submissions"]:
                active_conn.execute("update jobs set status='closed',updated_at=? where id=? and status='open'", (now.isoformat(), job["id"]))
                if own_conn:
                    active_conn.commit()
                return False
        return True
    finally:
        if own_conn:
            active_conn.close()


def job_context(job: sqlite3.Row, submissions: list[sqlite3.Row]) -> dict[str, object]:
    jd_input = parse_json(job["jd_input"], {})
    jd = jd_for_display(jd_input)
    scored = sum(1 for row in submissions if row["status"] == "DONE" and row["score"] is not None)
    error_states = {"ANONYMIZATION_FAILED", "EXTRACT_FAILED", "SCORING_FAILED", "REVIEW_REQUIRED"}
    error_count = sum(1 for row in submissions if row["status"] in error_states)
    review_counts = {state: sum(row["review_state"] == state for row in submissions)
                     for state in ("unreviewed", "contact", "accepted", "not_suitable")}
    first_version = db().execute("select created_at from jd_versions where job_id=? order by version asc limit 1", (job["id"],)).fetchone()
    job_created_at = first_version["created_at"] if first_version else None
    return {
        "job": job,
        "job_display_description": job_description_for_display(job["description"], jd_input),
        "jd": jd if isinstance(jd, dict) else {},
        "submissions": submissions,
        "open_for_candidates": job_is_open(job),
        "scored_count": scored,
        "error_count": error_count,
        "review_counts": review_counts,
        "job_created_at": job_created_at,
        "display_date": display_date,
        "display_datetime": display_datetime,
        "datetime_local_value": datetime_local_value,
        "experience_duration_parts": experience_duration_parts,
        "default_weights": DEFAULT_WEIGHTS,
    }


def job_description_for_display(description: str | None, jd_input: object) -> str:
    """Hide raw or truncated JSON blobs accidentally stored in the display description."""
    text = str(description or "").strip()
    input_data = jd_input if isinstance(jd_input, dict) else {}
    if input_data.get("source_type") == "json":
        return ""

    source_json = parse_json(text, None)
    is_normalized_json = (
        isinstance(source_json, dict)
        and isinstance(source_json.get("job_profile"), dict)
        and isinstance(source_json.get("requirements"), list)
    )
    looks_like_truncated_json = text.startswith("{") and any(
        marker in text for marker in ('"jd_id"', '"job_profile"', '"requirements"')
    )
    if is_normalized_json or looks_like_truncated_json:
        return ""
    return text


_TECH_NAME_MAP = {
    ".net": ".NET", "c#": "C#", "c++": "C++", "sql": "SQL", "postgresql": "PostgreSQL",
    "mysql": "MySQL", "mongodb": "MongoDB", "react": "React", "reactjs": "ReactJS",
    "vue": "Vue", "vuejs": "VueJS", "angular": "Angular", "nodejs": "NodeJS",
    "node": "Node", "python": "Python", "java": "Java", "javascript": "JavaScript",
    "typescript": "TypeScript", "docker": "Docker", "kubernetes": "Kubernetes",
    "k8s": "K8s", "aws": "AWS", "azure": "Azure", "gcp": "GCP", "devops": "DevOps",
    "ai coding tools": "AI Tools", "frontend framework": "Frontend", "rest api": "REST API",
}


def _clean_chip_label(raw: object) -> str:
    s = str(raw or "").strip()
    if not s or len(s) > 28:
        return ""
    low = s.lower()
    if low in _TECH_NAME_MAP:
        return _TECH_NAME_MAP[low]
    if s.islower() and len(s) <= 4:
        return s.upper()
    if s.islower():
        return s.title()
    return s


def extract_job_chips(job: sqlite3.Row | dict) -> list[str]:
    """Extract 2-4 concise capability/level/skill chips for job card display."""
    item = dict(job)
    jd_raw = item.get("jd_input", {})
    if isinstance(jd_raw, str):
        try:
            jd = parse_json(jd_raw, {})
        except Exception:
            jd = {}
    else:
        jd = jd_raw if isinstance(jd_raw, dict) else {}

    chips: list[str] = []
    seen: set[str] = set()

    def add_chip(val: object):
        v = _clean_chip_label(val)
        if not v:
            return
        norm_key = v.casefold()
        if norm_key in seen:
            return
        seen.add(norm_key)
        chips.append(v)

    norm = jd.get("normalized") if isinstance(jd.get("normalized"), dict) else {}
    job_profile = norm.get("job_profile") if isinstance(norm.get("job_profile"), dict) else {}
    fields = jd.get("fields") if isinstance(jd.get("fields"), dict) else {}

    # 1. Target Level
    target_level = job_profile.get("target_level") or fields.get("target_level")
    if target_level:
        add_chip(target_level)

    # 2. Role (only if not heavily overlapping with title)
    title = str(item.get("title") or "").strip()
    role = job_profile.get("role") or fields.get("role")
    if role and title:
        r_words = set(role.casefold().split())
        t_words = set(title.casefold().split())
        overlap = r_words & t_words
        if len(overlap) < 2 and role.casefold() not in title.casefold():
            add_chip(role)

    # 3. Structured form skills and tools
    raw_skills = fields.get("skills") or []
    if isinstance(raw_skills, str):
        raw_skills = [s.strip() for s in raw_skills.split(",") if s.strip()]
    if isinstance(raw_skills, list):
        for s in raw_skills:
            add_chip(s)

    raw_tools = fields.get("tools") or []
    if isinstance(raw_tools, str):
        raw_tools = [t.strip() for t in raw_tools.split(",") if t.strip()]
    if isinstance(raw_tools, list):
        for t in raw_tools:
            add_chip(t)

    # 4. Normalized requirements: skills & tools first
    reqs = norm.get("requirements") or []
    if isinstance(reqs, list):
        for r in reqs:
            if not isinstance(r, dict):
                continue
            crit = r.get("criterion")
            if crit in {"skills", "tools"}:
                name = r.get("canonical_name") or r.get("name")
                if name:
                    add_chip(name)

    # 5. Experience requirements
    if isinstance(reqs, list):
        for r in reqs:
            if not isinstance(r, dict):
                continue
            if r.get("criterion") == "experience":
                years = r.get("minimum_years")
                if years is not None:
                    try:
                        y_num = int(years) if float(years) == int(float(years)) else float(years)
                        if y_num > 0:
                            add_chip(f"{y_num}+ năm KN")
                    except (ValueError, TypeError):
                        pass

    return chips[:4]


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name="home.html", context={})


@app.get("/jobs/open", response_class=HTMLResponse)
def open_jobs(request: Request):
    conn = db()
    if close_expired_jobs(conn):
        conn.commit()
    rows = conn.execute("select * from jobs where status='open' order by coalesce(last_opened_at, open_at) desc, id desc").fetchall()
    now = datetime.now(timezone.utc)
    jobs_list = []
    for row in rows:
        if not job_is_open(row):
            continue
        jd = parse_json(row["jd_input"], {})
        fields = jd.get("fields", {}) if isinstance(jd, dict) else {}
        role = fields.get("role") or ""
        skills = fields.get("skills") or []
        skills_str = ", ".join(str(s) for s in skills) if isinstance(skills, list) else str(skills)
        tools = fields.get("tools") or []
        tools_str = ", ".join(str(t) for t in tools) if isinstance(tools, list) else str(tools)

        is_new = False
        open_time_str = row["last_opened_at"] or row["open_at"]
        if open_time_str:
            try:
                op = datetime.fromisoformat(open_time_str)
                if op.tzinfo is None:
                    op = op.replace(tzinfo=timezone.utc)
                is_new = (now - op) <= timedelta(days=7)
            except ValueError:
                is_new = True
        else:
            is_new = True

        is_expiring = False
        if row["close_at"]:
            try:
                cl = datetime.fromisoformat(row["close_at"])
                if cl.tzinfo is None:
                    cl = cl.replace(tzinfo=timezone.utc)
                diff = cl - now
                is_expiring = timedelta(days=0) <= diff <= timedelta(days=7)
            except ValueError:
                is_expiring = False

        item = dict(row)
        item["description"] = job_description_for_display(row["description"], jd)
        item["role"] = role
        item["skills"] = f"{skills_str} {tools_str}".strip()
        item["is_new"] = is_new
        item["is_expiring"] = is_expiring
        jobs_list.append(item)

    return templates.TemplateResponse(request=request, name="open_jobs.html", context={"jobs": jobs_list, "display_date": display_date})


@app.get("/recruiter/login", response_class=HTMLResponse)
def recruiter_login(request: Request):
    return templates.TemplateResponse(request=request, name="login.html", context={})


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    conn = db()
    identifier = username.strip()
    row = conn.execute(
        "select * from recruiters where lower(username)=lower(?) or (email is not null and lower(email)=lower(?))",
        (identifier, identifier),
    ).fetchone()
    if row is None:
        is_prod = os.getenv("APP_ENV", "").strip().lower() == "production"
        initial_user = os.getenv("RECRUITER_USERNAME", "" if is_prod else "demo").strip()
        initial_password = os.getenv("RECRUITER_PASSWORD", "" if is_prod else "demo-local-only")
        if initial_user and initial_password and identifier == initial_user and password == initial_password:
            rid = str(uuid.uuid4())
            conn.execute(
                "insert or ignore into recruiters (id, username, password_hash, full_name, created_at) values (?,?,?,?,?)",
                (rid, identifier, hash_password(password), "Nhà tuyển dụng", now_iso()),
            )
            conn.commit()
            row = conn.execute("select * from recruiters where username=?", (identifier,)).fetchone()
    if row is None:
        audit_event(conn, request, "login_failed", "recruiter", identifier, result="invalid")
        conn.commit()
        return RedirectResponse("/recruiter/login?error=invalid", status_code=303)

    locked_until = row["locked_until"]
    if locked_until:
        try:
            if datetime.fromisoformat(locked_until) > datetime.now(timezone.utc):
                audit_event(conn, request, "login_locked", "recruiter", row["id"], actor=row["id"], result="blocked")
                conn.commit()
                return RedirectResponse("/recruiter/login?error=locked", status_code=303)
        except ValueError:
            pass

    if not check_password(password, row["password_hash"]):
        attempts = int(row["failed_login_attempts"] or 0) + 1
        next_locked_until = None
        redirect_error = "invalid"
        if attempts >= MAX_FAILED_LOGIN_ATTEMPTS:
            next_locked_until = (datetime.now(timezone.utc) + timedelta(minutes=LOGIN_LOCKOUT_MINUTES)).isoformat()
            redirect_error = "locked"
        conn.execute(
            "update recruiters set failed_login_attempts=?, locked_until=? where id=?",
            (attempts, next_locked_until, row["id"]),
        )
        audit_event(conn, request, "login_failed", "recruiter", row["id"], actor=row["id"], result=redirect_error)
        conn.commit()
        return RedirectResponse(f"/recruiter/login?error={redirect_error}", status_code=303)

    conn.execute("update recruiters set failed_login_attempts=0, locked_until=null where id=?", (row["id"],))
    response = RedirectResponse("/jobs", status_code=303)
    token = str(uuid.uuid4())
    created = now_iso()
    conn.execute("insert into sessions values (?,?,?,?,?,?)", (token, row["id"], created, created, (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat(), request.client.host if request.client else None))
    conn.execute("delete from sessions where recruiter_id=? and id not in (select id from sessions where recruiter_id=? order by created_at desc limit 5)", (row["id"], row["id"]))
    audit_event(conn, request, "login", "session", token, actor=row["id"])
    conn.commit()
    response.set_cookie("session_id", token, httponly=True, secure=request.url.scheme == "https", samesite="lax", max_age=8 * 60 * 60)
    return response


@app.get("/recruiter/register", response_class=HTMLResponse)
def recruiter_register_page(request: Request):
    if recruiter_id(request):
        return RedirectResponse("/jobs", status_code=303)
    invite_required = bool(os.getenv("REGISTRATION_INVITE_CODE", "").strip())
    return templates.TemplateResponse(
        request=request,
        name="register.html",
        context={"error": None, "form": {}, "invite_required": invite_required},
    )


@app.post("/recruiter/register", response_class=HTMLResponse)
def recruiter_register(
    request: Request,
    full_name: str = Form(""),
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    invite_code: str = Form(""),
):
    clean_name = full_name.strip()
    clean_username = normalize_username(username)
    clean_email = normalize_email(email)
    form_data = {"full_name": clean_name, "username": clean_username, "email": clean_email}
    expected_invite = os.getenv("REGISTRATION_INVITE_CODE", "").strip()
    invite_required = bool(expected_invite)

    invite_error = None
    if invite_required and not secrets.compare_digest(invite_code.strip(), expected_invite):
        invite_error = "Mã mời đăng ký không chính xác."

    error = (
        invite_error
        or ("Vui lòng nhập họ và tên." if not clean_name else None)
        or validate_username(clean_username)
        or validate_email(clean_email)
        or validate_password_strength(password)
        or ("Mật khẩu xác nhận không khớp." if password != confirm_password else None)
    )
    conn = db()
    if not error:
        existing_user = conn.execute(
            "select id from recruiters where lower(username)=lower(?)", (clean_username,)
        ).fetchone()
        if existing_user:
            error = "Tên đăng nhập đã được sử dụng."
    if not error:
        existing_email = conn.execute(
            "select id from recruiters where email is not null and lower(email)=lower(?)", (clean_email,)
        ).fetchone()
        if existing_email:
            error = "Địa chỉ email đã được sử dụng."

    if error:
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": error, "form": form_data, "invite_required": invite_required},
            status_code=400,
        )

    rid = str(uuid.uuid4())
    now = now_iso()
    conn.execute(
        "insert into recruiters (id, username, password_hash, email, full_name, created_at, updated_at, password_changed_at) values (?,?,?,?,?,?,?,?)",
        (rid, clean_username, hash_password(password), clean_email, clean_name, now, now, now),
    )
    audit_event(conn, request, "register", "recruiter", rid, actor=rid)
    conn.commit()
    return RedirectResponse("/recruiter/login?registered=1", status_code=303)


@app.get("/recruiter/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"error": None, "notice": None, "smtp_ready": smtp_is_configured(), "email": ""},
    )


@app.post("/recruiter/forgot-password", response_class=HTMLResponse)
def forgot_password_submit(request: Request, email: str = Form(...)):
    clean_email = normalize_email(email)
    email_err = validate_email(clean_email)
    if email_err:
        return templates.TemplateResponse(
            request=request,
            name="forgot_password.html",
            context={"error": email_err, "notice": None, "smtp_ready": smtp_is_configured(), "email": clean_email},
            status_code=400,
        )

    conn = db()
    row = conn.execute(
        "select id, username, email from recruiters where email is not null and lower(email)=lower(?)",
        (clean_email,),
    ).fetchone()

    generic_notice = "Nếu địa chỉ email tồn tại trong hệ thống, liên kết đặt lại mật khẩu đã được gửi. Vui lòng kiểm tra hộp thư của bạn."
    if row is not None:
        raw_token, token_hash = generate_reset_token()
        now = now_iso()
        expires_at = (datetime.now(timezone.utc) + timedelta(minutes=RESET_TOKEN_EXPIRE_MINUTES)).isoformat()
        conn.execute(
            "update password_reset_tokens set used_at=? where recruiter_id=? and used_at is null",
            (now, row["id"]),
        )
        conn.execute(
            "insert into password_reset_tokens (token_hash, recruiter_id, expires_at, used_at, created_at) values (?,?,?,?,?)",
            (token_hash, row["id"], expires_at, None, now),
        )
        base_url = os.getenv("APP_BASE_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/")
        reset_url = f"{base_url}/recruiter/reset-password?token={raw_token}"
        try:
            sent = send_password_reset_email(row["email"], reset_url, row["username"])
        except RuntimeError as exc:
            conn.rollback()
            return templates.TemplateResponse(
                request=request,
                name="forgot_password.html",
                context={"error": str(exc), "notice": None, "smtp_ready": smtp_is_configured(), "email": clean_email},
                status_code=503,
            )
        audit_event(
            conn,
            request,
            "password_reset_requested",
            "recruiter",
            row["id"],
            actor=row["id"],
            result="sent" if sent else "smtp_unconfigured",
        )
        conn.commit()
        if not sent:
            return templates.TemplateResponse(
                request=request,
                name="forgot_password.html",
                context={
                    "error": "Hệ thống chưa cấu hình máy chủ email (SMTP_HOST). Vui lòng cấu hình biến môi trường SMTP để gửi email đặt lại mật khẩu.",
                    "notice": None,
                    "smtp_ready": False,
                    "email": clean_email,
                },
                status_code=503,
            )

    return templates.TemplateResponse(
        request=request,
        name="forgot_password.html",
        context={"error": None, "notice": generic_notice, "smtp_ready": smtp_is_configured(), "email": ""},
    )


def _valid_reset_token_row(conn: sqlite3.Connection, raw_token: str):
    if not raw_token or not raw_token.strip():
        return None
    row = conn.execute(
        "select token_hash, recruiter_id, expires_at, used_at from password_reset_tokens where token_hash=?",
        (hash_token(raw_token.strip()),),
    ).fetchone()
    if row is None or row["used_at"]:
        return None
    try:
        if datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc):
            return None
    except ValueError:
        return None
    return row


@app.get("/recruiter/reset-password", response_class=HTMLResponse)
def reset_password_page(request: Request, token: str = ""):
    conn = db()
    valid_row = _valid_reset_token_row(conn, token)
    return templates.TemplateResponse(
        request=request,
        name="reset_password.html",
        context={
            "token": token,
            "token_valid": valid_row is not None,
            "error": None if valid_row is not None else "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn.",
        },
        status_code=200 if valid_row is not None else 400,
    )


@app.post("/recruiter/reset-password", response_class=HTMLResponse)
def reset_password_submit(
    request: Request,
    token: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
):
    conn = db()
    token_row = _valid_reset_token_row(conn, token)
    if token_row is None:
        return templates.TemplateResponse(
            request=request,
            name="reset_password.html",
            context={"token": "", "token_valid": False, "error": "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã hết hạn."},
            status_code=400,
        )

    error = validate_password_strength(new_password) or (
        "Mật khẩu xác nhận không khớp." if new_password != confirm_password else None
    )
    if error:
        return templates.TemplateResponse(
            request=request,
            name="reset_password.html",
            context={"token": token, "token_valid": True, "error": error},
            status_code=400,
        )

    now = now_iso()
    rid = token_row["recruiter_id"]
    conn.execute(
        "update recruiters set password_hash=?, password_changed_at=?, updated_at=?, failed_login_attempts=0, locked_until=null where id=?",
        (hash_password(new_password), now, now, rid),
    )
    conn.execute("update password_reset_tokens set used_at=? where token_hash=?", (now, token_row["token_hash"]))
    conn.execute("delete from sessions where recruiter_id=?", (rid,))
    audit_event(conn, request, "password_reset_completed", "recruiter", rid, actor=rid)
    conn.commit()
    return RedirectResponse("/recruiter/login?reset=1", status_code=303)


@app.get("/account", response_class=HTMLResponse)
def account_page(request: Request):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    recruiter = conn.execute(
        "select id, username, email, full_name, created_at, password_changed_at from recruiters where id=?",
        (rid,),
    ).fetchone()
    if recruiter is None:
        return RedirectResponse("/logout", status_code=303)
    active_sessions = conn.execute(
        "select count(*) from sessions where recruiter_id=?", (rid,)
    ).fetchone()[0]
    audit_rows = conn.execute(
        "select action, object_type, result, ip, created_at from audit_events where actor=? order by created_at desc limit 20",
        (rid,),
    ).fetchall()
    return templates.TemplateResponse(
        request=request,
        name="account.html",
        context={
            "recruiter": dict(recruiter),
            "active_sessions": active_sessions,
            "audit_events": [dict(r) for r in audit_rows],
            "display_datetime": display_datetime,
            "profile_error": None,
            "profile_notice": "Đã cập nhật thông tin tài khoản." if request.query_params.get("profile_saved") == "1" else None,
            "password_error": None,
            "password_notice": "Đổi mật khẩu thành công. Các phiên đăng nhập trên thiết bị khác đã được đăng xuất." if request.query_params.get("password_changed") == "1" else None,
        },
    )


@app.post("/account/profile", response_class=HTMLResponse)
def account_update_profile(
    request: Request,
    full_name: str = Form(""),
    email: str = Form(""),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    recruiter = conn.execute(
        "select id, username, email, full_name, created_at, password_changed_at from recruiters where id=?",
        (rid,),
    ).fetchone()
    if recruiter is None:
        return RedirectResponse("/logout", status_code=303)

    clean_name = full_name.strip()
    clean_email = normalize_email(email) if email.strip() else ""
    error = None
    if not clean_name:
        error = "Vui lòng nhập họ và tên."
    elif clean_email:
        error = validate_email(clean_email)
        if not error:
            dup = conn.execute(
                "select id from recruiters where email is not null and lower(email)=lower(?) and id != ?",
                (clean_email, rid),
            ).fetchone()
            if dup:
                error = "Địa chỉ email này đã được sử dụng bởi tài khoản khác."

    if error:
        active_sessions = conn.execute("select count(*) from sessions where recruiter_id=?", (rid,)).fetchone()[0]
        recruiter_view = dict(recruiter)
        recruiter_view["full_name"] = clean_name
        recruiter_view["email"] = clean_email
        return templates.TemplateResponse(
            request=request,
            name="account.html",
            context={
                "recruiter": recruiter_view,
                "active_sessions": active_sessions,
                "display_datetime": display_datetime,
                "profile_error": error,
                "profile_notice": None,
                "password_error": None,
                "password_notice": None,
            },
            status_code=400,
        )

    conn.execute(
        "update recruiters set full_name=?, email=?, updated_at=? where id=?",
        (clean_name, clean_email or None, now_iso(), rid),
    )
    audit_event(conn, request, "profile_update", "recruiter", rid, actor=rid)
    conn.commit()
    return RedirectResponse("/account?profile_saved=1", status_code=303)


@app.post("/account/password", response_class=HTMLResponse)
def account_change_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    recruiter = conn.execute(
        "select id, username, email, full_name, password_hash, created_at, password_changed_at from recruiters where id=?",
        (rid,),
    ).fetchone()
    if recruiter is None:
        return RedirectResponse("/logout", status_code=303)

    error = None
    if not check_password(current_password, recruiter["password_hash"]):
        error = "Mật khẩu hiện tại không chính xác."
    elif current_password == new_password:
        error = "Mật khẩu mới phải khác mật khẩu hiện tại."
    else:
        error = validate_password_strength(new_password) or (
            "Mật khẩu xác nhận không khớp." if new_password != confirm_password else None
        )

    if error:
        active_sessions = conn.execute("select count(*) from sessions where recruiter_id=?", (rid,)).fetchone()[0]
        return templates.TemplateResponse(
            request=request,
            name="account.html",
            context={
                "recruiter": dict(recruiter),
                "active_sessions": active_sessions,
                "display_datetime": display_datetime,
                "profile_error": None,
                "profile_notice": None,
                "password_error": error,
                "password_notice": None,
            },
            status_code=400,
        )

    now = now_iso()
    current_token = request.cookies.get("session_id")
    conn.execute(
        "update recruiters set password_hash=?, password_changed_at=?, updated_at=?, failed_login_attempts=0, locked_until=null where id=?",
        (hash_password(new_password), now, now, rid),
    )
    if current_token:
        conn.execute("delete from sessions where recruiter_id=? and id != ?", (rid, current_token))
    audit_event(conn, request, "password_change", "recruiter", rid, actor=rid)
    conn.commit()
    return RedirectResponse("/account?password_changed=1", status_code=303)


@app.get("/logout")
@app.post("/logout")
def logout(request: Request):
    token = request.cookies.get("session_id")
    conn = db()
    if token:
        row = conn.execute("select recruiter_id from sessions where id=?", (token,)).fetchone()
        if row:
            audit_event(conn, request, "logout", "session", token, actor=row["recruiter_id"])
        conn.execute("delete from sessions where id=?", (token,))
        conn.commit()
    response = RedirectResponse("/recruiter/login", status_code=303)
    response.delete_cookie("session_id")
    return response


@app.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    if close_expired_jobs(conn):
        conn.commit()
    rows = conn.execute("select * from jobs where recruiter_id=? order by coalesce(last_opened_at, open_at) desc, id desc", (rid,)).fetchall()
    rows = [
        {
            **dict(row),
            "description": job_description_for_display(row["description"], parse_json(row["jd_input"], {})),
            "chips": extract_job_chips(row),
        }
        for row in rows
    ]

    sub_count_rows = conn.execute("select job_id, count(*) from submissions where is_superseded=0 group by job_id").fetchall()
    sub_counts = {r[0]: r[1] for r in sub_count_rows}

    open_jobs_list = [r for r in rows if r["status"] == "open"]
    draft_jobs = [r for r in rows if r["status"] == "draft"]
    closed_jobs = [r for r in rows if r["status"] == "closed"]
    archived_jobs = [r for r in rows if r["status"] == "archived"]

    counts = {
        "active": len(open_jobs_list),
        "draft": len(draft_jobs),
        "closed": len(closed_jobs),
        "archived": len(archived_jobs),
        "total": len(rows),
        "submissions": sum(sub_counts.get(r["id"], 0) for r in rows)
    }
    return templates.TemplateResponse(
        request=request,
        name="jobs.html",
        context={
            "jobs": rows,
            "counts": counts,
            "sub_counts": sub_counts,
            "display_date": display_date,
            "default_weights": DEFAULT_WEIGHTS,
            **recruiter_nav_context(conn, rid),
        },
    )


def recruiter_nav_context(conn: sqlite3.Connection, rid: str) -> dict[str, str]:
    rec = conn.execute("select username, full_name from recruiters where id=?", (rid,)).fetchone()
    display_name = ((rec["full_name"] or "").strip() or rec["username"]) if rec else "Nhà tuyển dụng"
    initial = display_name[0].upper() if display_name else "R"
    return {
        "recruiter_display_name": display_name,
        "recruiter_initial": initial,
    }


def round_form_context(request, conn, source, *, values=None, error=None):
    jd = parse_json(source["jd_input"], {})
    group = conn.execute("select base_title,next_round from recruitment_round_groups where id=?", (source["recruitment_group_id"],)).fetchone() if source["recruitment_group_id"] else None
    return {"request": request, "source": source, "round_number": group["next_round"] if group else 2,
            "base_title": group["base_title"] if group else source["title"],
            "active": active_criteria(jd["normalized"].get("requirements")),
            "weights": parse_json(source["scoring_weights"], {}) or jd["normalized"]["weights"],
            "can_publish": jd.get("validation_status") == "valid" and bool(source["jd_confirmed"]) and jd_is_publishable(jd["normalized"]),
            "values": values or {}, "error": error, "max_submissions": MAX_SUBMISSIONS_PER_JOB}


@app.get("/jobs/{job_id}/new-round", response_class=HTMLResponse)
def new_round_form(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    source = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if source is None:
        return HTMLResponse("Not found", status_code=404)
    if not isinstance(parse_json(source["jd_input"], {}).get("normalized"), dict):
        return HTMLResponse("Cần trích JD nguồn trước khi tạo đợt mới.", status_code=409)
    return templates.TemplateResponse(request, "job_round.html", round_form_context(request, conn, source))


@app.post("/jobs/{job_id}/new-round")
async def new_round_create(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    source = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if source is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(source["jd_input"], {})
    if not isinstance(jd.get("normalized"), dict):
        return HTMLResponse("Cần trích JD nguồn trước khi tạo đợt mới.", status_code=409)
    form = await request.form()
    values = {key: str(value) for key, value in form.items()}
    try:
        if values.get("status") not in {"draft", "open"}:
            raise ValueError("Chọn trạng thái Bản nháp hoặc Đang tuyển.")
        status = values["status"]
        context = round_form_context(request, conn, source)
        if status == "open" and not context["can_publish"]:
            raise ValueError("JD nguồn chưa được xác nhận hoặc còn lỗi chặn. Chỉ có thể tạo bản nháp.")
        weights = parse_weight_percentages({key: values.get(f"weight_{key}", "") for key in WEIGHT_CRITERIA}, context["active"])
        start = local_datetime_iso(values.get("open_at", ""))
        end = local_datetime_iso(values.get("close_at", ""))
        if end and _parse_utc_datetime(end) <= _parse_utc_datetime(start or now_iso()):
            raise ValueError("Hạn nhận CV phải sau thời điểm bắt đầu nhận CV.")
        limit = int(values["max_submissions"]) if values.get("max_submissions", "").strip() else None
        if limit is not None and not 1 <= limit <= MAX_SUBMISSIONS_PER_JOB:
            raise ValueError(f"Số CV tối đa phải từ 1 đến {MAX_SUBMISSIONS_PER_JOB}.")
        if status == "open" and end and is_job_expired(end):
            raise ValueError("Hạn nhận CV của đợt mới phải ở tương lai.")
        version, expected_round = int(values.get("source_version", "0")), int(values.get("round_number", "0"))
        new_id = create_round(conn, source, expected_version=version, expected_round=expected_round,
                              recruiter=rid, weights=weights, status=status, open_at=start or (now_iso() if status == "open" else None),
                              close_at=end, max_submissions=limit, timestamp=now_iso(),
                              opened_at=opened_timestamp(start) if status == "open" else None)
        audit_event(conn, request, "job_round_create", "job", new_id, actor=rid, result=f"source:{job_id}")
        conn.commit()
    except (ValueError, TypeError) as exc:
        conn.rollback()
        context = round_form_context(request, conn, source, values=values, error=str(exc))
        return templates.TemplateResponse(request, "job_round.html", context, status_code=409 if isinstance(exc, RoundConflict) else 400)
    return RedirectResponse(f"/jobs/{new_id}", status_code=303)


@app.post("/jobs")
async def create_job(
    request: Request,
    title: str = Form(""), description: str = Form(""), role: str = Form(""),
    skills: str = Form(""), tools: str = Form(""), min_years_experience: str = Form(""),
    education: str = Form(""), certifications: str = Form(""), languages: str = Form(""),
    input_mode: str = Form("structured"), jd_text: str = Form(""),
    status: str = Form(""), open_at: str = Form(""), close_at: str = Form(""),
    max_submissions: str = Form(""),
    confirm_jd: str = Form(""), jd_file: UploadFile | None = File(None),
    weight_experience: str = Form(""), weight_skills: str = Form(""),
    weight_tools: str = Form(""), weight_education: str = Form(""),
    weight_certifications: str = Form(""), weight_languages: str = Form(""),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    if not status:
        status = "open" if confirm_jd in {"on", "1", "true"} else "draft"
    if status not in JOB_STATUSES or input_mode not in {"structured", "text"}:
        return HTMLResponse("Invalid job status", status_code=400)
    weight_inputs = {
        "experience": weight_experience, "skills": weight_skills, "tools": weight_tools,
        "education": weight_education, "certifications": weight_certifications,
        "languages": weight_languages,
    }
    has_custom_weights = any(str(value).strip() for value in weight_inputs.values())
    weights = dict(DEFAULT_WEIGHTS)
    try:
        open_at = local_datetime_iso(open_at)
        close_at = local_datetime_iso(close_at)
        if open_at and close_at and datetime.fromisoformat(close_at) <= datetime.fromisoformat(open_at):
            return HTMLResponse("Hạn chót nhận CV phải sau thời điểm bắt đầu nhận CV.", status_code=400)
        if max_submissions and (int(max_submissions) < 1 or int(max_submissions) > MAX_SUBMISSIONS_PER_JOB):
            raise ValueError("max_submissions")
    except ValueError:
        return HTMLResponse("Invalid job settings", status_code=400)
    conn = db()
    jid = str(uuid.uuid4())
    file_name, file_text = None, ""
    if input_mode == "text" and jd_file and jd_file.filename:
        suffix = Path(jd_file.filename).suffix.lower()
        if suffix not in {".txt", ".md", ".json"}:
            return HTMLResponse("JD chỉ nhận .txt, .md hoặc .json", status_code=400)
        raw_file = await jd_file.read(2 * 1024 * 1024 + 1)
        try:
            file_text = raw_file.decode("utf-8-sig")
        except UnicodeDecodeError:
            return HTMLResponse("JD file must be UTF-8", status_code=400)
        if len(file_text.encode("utf-8")) > 2 * 1024 * 1024:
            return HTMLResponse("JD vượt quá 2MB", status_code=400)
        if suffix == ".json":
            try:
                json.loads(file_text)
            except json.JSONDecodeError as exc:
                return HTMLResponse(f"JD JSON không hợp lệ: {exc.msg}", status_code=400)
        file_name = jd_file.filename
    if input_mode == "text" and jd_text.strip() and file_text:
        return HTMLResponse("Choose pasted JD or JD file, not both", status_code=400)
    raw_text = file_text or jd_text.strip()
    if input_mode == "structured" and not title.strip():
        return HTMLResponse("Job title is required", status_code=400)
    if input_mode == "text" and not raw_text:
        return HTMLResponse("Paste a JD or select a JD file", status_code=400)
    fields = {
        "role": role.strip(), "skills": [x.strip() for x in skills.split(",") if x.strip()],
        "tools": [x.strip() for x in tools.split(",") if x.strip()],
        "min_years_experience": min_years_experience.strip() or None,
        "education": [x.strip() for x in education.split(",") if x.strip()],
        "certifications": [x.strip() for x in certifications.split(",") if x.strip()],
        "languages": [x.strip() for x in languages.split(",") if x.strip()],
    }
    source_type = "structured" if input_mode == "structured" else ("json" if file_name and Path(file_name).suffix.lower() == ".json" else "text")
    normalized = None
    validation_status = "valid"
    validation_error = None
    try:
        if input_mode == "structured":
            normalized = normalized_jd_preview(title, fields, "", source_type)
        elif source_type == "json":
            normalized = normalize_jd_json(json.loads(raw_text))
        else:
            normalized = await asyncio.to_thread(normalize_jd_text, raw_text)
    except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
        validation_status = "blocked"
        validation_error = str(exc)
    if normalized and not jd_is_publishable(normalized):
        validation_status = "blocked"
        validation_error = "JD v2 có cảnh báo chặn. Hãy sửa yêu cầu và trích lại trước khi mở job."
    if normalized:
        active = active_criteria(normalized.get("requirements"))
        try:
            weights = parse_weight_percentages(weight_inputs, active) if has_custom_weights else equal_active_weights(normalized.get("requirements"))
        except ValueError as exc:
            return HTMLResponse(f"Invalid job weights: {exc}", status_code=400)
        normalized["weights"] = weights
    if normalized:
        title = title.strip() or str(normalized["job_profile"]["title"])
    if not title.strip():
        title = "JD đang chờ chuẩn hóa"
    if input_mode == "text" and not description.strip():
        description = raw_text[:600]
    if validation_status != "valid":
        status = "draft"
    jd_confirmed = 1 if ((confirm_jd in {"on", "1", "true"} or status == "open") and normalized and jd_is_publishable(normalized)) else 0
    jd_input = {"source_type": source_type, "file_name": file_name, "raw_text": raw_text if input_mode == "text" else "", "fields": fields if input_mode == "structured" else {}, "normalized": normalized, "validation_status": validation_status, "validation_error": validation_error, "confirmed": bool(jd_confirmed)}
    if status == "open" and not open_at:
        open_at = now_iso()
    if status == "open" and not jd_confirmed:
        status = "draft"
        open_at = None
    if status == "open" and is_job_expired(close_at):
        status = "closed"
    conn.execute("insert into jobs (id,recruiter_id,title,description,jd_input,status,open_at,close_at,last_opened_at,max_submissions,scoring_weights,jd_confirmed) values (?,?,?,?,?,?,?,?,?,?,?,?)", (jid, rid, title.strip(), description.strip(), json.dumps(jd_input, ensure_ascii=False), status, open_at, close_at, opened_timestamp(open_at) if status == "open" else None, int(max_submissions) if max_submissions else None, json.dumps(weights), jd_confirmed))
    if normalized:
        source_snapshot = json.dumps({"title": title.strip(), "description": description.strip(), "jd_input": jd_input}, ensure_ascii=False)
        conn.execute("insert into jd_versions (id,job_id,version,normalized_json,source_json,created_at,created_by) values (?,?,?,?,?,?,?)", (f"{jid}:v1", jid, 1, json.dumps(normalized, ensure_ascii=False), source_snapshot, now_iso(), rid))
    audit_event(conn, request, "job_create", "job", jid, actor=rid)
    conn.commit()
    return RedirectResponse(f"/jobs/{jid}", status_code=303)


@app.post("/jobs/{job_id}/status")
def update_job_status(request: Request, job_id: str, status: str = Form(...), return_to: Optional[str] = Form(None)):
    rid = recruiter_id(request)
    if not rid or status not in JOB_STATUSES:
        return HTMLResponse("Invalid request", status_code=400)
    conn = db()
    job = conn.execute("select jd_input,status,open_at,close_at,jd_confirmed from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(job["jd_input"], {})
    if status == "open" and (jd.get("validation_status") != "valid" or not job["jd_confirmed"] or not jd_is_publishable(jd.get("normalized"))):
        return HTMLResponse("JD must be reviewed and confirmed before publishing", status_code=409)
    if status == "open" and is_job_expired(job["close_at"]):
        return HTMLResponse("Hạn nộp hồ sơ đã qua. Vui lòng cập nhật hoặc xóa hạn nộp trước khi mở lại tuyển dụng.", status_code=409)
    if status == "open" and job["status"] != "open":
        opened = now_iso()
        conn.execute("update jobs set status=?,open_at=?,last_opened_at=?,version=version+1,updated_at=?,updated_by=? where id=? and recruiter_id=?", (status, opened, opened, now_iso(), rid, job_id, rid))
    else:
        conn.execute("update jobs set status=?,version=version+1,updated_at=?,updated_by=? where id=? and recruiter_id=?", (status, now_iso(), rid, job_id, rid))
    audit_event(conn, request, "job_publish" if status == "open" else f"job_{status}", "job", job_id, actor=rid)
    conn.commit()
    target_url = return_to if isinstance(return_to, str) else None
    if target_url and target_url.startswith("/"):
        return RedirectResponse(target_url, status_code=303)
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.post("/jobs/{job_id}/delete")
def delete_job(request: Request, job_id: str):
    """Permanently delete a job owned by the signed-in recruiter.

    When ``ALLOW_CASCADE_JOB_DELETE`` is enabled (temporary testing helper),
    all candidate submissions, tokens, reveal audits, and stored artifacts
    belonging to the job are also permanently removed.
    """
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)

    conn = db()
    job = conn.execute(
        "select id from jobs where id=? and recruiter_id=?", (job_id, rid)
    ).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)

    submission_rows = conn.execute(
        "select id, path, anonymized_path, extracted_path from submissions where job_id=?",
        (job_id,),
    ).fetchall()
    if submission_rows and not ALLOW_CASCADE_JOB_DELETE:
        return HTMLResponse(
            "Không thể xóa Job đã có hồ sơ ứng viên. Hãy xóa từng hồ sơ trước.",
            status_code=409,
        )

    artifacts: list[str | None] = []
    if submission_rows:
        for row in submission_rows:
            artifacts.extend((row["path"], row["anonymized_path"], row["extracted_path"]))
        conn.execute(
            "delete from candidate_access_tokens where submission_id in (select id from submissions where job_id=?)",
            (job_id,),
        )
        conn.execute(
            "delete from contact_reveal_audits where submission_id in (select id from submissions where job_id=?)",
            (job_id,),
        )
        conn.execute("delete from submissions where job_id=?", (job_id,))

    conn.execute("delete from jd_versions where job_id=?", (job_id,))
    conn.execute("delete from jobs where id=? and recruiter_id=?", (job_id, rid))
    # Keep a minimal audit record without retaining the job content.
    audit_event(
        conn,
        request,
        "job_delete",
        "job",
        job_id,
        actor=rid,
        result="cascade_deleted" if submission_rows else "requested",
    )
    conn.commit()
    if artifacts:
        delete_runtime_artifacts(*artifacts)
    return RedirectResponse("/jobs", status_code=303)


@app.post("/jobs/{job_id}/confirm-jd")
def confirm_jd(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute("select jd_input,version from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(row["jd_input"], {})
    if not isinstance(jd, dict) or jd.get("validation_status") != "valid" or not jd.get("normalized") or not jd_is_publishable(jd.get("normalized")):
        return HTMLResponse("JD must be valid before confirmation", status_code=409)
    jd["confirmed"] = True
    updated = conn.execute("update jobs set jd_input=?,jd_confirmed=1,version=version+1,updated_at=?,updated_by=? where id=? and recruiter_id=? and version=?", (json.dumps(jd, ensure_ascii=False), now_iso(), rid, job_id, rid, row["version"]))
    if updated.rowcount != 1:
        return HTMLResponse("JD này vừa được sửa bởi người khác, hãy tải lại để xem bản mới", status_code=409)
    audit_event(conn, request, "confirm_jd", "job", job_id, actor=rid)
    conn.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    if close_expired_jobs(conn, job_id=job_id):
        conn.commit()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    submissions = conn.execute(
        """select s.*,
            (select d.id from submissions d
             where d.job_id=s.job_id and d.file_sha256=s.file_sha256
               and d.id<>s.id and d.email_hash<>s.email_hash and d.is_superseded=0
             order by d.created_at desc, d.id desc limit 1) as duplicate_submission_id,
            (select d.created_at from submissions d
             where d.job_id=s.job_id and d.file_sha256=s.file_sha256
               and d.id<>s.id and d.email_hash<>s.email_hash and d.is_superseded=0
             order by d.created_at desc, d.id desc limit 1) as duplicate_created_at
            from submissions s
            where s.job_id=? and s.is_superseded=0
            order by coalesce(s.score,-1) desc, s.created_at desc, s.id desc""",
        (job_id,),
    ).fetchall()
    context = job_context(job, submissions)
    total_submission_count = conn.execute(
        "select count(*) from submissions where job_id=?", (job_id,)
    ).fetchone()[0]
    context["total_submission_count"] = total_submission_count
    context["can_delete_job"] = ALLOW_CASCADE_JOB_DELETE or (total_submission_count == 0)
    context.update(recruiter_nav_context(conn, rid))
    return templates.TemplateResponse(request=request, name="job.html", context=context)


@app.get("/jobs/{job_id}/normalized-json")
def download_normalized_jd(request: Request, job_id: str):
    """Download the current normalized JD without exposing the original source text."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    job = db().execute(
        "select jd_input from jobs where id=? and recruiter_id=?", (job_id, rid)
    ).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    jd_input = parse_json(job["jd_input"], {})
    normalized = jd_input.get("normalized") if isinstance(jd_input, dict) else None
    if not isinstance(normalized, dict):
        return HTMLResponse("Normalized JD is not available", status_code=404)
    filename = f"normalized-jd-{job_id[:8]}.json"
    return JSONResponse(
        content=normalized,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/jobs/{job_id}/edit", response_class=HTMLResponse)
def edit_job_page(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    job = db().execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    return RedirectResponse(f"/jobs/{job_id}?view=advanced#job-advanced-settings", status_code=303)


@app.post("/jobs/{job_id}/edit")
async def edit_job(
    request: Request, job_id: str, title: str = Form(...), description: str = Form(""),
    role: str = Form(""), skills: str = Form(""), tools: str = Form(""),
    min_years_experience: str = Form(""), education: str = Form(""),
    certifications: str = Form(""), languages: str = Form(""), jd_text: str = Form(""),
    open_at: str = Form(""), close_at: str = Form(""), max_submissions: str = Form(""),
    confirm_jd: str = Form(""),
    weight_experience: str = Form(""), weight_skills: str = Form(""),
    weight_tools: str = Form(""), weight_education: str = Form(""),
    weight_certifications: str = Form(""), weight_languages: str = Form(""),
    version: int | None = Form(None),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    version = version or int(job["version"] or 1)
    jd = parse_json(job["jd_input"], {})
    weight_inputs = {
        "experience": weight_experience, "skills": weight_skills, "tools": weight_tools,
        "education": weight_education, "certifications": weight_certifications,
        "languages": weight_languages,
    }
    current_normalized = jd.get("normalized") if isinstance(jd.get("normalized"), dict) else {}
    current_active = active_criteria(current_normalized.get("requirements")) if isinstance(current_normalized, dict) else []
    provided_weight_keys = {k for k, v in weight_inputs.items() if str(v).strip()}
    has_custom_weights = bool(provided_weight_keys)
    try:
        start = local_datetime_iso(open_at)
        end = local_datetime_iso(close_at)
        if start and end and datetime.fromisoformat(end) <= datetime.fromisoformat(start):
            return HTMLResponse("Hạn chót nhận CV phải sau thời điểm bắt đầu nhận CV.", status_code=400)
        limit = int(max_submissions) if max_submissions else None
        if limit is not None and not 1 <= limit <= MAX_SUBMISSIONS_PER_JOB:
            raise ValueError("Invalid limits")
        active_submission_count = conn.execute(
            "select count(*) from submissions where job_id=? and is_superseded=0",
            (job_id,),
        ).fetchone()[0]
        if limit is not None and limit < active_submission_count:
            return HTMLResponse(
                f"Số CV tối đa không thể nhỏ hơn số hồ sơ đã nhận ({active_submission_count}).",
                status_code=400,
            )
        if has_custom_weights:
            weights = parse_weight_percentages(weight_inputs, current_active)
        else:
            weights = equal_active_weights(current_normalized.get("requirements"))
    except ValueError as exc:
        return HTMLResponse(f"Invalid job settings: {exc}", status_code=400)
    fields = {"role": role.strip(), "skills": [x.strip() for x in skills.split(",") if x.strip()], "tools": [x.strip() for x in tools.split(",") if x.strip()], "min_years_experience": min_years_experience or None, "education": [x.strip() for x in education.split(",") if x.strip()], "certifications": [x.strip() for x in certifications.split(",") if x.strip()], "languages": [x.strip() for x in languages.split(",") if x.strip()]}
    jd_confirmed = int(job["jd_confirmed"] or 0)
    if jd.get("source_type") == "structured":
        normalized = normalized_jd_preview(title, fields, "", "structured")
        new_active = active_criteria(normalized.get("requirements"))
        if not has_custom_weights or (new_active != current_active and provided_weight_keys != set(WEIGHT_CRITERIA)):
            weights = equal_active_weights(normalized.get("requirements"))
        jd.update(fields=fields, normalized=normalized, validation_status="valid", validation_error=None)
        jd_confirmed = 1
    elif jd_text.strip() and (jd_text.strip() != jd.get("raw_text") or jd.get("validation_status") != "valid"):
        jd["raw_text"] = jd_text.strip()
        jd_confirmed = 0
        try:
            normalized = (
                normalize_jd_json(json.loads(jd_text.strip()))
                if jd.get("source_type") == "json"
                else await asyncio.to_thread(
                    normalize_jd_text,
                    jd_text.strip(),
                    fallback_title=title.strip() or None,
                )
            )
            new_active = active_criteria(normalized.get("requirements"))
            if not has_custom_weights or (new_active != current_active and provided_weight_keys != set(WEIGHT_CRITERIA)):
                weights = equal_active_weights(normalized.get("requirements"))
            jd.update(normalized=normalized, validation_status="valid", validation_error=None)
        except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
            jd.update(normalized=None, validation_status="blocked", validation_error=str(exc))
    if not jd_is_publishable(jd.get("normalized")):
        jd.update(validation_status="blocked", validation_error="JD v2 có cảnh báo chặn; cần sửa và trích lại.")
        jd_confirmed = 0
    if confirm_jd and jd.get("validation_status") == "valid":
        jd_confirmed = 1
    if isinstance(jd.get("normalized"), dict):
        jd["normalized"]["weights"] = weights
    jd["confirmed"] = bool(jd_confirmed)
    status = job["status"] if jd.get("validation_status") == "valid" and jd_confirmed else "draft"
    if status == "open" and is_job_expired(end):
        status = "closed"
    if status == "open" and not start:
        start = now_iso()
    opened = job["last_opened_at"]
    if status == "open" and start != job["open_at"]:
        opened = opened_timestamp(start)
    has_submissions = conn.execute("select 1 from submissions where job_id=? limit 1", (job_id,)).fetchone() is not None
    next_jd_version = int(job["jd_version"] or 1) + (1 if has_submissions and jd.get("normalized") else 0)
    updated = conn.execute("update jobs set title=?,description=?,jd_input=?,status=?,open_at=?,close_at=?,last_opened_at=?,max_submissions=?,scoring_weights=?,jd_version=?,jd_confirmed=?,version=version+1,updated_at=?,updated_by=? where id=? and recruiter_id=? and version=?", (title.strip(), description.strip(), json.dumps(jd, ensure_ascii=False), status, start, end, opened, limit, json.dumps(weights), next_jd_version, jd_confirmed, now_iso(), rid, job_id, rid, version))
    if updated.rowcount != 1:
        return HTMLResponse("JD này vừa được sửa bởi người khác, hãy tải lại để xem bản mới", status_code=409)
    if jd.get("normalized"):
        source_snapshot = json.dumps({"title": title.strip(), "description": description.strip(), "jd_input": jd}, ensure_ascii=False)
        conn.execute(
            "insert into jd_versions (id,job_id,version,normalized_json,source_json,created_at,created_by) values (?,?,?,?,?,?,?) "
            "on conflict(id) do update set job_id=excluded.job_id, version=excluded.version, normalized_json=excluded.normalized_json, "
            "source_json=excluded.source_json, created_at=excluded.created_at, created_by=excluded.created_by",
            (f"{job_id}:v{next_jd_version}", job_id, next_jd_version, json.dumps(jd["normalized"], ensure_ascii=False), source_snapshot, now_iso(), rid),
        )
    audit_event(conn, request, "job_edit", "job", job_id, actor=rid)
    conn.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.post("/jobs/{job_id}/retry-jd")
async def retry_jd(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(job["jd_input"], {})
    if jd.get("source_type") not in {"text", "json"} or not jd.get("raw_text"):
        return HTMLResponse("No JD text to retry", status_code=400)
    try:
        existing_title = str(job["title"] or "").strip()
        fallback_title = existing_title if existing_title and existing_title != "JD đang chờ chuẩn hóa" else None
        normalized = (
            normalize_jd_json(json.loads(jd["raw_text"]))
            if jd["source_type"] == "json"
            else await asyncio.to_thread(
                normalize_jd_text,
                jd["raw_text"],
                weights=DEFAULT_WEIGHTS,
                fallback_title=fallback_title,
            )
        )
        weights = equal_active_weights(normalized.get("requirements"))
        normalized["weights"] = weights
        publishable = jd_is_publishable(normalized)
        jd.update(normalized=normalized, validation_status="valid" if publishable else "blocked",
                  validation_error=None if publishable else "JD v2 có cảnh báo chặn; cần sửa và trích lại.", confirmed=publishable)
        title = existing_title if fallback_title or job["recruitment_group_id"] else str(normalized["job_profile"]["title"])
        next_version = int(job["jd_version"] or 1) + 1
        updated = conn.execute(
            "update jobs set title=?,jd_input=?,scoring_weights=?,jd_confirmed=?,jd_version=?,status=?,version=version+1,updated_at=? "
            "where id=? and recruiter_id=? and version=?",
            (title, json.dumps(jd, ensure_ascii=False), json.dumps(weights), int(publishable), next_version,
             job["status"] if publishable else "draft", now_iso(), job_id, rid, job["version"]),
        )
        if updated.rowcount != 1:
            conn.rollback()
            return HTMLResponse("JD đã thay đổi trong khi trích xuất; hãy tải lại trang.", status_code=409)
        source_snapshot = json.dumps({"title": title, "description": job["description"], "jd_input": jd}, ensure_ascii=False)
        conn.execute(
            "insert into jd_versions (id,job_id,version,normalized_json,source_json,created_at,created_by) values (?,?,?,?,?,?,?)",
            (f"{job_id}:v{next_version}", job_id, next_version, json.dumps(normalized, ensure_ascii=False), source_snapshot, now_iso(), rid),
        )
    except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
        jd.update(validation_status="blocked", validation_error=str(exc), confirmed=False)
        conn.execute("update jobs set jd_input=?,status='draft',jd_confirmed=0,version=version+1,updated_at=? where id=? and version=?", (json.dumps(jd, ensure_ascii=False), now_iso(), job_id, job["version"]))
    conn.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


PHONE_REGEX = re.compile(
    r"^(?:(?:\+?84|0|\(\+?84\))[\s.-]?[235789](?:[\s.-]?\d){8,9}|\+?[1-9](?:[\s.-]?\d){8,14})$"
)
EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SUBMIT_ERROR_MESSAGES = {
    "sub_err_consent": "Consent is required",
    "sub_err_gemini": "Gemini consent is required: only the CV text after PII anonymization is sent for extraction.",
    "sub_err_contact": "Name, valid email and phone are required",
    "sub_err_email": "Valid email address is required",
    "sub_err_phone": "Valid phone number is required",
    "sub_err_file_count": "Submit exactly one CV file at a time",
    "sub_err_format": "Only PDF and DOCX are accepted",
    "sub_err_size": "File exceeds 10MB",
    "sub_err_signature": "File content does not match its extension",
    "sub_err_not_found": "Not found",
    "sub_err_closed": "Job is closed or full",
    "sub_err_quota": "Submission quota exceeded",
    "sub_err_duplicate": "Bạn đã nộp CV này rồi trong 24 giờ qua",
}


def _submit_error_response(
    request: Request,
    error_key: str,
    status_code: int,
    *,
    job_id: str | None = None,
    context_extra: dict[str, object] | None = None,
) -> HTMLResponse:
    """Render the localized submit-error page (candidate-friendly, with navigation).

    The chosen-language message is also attached to the response as ``_error_text``
    so JSON API wrappers can return a clean one-line error instead of raw HTML.
    """
    raw_message = SUBMIT_ERROR_MESSAGES.get(error_key, error_key)
    preferred = "en" if "en" in str(request.headers.get("accept-language", "")).casefold()[:12] else "vi"
    friendly = ""
    try:
        loc_path = Path(__file__).resolve().parent / "static" / "locales" / f"{preferred}.json"
        locale = json.loads(loc_path.read_text(encoding="utf-8")).get(error_key, "")
        if locale:
            friendly = locale
    except (OSError, json.JSONDecodeError):
        pass
    context: dict[str, object] = {
        "error_i18n_key": error_key,
        "error_text": friendly or raw_message,
        "raw_message": raw_message,
        "job": None,
        "job_title": "",
        **(context_extra or {}),
    }
    if job_id:
        row = db().execute("select id, title from jobs where id=?", (job_id,)).fetchone()
        if row:
            context["job"] = row
            context["job_title"] = row["title"]
    response = templates.TemplateResponse(
        request=request,
        name="submit_error.html",
        context=context,
        status_code=status_code,
        headers={"Cache-Control": "no-store"},
    )
    response._error_text = raw_message  # type: ignore[attr-defined]
    return response


@app.get("/apply/{job_id}", response_class=HTMLResponse)
def apply_page(request: Request, job_id: str):
    conn = db()
    if close_expired_jobs(conn, job_id=job_id):
        conn.commit()
    job = conn.execute("select * from jobs where id=?", (job_id,)).fetchone()
    if job is None:
        return _submit_error_response(request, "sub_err_not_found", 404)
    if not job_is_open(job):
        return templates.TemplateResponse(request=request, name="closed_job.html", context={"job": job})
    jd_input = parse_json(job["jd_input"], {})
    return templates.TemplateResponse(request=request, name="apply.html", context={
        "job": job,
        "job_display_description": job_description_for_display(job["description"], jd_input),
        "jd": jd_for_display(jd_input),
        "jd_source": jd_source_for_display(jd_input, str(job["title"] or ""), str(job["description"] or "")),
        "display_date": display_date,
        "display_datetime": display_datetime,
    })


@app.post("/submit/{job_id}")
async def submit_cv(
    job_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    consent: str = Form(...),
    contact_name: str = Form(""),
    contact_email: str = Form(""),
    contact_phone: str = Form(""),
    files: list[UploadFile] = File(...),
):
    if consent != "on":
        return _submit_error_response(request, "sub_err_consent", 400, job_id=job_id)
    # The single application consent covers anonymized extraction and recruiter contact.
    contact_name = contact_name.strip()
    contact_email = contact_email.strip().lower()
    contact_phone = contact_phone.strip()
    if not contact_name or not contact_email or not contact_phone:
        return _submit_error_response(request, "sub_err_contact", 400, job_id=job_id)
    if not EMAIL_REGEX.fullmatch(contact_email):
        return _submit_error_response(request, "sub_err_email", 400, job_id=job_id)
    if not PHONE_REGEX.match(contact_phone):
        return _submit_error_response(request, "sub_err_phone", 400, job_id=job_id)

    # 1. Pre-validate files (format, size, signature) in memory before acquiring DB lock
    validated_files = []
    for upload in files:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in {".pdf", ".docx"}:
            return _submit_error_response(request, "sub_err_format", 400, job_id=job_id)
        data = await upload.read()
        if len(data) > MAX_CV_BYTES:
            return _submit_error_response(request, "sub_err_size", 400, job_id=job_id)
        if not valid_cv_signature(data, suffix):
            return _submit_error_response(request, "sub_err_signature", 400, job_id=job_id)
        validated_files.append((upload.filename, suffix, data))

    # 2. Enter atomic critical section with SQLite BEGIN IMMEDIATE
    conn = db()
    conn.execute("BEGIN IMMEDIATE")
    try:
        if hasattr(conn, "lock_job"):
            conn.lock_job(job_id)
        job = conn.execute("select * from jobs where id=?", (job_id,)).fetchone()
        if job is None:
            conn.execute("ROLLBACK")
            return _submit_error_response(request, "sub_err_not_found", 404, job_id=job_id)
        if not job_is_open(job, conn=conn):
            if job["status"] == "open":
                conn.commit()
            else:
                conn.execute("ROLLBACK")
            return _submit_error_response(request, "sub_err_closed", 409, job_id=job_id)

        # Atomic quota check (exclude superseded records; replacing own active CV does not consume extra quota)
        submitter_email_hash = hashlib.sha256(contact_email.encode("utf-8")).hexdigest()
        existing = conn.execute(
            "select count(*) from submissions where job_id=? and is_superseded=0 and email_hash<>?",
            (job_id, submitter_email_hash),
        ).fetchone()[0]
        if job["max_submissions"] is not None and existing + len(validated_files) > job["max_submissions"]:
            conn.execute("ROLLBACK")
            return _submit_error_response(request, "sub_err_quota", 409, job_id=job_id)

        target = UPLOAD_ROOT / job_id
        target.mkdir(parents=True, exist_ok=True)
        created = now_iso()
        candidate_links = []
        created_applications = []
        written_files: list[Path] = []
        written_objects: list[str] = []

        def cleanup_written():
            for fpath in written_files:
                try:
                    fpath.unlink(missing_ok=True)
                except OSError:
                    pass
            for stored_object in written_objects:
                try:
                    FILE_STORAGE.delete(stored_object)
                except Exception:
                    pass

        batch_submission_ids: list[str] = []
        for orig_filename, suffix, data in validated_files:
            file_hash = hashlib.sha256(data).hexdigest()
            email_hash = hashlib.sha256(contact_email.encode("utf-8")).hexdigest()

            # Atomic duplicate check within BEGIN IMMEDIATE transaction
            duplicate = conn.execute(
                "select id from submissions where job_id=? and file_sha256=? and email_hash=? and created_at>=? order by created_at desc limit 1",
                (job_id, file_hash, email_hash, (datetime.now(timezone.utc) - timedelta(hours=24)).isoformat()),
            ).fetchone()
            if duplicate is not None:
                conn.execute("ROLLBACK")
                cleanup_written()
                return _submit_error_response(request, "sub_err_duplicate", 409, job_id=job_id)

            sid = str(uuid.uuid4())
            stored = target / f"{sid}{suffix}"
            if batch_submission_ids:
                placeholders = ",".join("?" for _ in batch_submission_ids)
                conn.execute(
                    f"update submissions set is_superseded=1, updated_at=? where job_id=? and email_hash=? and file_sha256<>? and is_superseded=0 and id not in ({placeholders})",
                    (now_iso(), job_id, email_hash, file_hash, *batch_submission_ids),
                )
            else:
                conn.execute(
                    "update submissions set is_superseded=1, updated_at=? where job_id=? and email_hash=? and file_sha256<>? and is_superseded=0",
                    (now_iso(), job_id, email_hash, file_hash),
                )
            batch_submission_ids.append(sid)
            stored_ref = FILE_STORAGE.store_bytes(
                data,
                f"jobs/{job_id}/submissions/{sid}/raw{suffix}",
                stored,
            )
            if FILE_STORAGE.remote:
                written_objects.append(stored_ref)
            else:
                written_files.append(stored)
            contact_json = encrypt_contact({"name": contact_name, "email": contact_email, "phone": contact_phone})
            conn.execute(
                "insert into submissions (id,job_id,filename,path,status,file_sha256,email_hash,contact_json,contact_consent,gemini_consent,jd_version_id,created_at,updated_at) values (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (sid, job_id, orig_filename or stored.name, stored_ref, "RECEIVED", file_hash, email_hash, contact_json, 1, 1, f"{job_id}:v{int(job['jd_version'] or 1)}", created, created),
            )
            raw_token = secrets.token_urlsafe(32)
            conn.execute("insert into candidate_access_tokens (token_hash,submission_id,expires_at,created_at) values (?,?,?,?)", (token_hash(raw_token), sid, (datetime.now(timezone.utc) + timedelta(days=30)).isoformat(), created))
            candidate_links.append({"token": raw_token, "submission_id": sid})
            created_applications.append({"id": sid, "filename": orig_filename or stored.name, "status": "RECEIVED", "token": raw_token})
        request.state.created_applications = created_applications
        audit_event(conn, request, "candidate_submit", "job", job_id, result="received")
        conn.commit()
    except Exception:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        cleanup_written()
        raise
    finally:
        conn.close()
    from .pipeline_worker import enqueue_submission
    for link in candidate_links:
        background_tasks.add_task(enqueue_submission, link["submission_id"], db_path=DATABASE_URL or DB_PATH, runtime=RUNTIME)
    return templates.TemplateResponse(
        request=request,
        name="submitted.html",
        context={"job": job, "candidate_links": candidate_links},
        headers={"Cache-Control": "no-store"},
    )


def comparison_context(conn, row):
    """Build the same evidence-backed view for both authorized audiences."""
    score = parse_json(row["score_json"], {})
    score = score if isinstance(score, dict) else {}
    extracted = parse_json(row["extracted_json"], {})
    matched_cv_values = set()
    matched_jd_values = set()
    unmatched_jd_values = set()
    matched_req_ids: set[str] = set()
    unmatched_req_ids: set[str] = set()
    not_evidenced_req_ids: set[str] = set()
    matched_language_evidence: list[dict[str, object]] = []
    if isinstance(score, dict):
        for requirement in score.get("requirement_results") or []:
            if not isinstance(requirement, dict):
                continue
            status = requirement.get("status")
            if status not in {"matched", "not_matched", "not_evidenced"}:
                continue
            req_id = str(requirement.get("id") or "").strip()
            if req_id:
                (matched_req_ids if status == "matched" else unmatched_req_ids).add(req_id)
                if status == "not_evidenced":
                    not_evidenced_req_ids.add(req_id)
            jd_values = matched_jd_values if status == "matched" else unmatched_jd_values
            requirement_value = requirement.get("requirement")
            if requirement_value is not None:
                jd_values.add(str(requirement_value).strip().casefold())
            for alternative in requirement.get("matched_alternatives", []) or []:
                if alternative is not None:
                    jd_values.add(str(alternative).strip().casefold())
            if status != "matched":
                continue
            for evidence in requirement.get("evidence") or []:
                if isinstance(evidence, dict):
                    value = evidence.get("value")
                    if value is not None:
                        matched_cv_values.add(str(value).strip().casefold())
                        if requirement.get("criterion") == "languages":
                            matched_language_evidence.append({
                                "value": str(value).strip(),
                                "path": evidence.get("path"),
                                "cefr": evidence.get("cefr"),
                                "proficiency": evidence.get("proficiency"),
                                "test_type": evidence.get("test_type"),
                                "score": evidence.get("score"),
                            })
    jd_version = conn.execute("select source_json, normalized_json from jd_versions where id=?", (row["jd_version_id"],)).fetchone() if row["jd_version_id"] else None
    if not jd_version and "job_id" in row.keys() and row["job_id"]:
        jd_version = conn.execute(
            "select source_json, normalized_json from jd_versions where job_id=? and created_at<=? order by version desc limit 1",
            (row["job_id"], row["created_at"] or now_iso()),
        ).fetchone() or conn.execute(
            "select source_json, normalized_json from jd_versions where job_id=? order by version asc limit 1",
            (row["job_id"],),
        ).fetchone()
    source_snapshot = parse_json(jd_version["source_json"], {}) if jd_version and jd_version["source_json"] else {}
    normalized_jd = parse_json(jd_version["normalized_json"], None) if jd_version and jd_version["normalized_json"] else None
    if isinstance(source_snapshot, dict) and isinstance(source_snapshot.get("jd_input"), dict):
        jd_source = jd_source_for_display(
            source_snapshot["jd_input"],
            str(source_snapshot.get("title") or ""),
            str(source_snapshot.get("description") or ""),
        )
        jd_source["is_version_snapshot"] = True
    elif jd_version and source_snapshot:
        jd_source = jd_source_for_display(
            source_snapshot,
            str(source_snapshot.get("title") or ""),
            str(source_snapshot.get("description") or ""),
        )
        jd_source["is_version_snapshot"] = True
    else:
        jd_input_obj = parse_json(row["jd_input"], {})
        jd_source = jd_source_for_display(jd_input_obj, str(row["title"] or ""), str(row["job_description"] or ""))
        jd_source["is_version_snapshot"] = bool(jd_version)
        if not normalized_jd and isinstance(jd_input_obj, dict):
            normalized_jd = jd_input_obj.get("normalized")

    displayed_jd = jd_for_display(normalized_jd) if normalized_jd else {}
    candidate_jd = displayed_jd.get("normalized") if isinstance(displayed_jd, dict) else None
    if isinstance(normalized_jd, dict) and isinstance(normalized_jd.get("requirements"), list):
        for raw_req in normalized_jd["requirements"]:
            if not isinstance(raw_req, dict):
                continue
            rid_val = str(raw_req.get("id") or "").strip()
            target_set = matched_jd_values if rid_val in matched_req_ids else (unmatched_jd_values if rid_val in unmatched_req_ids else None)
            if target_set is not None:
                for key in ("name", "canonical_name", "domain", "degree", "major", "language"):
                    if raw_req.get(key):
                        target_set.add(str(raw_req[key]).strip().casefold())

    normalized_jd_pretty = (
        json.dumps(normalized_jd, ensure_ascii=False, indent=2)
        if isinstance(normalized_jd, (dict, list))
        else ""
    )
    cand_dict = dict(row)
    cand_dict["filename"] = f"Ứng viên #{row['id'][:8]}"
    cand_dict["extracted_json_pretty"] = (
        json.dumps(extracted, ensure_ascii=False, indent=2)
        if isinstance(extracted, (dict, list))
        else (row["extracted_json"] or "")
    )
    extracted_summary = extraction_summary(extracted, matched_paths=matched_evidence_paths(score), matched_values=matched_cv_values)
    job_profile = candidate_jd.get("job_profile", {}) if isinstance(candidate_jd, dict) else {}
    comparison_summary = build_comparison_summary(
        extracted_summary.get("target_role"), job_profile.get("role") or job_profile.get("title"), score,
    )
    comparison_summary["experience_details"] = experience_comparisons(score, normalized_jd or {}, extracted_summary.get("work") or [])
    language_evidence: list[dict[str, object]] = []
    displayed_languages: set[str] = set()
    for language_item in extracted_summary.get("language_items", []):
        label = language_item["label"]
        if not isinstance(label, str) or not label.strip():
            continue
        value = label.split(" · ", 1)[0].strip()
        mentions = language_mentions(value)
        displayed_languages.add(mentions[0][0].casefold() if mentions else value.casefold())
        language_evidence.append({"label": label, "path": language_item["path"], "matched": language_item["matched"]})
    for evidence in matched_language_evidence:
        value = str(evidence["value"] or "").strip()
        mentions = language_mentions(value)
        language_key = mentions[0][0].casefold() if mentions else value.casefold()
        if not value or language_key in displayed_languages:
            continue
        details = [
            str(evidence[key]).strip()
            for key in ("cefr", "proficiency", "test_type", "score")
            if evidence.get(key) not in (None, "")
        ]
        language_evidence.append({"label": " · ".join([value, *details]), "path": evidence.get("path"), "matched": True})
        displayed_languages.add(language_key)
    return {"comparison_links": comparison_links(score), "candidate": cand_dict, "score": score if isinstance(score, dict) else {}, "extracted": extracted_summary, "extracted_raw": extracted if isinstance(extracted, dict) else {}, "language_evidence": language_evidence, "comparison_summary": comparison_summary, "candidate_jd": candidate_jd, "normalized_jd": normalized_jd, "normalized_jd_pretty": normalized_jd_pretty, "matched_cv_values": matched_cv_values, "matched_jd_values": sorted(matched_jd_values), "unmatched_jd_values": sorted(unmatched_jd_values), "matched_req_ids": sorted(matched_req_ids), "unmatched_req_ids": sorted(unmatched_req_ids), "not_evidenced_req_ids": sorted(not_evidenced_req_ids), "jd_source": jd_source}


@app.get("/candidates/{submission_id}", response_class=HTMLResponse)
def candidate_detail(request: Request, submission_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute("select submissions.*, jobs.title, jobs.description as job_description, jobs.jd_input, jobs.id as job_id from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    total = conn.execute("select count(*) from submissions where job_id=? and is_superseded=0 and score is not null", (row["job_id"],)).fetchone()[0]
    rank = None if row["score"] is None else conn.execute("select count(*) from submissions where job_id=? and is_superseded=0 and score is not null and score>?", (row["job_id"], row["score"])).fetchone()[0] + 1
    context = comparison_context(conn, row)
    revealed = bool(row["contact_revealed"])
    contact = decrypt_contact(row["contact_json"]) if revealed else None
    if revealed and contact:
        context["candidate"]["filename"] = row["filename"]
    return templates.TemplateResponse(request=request, name="candidate.html", context={
        **context, "rank": rank, "total": total, "contact": contact, "revealed": revealed,
        **recruiter_nav_context(conn, rid),
    })


@app.get("/candidates/{submission_id}/progress")
def candidate_progress(request: Request, submission_id: str):
    """Return minimal processing state to the owning recruiter for live UI refresh."""
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401, headers={"Cache-Control": "no-store"})
    conn = db()
    row = conn.execute(
        "select submissions.status, submissions.updated_at from submissions "
        "join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404, headers={"Cache-Control": "no-store"})
    return JSONResponse(
        {"status": row["status"], "updated_at": row["updated_at"]},
        headers={"Cache-Control": "no-store"},
    )


@app.get("/candidates/{submission_id}/anonymized")
def view_anonymized_cv(request: Request, submission_id: str):
    """Serve only the anonymized PDF after checking recruiter ownership."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.anonymized_path from submissions join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    return anonymized_cv_response(submission_id, row["anonymized_path"] if row else None)


def anonymized_cv_response(submission_id: str, anonymized_path: str | None):
    """Serve the authorized artifact, with the same path boundary for both views."""
    if not anonymized_path:
        return HTMLResponse("Anonymized CV is not available yet", status_code=404)
    safe_name = f"cv-anonymized-{submission_id[:8]}.pdf"
    if anonymized_path.startswith("s3://"):
        try:
            body = FILE_STORAGE.read_bytes(anonymized_path)
        except Exception:
            return HTMLResponse("Anonymized CV file is not available", status_code=404)
        return Response(
            content=body,
            media_type="application/pdf",
            headers={"Content-Disposition": f'inline; filename="{safe_name}"', "Cache-Control": "no-store"},
        )
    artifact = Path(anonymized_path).resolve()
    permitted_root = (RUNTIME / "cv" / "anonymized").resolve()
    try:
        artifact.relative_to(permitted_root)
    except ValueError:
        return HTMLResponse("Invalid anonymized CV path", status_code=404)
    if not artifact.is_file():
        return HTMLResponse("Anonymized CV file is not available", status_code=404)
    return FileResponse(
        artifact,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{safe_name}"', "Cache-Control": "no-store"},
    )


@app.get("/candidates/{submission_id}/extracted-json")
def download_extracted_json(request: Request, submission_id: str):
    """Download the candidate's extracted JSON file."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.id, submissions.extracted_json from submissions "
        "join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None or not row["extracted_json"]:
        return HTMLResponse("Not found", status_code=404)
    extracted = parse_json(row["extracted_json"], None)
    content = json.dumps(extracted, ensure_ascii=False, indent=2) if isinstance(extracted, (dict, list)) else str(row["extracted_json"])
    safe_name = f"candidate_{submission_id[:8]}_extracted.json"
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"', "Cache-Control": "no-store"},
    )


@app.get("/candidates/{submission_id}/jd-json")
def download_candidate_jd_json(request: Request, submission_id: str):
    """Download the normalized JD JSON applied to this candidate."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.job_id, submissions.jd_version_id, jobs.jd_input from submissions "
        "join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    normalized = None
    if row["jd_version_id"]:
        jd_ver = conn.execute("select normalized_json from jd_versions where id=?", (row["jd_version_id"],)).fetchone()
        if jd_ver and jd_ver["normalized_json"]:
            normalized = parse_json(jd_ver["normalized_json"], None)
    if not normalized:
        jd_input = parse_json(row["jd_input"], {})
        if isinstance(jd_input, dict):
            normalized = jd_input.get("normalized")
    if not normalized:
        return HTMLResponse("No normalized JD available", status_code=404)
    content = json.dumps(normalized, ensure_ascii=False, indent=2)
    job_short_id = row["job_id"][:8]
    return Response(
        content=content,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="jd_{job_short_id}_normalized.json"', "Cache-Control": "no-store"},
    )


@app.post("/candidates/{submission_id}/delete")
def delete_candidate_data(request: Request, submission_id: str):
    """Permanently delete a recruiter's candidate record and local artifacts."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.id, submissions.job_id, submissions.path, submissions.anonymized_path, submissions.extracted_path "
        "from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)

    job_id = row["job_id"]
    artifacts = (row["path"], row["anonymized_path"], row["extracted_path"])
    conn.execute("delete from candidate_access_tokens where submission_id=?", (submission_id,))
    conn.execute("delete from contact_reveal_audits where submission_id=?", (submission_id,))
    conn.execute("delete from submissions where id=?", (submission_id,))
    # The audit event deliberately preserves only an opaque submission ID.
    audit_event(conn, request, "candidate_data_delete", "submission", submission_id, actor=rid, result="requested")
    conn.commit()
    delete_runtime_artifacts(*artifacts)
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.post("/candidates/{submission_id}/review-state")
def update_candidate_review_state(request: Request, submission_id: str, review_state: str = Form(...),
                                  return_to: str = Form("job"), return_filter: str = Form("unreviewed")):
    """Record an explicit recruiter review decision, independent of processing."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    states = {"unreviewed", "contact", "accepted", "not_suitable"}
    if review_state not in states or return_filter not in states or return_to not in {"job", "candidate"}:
        return HTMLResponse("Invalid review state", status_code=400)
    conn = db()
    row = conn.execute(
        "select submissions.job_id, submissions.review_state from submissions "
        "join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    if row["review_state"] != review_state:
        conn.execute("update submissions set review_state=?,updated_at=? where id=?", (review_state, now_iso(), submission_id))
        audit_event(conn, request, "candidate_review_state", "submission", submission_id, actor=rid, result=review_state)
    conn.commit()
    if return_to == "candidate":
        return RedirectResponse(f"/candidates/{submission_id}", status_code=303)
    return RedirectResponse(f"/jobs/{row['job_id']}?review={return_filter}#candidate-list", status_code=303)


@app.post("/candidates/{submission_id}/retry")
def retry_submission(request: Request, submission_id: str, background_tasks: BackgroundTasks):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute("select submissions.* from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    retry_stages = {
        "ANONYMIZATION_FAILED": "ANONYMIZING",
        "EXTRACT_FAILED": "EXTRACTING",
        "SCORING_FAILED": "SCORING",
    }
    if row["status"] not in retry_stages:
        return HTMLResponse("Submission is not retryable", status_code=409)
    retries = int(row["retry_count"] or 0)
    if retries >= 3:
        new_status = "REVIEW_REQUIRED"
    else:
        new_status = retry_stages[row["status"]]
        retries += 1
    conn.execute("update submissions set status=?,retry_count=?,updated_at=? where id=?", (new_status, retries, now_iso(), submission_id))
    audit_event(conn, request, "submission_retry", "submission", submission_id, actor=rid, result=new_status)
    conn.commit()
    if new_status in {"ANONYMIZING", "EXTRACTING", "SCORING"}:
        from .pipeline_worker import enqueue_submission
        background_tasks.add_task(enqueue_submission, submission_id, db_path=DATABASE_URL or DB_PATH, runtime=RUNTIME, start_at=new_status)
    return RedirectResponse(f"/candidates/{submission_id}", status_code=303)


@app.post("/candidates/{submission_id}/reprocess")
def reprocess_submission(request: Request, submission_id: str, background_tasks: BackgroundTasks):
    """Re-extract an anonymized CV and replace a completed score with current rules."""
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.* from submissions join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    if row["status"] in {"ANONYMIZING", "EXTRACTING", "SCORING"}:
        return HTMLResponse("Submission is already processing", status_code=409)
    if not bool(row["gemini_consent"]):
        return HTMLResponse("Gemini consent is required before reprocessing this submission", status_code=409)
    if not FILE_STORAGE.exists(row["anonymized_path"]):
        return HTMLResponse("Anonymized CV is unavailable for reprocessing", status_code=409)
    conn.execute(
        "update submissions set status='EXTRACTING',score=null,score_json=null,last_error=null,updated_at=? where id=?",
        (now_iso(), submission_id),
    )
    audit_event(conn, request, "submission_reprocess", "submission", submission_id, actor=rid)
    conn.commit()
    from .pipeline_worker import enqueue_submission

    background_tasks.add_task(
        enqueue_submission,
        submission_id,
        db_path=DATABASE_URL or DB_PATH,
        runtime=RUNTIME,
        start_at="EXTRACTING",
        force_extract=True,
    )
    return RedirectResponse(f"/candidates/{submission_id}", status_code=303)


@app.post("/candidates/{submission_id}/weights")
def update_candidate_weights(
    request: Request,
    submission_id: str,
    weight_experience: str = Form(""),
    weight_skills: str = Form(""),
    weight_tools: str = Form(""),
    weight_education: str = Form(""),
    weight_certifications: str = Form(""),
    weight_languages: str = Form(""),
    reset_weights: str = Form(""),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute(
        "select submissions.score_json,submissions.job_id from submissions join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    score = parse_json(row["score_json"], {})
    if not isinstance(score, dict) or not isinstance(score.get("axis_scores"), dict):
        return HTMLResponse("Chưa có điểm để điều chỉnh tỷ trọng", status_code=409)
    active = [key for key in WEIGHT_CRITERIA if isinstance(score["axis_scores"].get(key), (int, float))]
    fallback = dict(DEFAULT_WEIGHTS)
    jd_weights = score.get("jd_weights") or score.get("weights") or fallback
    if not isinstance(jd_weights, dict) or set(jd_weights) != set(WEIGHT_CRITERIA):
        jd_weights = fallback
    if reset_weights:
        result = recompute_score_with_weights(score, {key: float(jd_weights[key]) for key in WEIGHT_CRITERIA})
        result.pop("candidate_weights", None)
        result.pop("weight_override", None)
        conn.execute(
            "update submissions set score=?,score_json=?,updated_at=? where id=?",
            (result.get("score"), json.dumps(result, ensure_ascii=False), now_iso(), submission_id),
        )
        audit_event(conn, request, "candidate_weight_reset", "submission", submission_id, actor=rid)
    else:
        try:
            candidate_weights = parse_weight_percentages({
                "experience": weight_experience, "skills": weight_skills, "tools": weight_tools,
                "education": weight_education, "certifications": weight_certifications,
                "languages": weight_languages,
            }, active)
        except ValueError as exc:
            return HTMLResponse(str(exc), status_code=400)
        result = recompute_score_with_weights(score, candidate_weights)
        result["jd_weights"] = {key: float(jd_weights[key]) for key in WEIGHT_CRITERIA}
        result["candidate_weights"] = candidate_weights
        result["weight_override"] = True
        conn.execute(
            "update submissions set score=?,score_json=?,updated_at=? where id=?",
            (result.get("score"), json.dumps(result, ensure_ascii=False), now_iso(), submission_id),
        )
        audit_event(conn, request, "candidate_weight_override", "submission", submission_id, actor=rid)
    conn.commit()
    return RedirectResponse(f"/candidates/{submission_id}", status_code=303)


@app.post("/candidates/{submission_id}/reveal")
def reveal_contact(request: Request, submission_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    contact = conn.execute("select contact_json,contact_consent from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if contact is None:
        return HTMLResponse("Not found", status_code=404)
    if not contact["contact_consent"]:
        return HTMLResponse("Ứng viên chưa đồng ý cho phép xem thông tin liên hệ", status_code=409)
    conn.execute("insert into contact_reveal_audits (id,submission_id,recruiter_id,revealed_at,session_id,ip) values (?,?,?,?,?,?)", (str(uuid.uuid4()), submission_id, rid, now_iso(), request.cookies.get("session_id"), request.client.host if request.client else None))
    conn.execute("update submissions set contact_revealed=1,updated_at=? where id=?", (now_iso(), submission_id))
    audit_event(conn, request, "contact_reveal", "submission", submission_id, actor=rid)
    conn.commit()
    return RedirectResponse(f"/candidates/{submission_id}#contact-panel", status_code=303)


@app.post("/candidates/{submission_id}/hide-contact")
def hide_contact(request: Request, submission_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    owned = conn.execute(
        "select submissions.id from submissions join jobs on jobs.id=submissions.job_id "
        "where submissions.id=? and jobs.recruiter_id=?",
        (submission_id, rid),
    ).fetchone()
    if owned is None:
        return HTMLResponse("Not found", status_code=404)
    conn.execute("update submissions set contact_revealed=0,updated_at=? where id=?", (now_iso(), submission_id))
    audit_event(conn, request, "contact_hide", "submission", submission_id, actor=rid)
    conn.commit()
    return RedirectResponse(f"/candidates/{submission_id}#contact-panel", status_code=303)


# ==============================================================================
# REST API CONTRACT (docs/architecture/02-api-spec.md)
# ==============================================================================

def _extract_candidate_token(request: Request) -> str | None:
    token = request.query_params.get("token")
    if not token:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            token = auth_header[7:].strip()
    if not token:
        token = request.headers.get("X-Candidate-Token")
    return token


def _verify_candidate_token(conn: sqlite3.Connection, request: Request, application_id: str) -> bool:
    token = _extract_candidate_token(request)
    if not token:
        return False
    row = conn.execute(
        "select expires_at from candidate_access_tokens where token_hash=? and submission_id=?",
        (token_hash(token), application_id),
    ).fetchone()
    if not row:
        return False
    try:
        return datetime.fromisoformat(row["expires_at"]) > datetime.now(timezone.utc)
    except ValueError:
        return False


@app.get("/applications/{application_id}/status")
def api_application_status(request: Request, application_id: str):
    conn = db()
    if not _verify_candidate_token(conn, request, application_id):
        return JSONResponse({"error": "UNAUTHORIZED_CANDIDATE_TOKEN"}, status_code=401)
    row = conn.execute("select status, updated_at from submissions where id=?", (application_id,)).fetchone()
    if not row:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
    return {"application_id": application_id, "status": row["status"], "updated_at": row["updated_at"]}


@app.get("/applications/{application_id}/result")
def api_application_result(request: Request, application_id: str):
    conn = db()
    if not _verify_candidate_token(conn, request, application_id):
        return JSONResponse({"error": "UNAUTHORIZED_CANDIDATE_TOKEN"}, status_code=401)
    row = conn.execute("select status, score, score_json from submissions where id=?", (application_id,)).fetchone()
    if not row:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
    if row["status"] != "DONE":
        return JSONResponse({"error": "PROCESSING_NOT_DONE", "status": row["status"]}, status_code=409)
    score_data = parse_json(row["score_json"], {})
    score_data = score_data if isinstance(score_data, dict) else {}
    return {
        "application_id": application_id,
        "status": row["status"],
        "overall_fit_percent": score_data.get("overall_fit_percent", row["score"]),
        # Keep the legacy field while API consumers transition to overall_fit_percent.
        "score": score_data.get("overall_fit_percent", row["score"]),
        "axis_scores": score_data.get("axis_scores", {}),
        "criteria": score_data.get("criteria", {}),
        "requirement_results": score_data.get("requirement_results", []),
        "gaps": score_data.get("gaps", []),
        "missing": score_data.get("missing", []),
    }


@app.get("/applications/{application_id}/comparison", response_class=HTMLResponse)
def application_comparison(request: Request, application_id: str):
    conn = db()
    headers = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
    if not _verify_candidate_token(conn, request, application_id):
        return HTMLResponse("Unauthorized", status_code=401, headers=headers)
    row = conn.execute(
        "select submissions.*, jobs.title, jobs.description as job_description, jobs.jd_input, jobs.id as job_id "
        "from submissions join jobs on jobs.id=submissions.job_id where submissions.id=?",
        (application_id,),
    ).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404, headers=headers)
    if row["status"] != "DONE":
        return HTMLResponse("Kết quả đang được xử lý.", status_code=409, headers=headers)
    context = comparison_context(conn, row)
    # No contact, ranking, original CV, internal comments or technical downloads.
    context["candidate"] = {key: context["candidate"].get(key) for key in
                            ("id", "status", "extracted_json", "anonymized_path", "extracted_json_pretty")}
    context.update(candidate_view=True, anonymized_url=(
        f"/applications/{application_id}/anonymized?" + urlencode({"token": _extract_candidate_token(request)})
    ))
    return templates.TemplateResponse(request=request, name="application_comparison.html", context=context, headers=headers)


@app.get("/applications/{application_id}/anonymized")
def application_anonymized_cv(request: Request, application_id: str):
    conn = db()
    if not _verify_candidate_token(conn, request, application_id):
        return HTMLResponse("Unauthorized", status_code=401, headers={"Cache-Control": "no-store"})
    row = conn.execute("select status, anonymized_path from submissions where id=?", (application_id,)).fetchone()
    if row is None or row["status"] != "DONE":
        return HTMLResponse("Not found", status_code=404, headers={"Cache-Control": "no-store"})
    return anonymized_cv_response(application_id, row["anonymized_path"])


@app.get("/jobs/{job_id}/apply")
def api_get_apply(request: Request, job_id: str):
    accept = request.headers.get("accept", "")
    if "application/json" in accept:
        job = db().execute("select * from jobs where id=?", (job_id,)).fetchone()
        if not job:
            return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
        if not job_is_open(job):
            return JSONResponse({"error": "JOB_CLOSED_OR_FULL"}, status_code=409)
        jd = parse_json(job["jd_input"], {})
        return {
            "job_id": job["id"],
            "title": job["title"],
            "description": job["description"],
            "normalized_jd": jd.get("normalized") if isinstance(jd, dict) else None,
            "open_at": job["open_at"],
            "close_at": job["close_at"],
        }
    return apply_page(request, job_id)


@app.post("/jobs/{job_id}/applications")
async def api_submit_application(
    job_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    consent: str = Form(""),
    contact_name: str = Form(""),
    contact_email: str = Form(""),
    contact_phone: str = Form(""),
    files: list[UploadFile] = File(...),
):
    accept = request.headers.get("accept", "")
    res = await submit_cv(
        job_id,
        request,
        background_tasks,
        consent=consent,
        contact_name=contact_name,
        contact_email=contact_email,
        contact_phone=contact_phone,
        files=files,
    )
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        message = getattr(res, "_error_text", None) or res.body.decode("utf-8")
        return JSONResponse({"error": message}, status_code=res.status_code)
    if "application/json" in accept or request.url.path.startswith("/jobs/"):
        created = getattr(request.state, "created_applications", [])
        return JSONResponse({"status": "received", "applications": created}, status_code=201)
    return res


@app.post("/recruiter/jobs")
async def api_recruiter_create_job(
    request: Request,
    title: str = Form(""), description: str = Form(""), role: str = Form(""),
    skills: str = Form(""), tools: str = Form(""), min_years_experience: str = Form(""),
    education: str = Form(""), certifications: str = Form(""), languages: str = Form(""),
    input_mode: str = Form("structured"), jd_text: str = Form(""),
    status: str = Form(""), open_at: str = Form(""), close_at: str = Form(""),
    max_submissions: str = Form(""),
    confirm_jd: str = Form(""), jd_file: UploadFile | None = File(None),
    weight_experience: str = Form(""), weight_skills: str = Form(""),
    weight_tools: str = Form(""), weight_education: str = Form(""),
    weight_certifications: str = Form(""), weight_languages: str = Form(""),
):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    res = await create_job(
        request, title, description, role, skills, tools, min_years_experience,
        education, certifications, languages, input_mode, jd_text, status, open_at,
        close_at, max_submissions,
        confirm_jd, jd_file,
        weight_experience=weight_experience, weight_skills=weight_skills,
        weight_tools=weight_tools, weight_education=weight_education,
        weight_certifications=weight_certifications, weight_languages=weight_languages,
    )
    if isinstance(res, RedirectResponse):
        jid = res.headers["location"].rsplit("/", 1)[-1]
        job = db().execute("select * from jobs where id=?", (jid,)).fetchone()
        return JSONResponse({"job_id": jid, "status": job["status"], "title": job["title"], "version": job["version"]}, status_code=201)
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        return JSONResponse({"error": res.body.decode("utf-8")}, status_code=res.status_code)
    return res


@app.put("/recruiter/jobs/{job_id}")
async def api_recruiter_edit_job(
    request: Request,
    job_id: str,
    title: str = Form(...), description: str = Form(""),
    role: str = Form(""), skills: str = Form(""), tools: str = Form(""),
    min_years_experience: str = Form(""), education: str = Form(""),
    certifications: str = Form(""), languages: str = Form(""), jd_text: str = Form(""),
    open_at: str = Form(""), close_at: str = Form(""), max_submissions: str = Form(""),
    confirm_jd: str = Form(""),
    weight_experience: str = Form(""), weight_skills: str = Form(""),
    weight_tools: str = Form(""), weight_education: str = Form(""),
    weight_certifications: str = Form(""), weight_languages: str = Form(""),
    version: int = Form(...),
):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    res = await edit_job(
        request=request, job_id=job_id, title=title, description=description, role=role,
        skills=skills, tools=tools, min_years_experience=min_years_experience,
        education=education, certifications=certifications, languages=languages,
        jd_text=jd_text, open_at=open_at, close_at=close_at, max_submissions=max_submissions,
        confirm_jd=confirm_jd,
        weight_experience=weight_experience, weight_skills=weight_skills,
        weight_tools=weight_tools, weight_education=weight_education,
        weight_certifications=weight_certifications, weight_languages=weight_languages,
        version=version,
    )
    if isinstance(res, HTMLResponse) and res.status_code == 409:
        return JSONResponse({"error": "CONFLICT", "message": "JD version outdated"}, status_code=409)
    if isinstance(res, RedirectResponse):
        job = db().execute("select * from jobs where id=?", (job_id,)).fetchone()
        return JSONResponse({"job_id": job_id, "status": job["status"], "version": job["version"]})
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        return JSONResponse({"error": res.body.decode("utf-8")}, status_code=res.status_code)
    return res


@app.post("/recruiter/jobs/{job_id}/publish")
def api_recruiter_publish_job(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    conn = db()
    job = conn.execute("select jd_input,status,jd_confirmed from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if not job:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
    jd = parse_json(job["jd_input"], {})
    if jd.get("validation_status") != "valid" or not job["jd_confirmed"] or not jd_is_publishable(jd.get("normalized")):
        return JSONResponse({"error": "JD_NOT_CONFIRMED_OR_INVALID"}, status_code=409)
    res = update_job_status(request, job_id, status="open")
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        return JSONResponse({"error": res.body.decode("utf-8")}, status_code=res.status_code)
    return JSONResponse({"job_id": job_id, "status": "open"})


@app.post("/recruiter/jobs/{job_id}/close")
def api_recruiter_close_job(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    res = update_job_status(request, job_id, status="closed")
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        return JSONResponse({"error": res.body.decode("utf-8")}, status_code=res.status_code)
    return JSONResponse({"job_id": job_id, "status": "closed"})


@app.get("/recruiter/jobs/{job_id}/applications")
def api_recruiter_list_applications(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    conn = db()
    if close_expired_jobs(conn, job_id=job_id):
        conn.commit()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if not job:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
    submissions = conn.execute("select id, status, score, jd_version_id, review_state from submissions where job_id=? and is_superseded=0 order by coalesce(score,-1) desc", (job_id,)).fetchall()
    return JSONResponse({
        "job_id": job_id,
        "job_status": job["status"],
        "applications": [
            {
                "anonymous_id": f"Ứng viên #{s['id'][:8]}",
                "application_id": s["id"],
                "status": s["status"],
                "score": s["score"],
                "review_state": s["review_state"],
                "rank": idx + 1 if s["score"] is not None else None,
            }
            for idx, s in enumerate(submissions)
        ]
    })


@app.get("/recruiter/applications/{application_id}")
def api_recruiter_application_detail(request: Request, application_id: str):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    conn = db()
    row = conn.execute("select submissions.* from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (application_id, rid)).fetchone()
    if not row:
        return JSONResponse({"error": "NOT_FOUND"}, status_code=404)
    revealed = bool(row["contact_revealed"])
    contact = decrypt_contact(row["contact_json"]) if revealed else None
    return JSONResponse({
        "application_id": application_id,
        "anonymous_id": f"Ứng viên #{row['id'][:8]}",
        "status": row["status"],
        "review_state": row["review_state"],
        "score": row["score"],
        "extracted_evidence": parse_json(row["extracted_json"], {}),
        "score_breakdown": parse_json(row["score_json"], {}),
        "contact": contact,
        "revealed": revealed,
    })


@app.post("/recruiter/applications/{application_id}/reveal-contact")
def api_recruiter_reveal_contact(request: Request, application_id: str):
    rid = recruiter_id(request)
    if not rid:
        return JSONResponse({"error": "UNAUTHORIZED"}, status_code=401)
    res = reveal_contact(request, application_id)
    if isinstance(res, HTMLResponse) and res.status_code >= 400:
        return JSONResponse({"error": res.body.decode("utf-8")}, status_code=res.status_code)
    contact = decrypt_contact(db().execute("select contact_json from submissions where id=?", (application_id,)).fetchone()["contact_json"])
    return JSONResponse({"application_id": application_id, "contact": contact})
