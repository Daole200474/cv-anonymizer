"""Local recruiter/candidate MVP for the CV anonymization workflow.

This module owns the UI workflow and persistence only. The real anonymize,
extract and scoring workers are intentionally not started here yet; submission
records expose an explicit status so the worker can be connected later.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from src.scoring.jd import JDParserBlocked, JDValidationError, normalize_jd_json, normalize_jd_text, validate_jd
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.getenv("CV_ANONYMIZER_RUNTIME_DIR", ROOT / "data" / "private"))
DB_PATH = Path(os.getenv("DATABASE_PATH", RUNTIME / "ui.sqlite3"))
UPLOAD_ROOT = RUNTIME / "uploads"
templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
app = FastAPI(title="CV Anonymizer Local MVP")
app.mount("/static", StaticFiles(directory=str(Path(__file__).with_name("static"))), name="static")

JOB_STATUSES = {"draft", "open", "closed", "archived"}
SUBMISSION_STATUSES = {"received", "anonymized", "extracted", "scored", "reviewed", "failed"}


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
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("create table if not exists recruiters (id text primary key, username text unique, password_hash text not null)")
    conn.execute(
        """create table if not exists jobs (
            id text primary key, recruiter_id text not null, title text not null,
            description text not null, jd_input text not null default '{}',
            status text not null default 'draft', open_at text, close_at text, last_opened_at text,
            max_submissions integer, close_when_qualified integer not null default 0,
            qualified_threshold real, qualified_target integer, scoring_weights text not null default '{}',
            visibility text not null default 'public'
        )"""
    )
    columns = {row[1] for row in conn.execute("pragma table_info(jobs)").fetchall()}
    migrations = {
        "jd_input": "text not null default '{}'",
        "status": "text not null default 'draft'",
        "open_at": "text",
        "close_at": "text",
        "last_opened_at": "text",
        "max_submissions": "integer",
        "close_when_qualified": "integer not null default 0",
        "qualified_threshold": "real",
        "qualified_target": "integer",
        "scoring_weights": "text not null default '{}'",
        "visibility": "text not null default 'public'",
    }
    for name, definition in migrations.items():
        if name not in columns:
            conn.execute(f"alter table jobs add column {name} {definition}")
    conn.execute(
        """create table if not exists submissions (
            id text primary key, job_id text not null, filename text not null,
            path text not null, status text not null, score real,
            extracted_json text, score_json text, contact_json text,
            created_at text not null default '', updated_at text not null default ''
        )"""
    )
    submission_columns = {row[1] for row in conn.execute("pragma table_info(submissions)").fetchall()}
    for name, definition in {
        "score": "real", "extracted_json": "text", "score_json": "text",
        "contact_json": "text", "created_at": "text not null default ''", "updated_at": "text not null default ''",
    }.items():
        if name not in submission_columns:
            conn.execute(f"alter table submissions add column {name} {definition}")
    conn.execute(
        """create table if not exists field_reviews (
            id text primary key, submission_id text not null, field text not null,
            value text, confidence real not null, source text not null,
            review_status text not null, reviewed_at text not null
        )"""
    )
    conn.execute(
        """create table if not exists contact_reveal_audits (
            id text primary key, submission_id text not null, recruiter_id text not null,
            reason text not null, revealed_at text not null
        )"""
    )
    conn.commit()
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, stored: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), stored.encode())
    except ValueError:
        return False


def recruiter_id(request: Request) -> str | None:
    return request.cookies.get("recruiter_id")


def parse_json(value: str | None, default: object) -> object:
    try:
        return json.loads(value) if value else default
    except json.JSONDecodeError:
        return default


DEFAULT_WEIGHTS = {
    "skills": 0.30,
    "tools": 0.25,
    "experience": 0.20,
    "projects": 0.10,
    "education_certifications": 0.10,
    "languages": 0.05,
}


def normalized_jd_preview(title: str, fields: dict[str, object], raw_text: str, source_type: str) -> dict[str, object]:
    """Normalize explicitly labelled form fields without an LLM call."""
    years = fields.get("min_years_experience")
    try:
        years = float(years) if years not in (None, "") else None
    except (TypeError, ValueError):
        years = None
    return validate_jd({
        "jd_id": f"ui-preview-{uuid.uuid4()}",
        "title": title.strip(),
        "role": fields.get("role") or None,
        "must_have": {
            "skills": fields.get("skills", []),
            "tools": fields.get("tools", []),
            "min_years_experience": years,
            "projects": [],
            "education": fields.get("education", []),
            "certifications": fields.get("certifications", []),
            "languages": fields.get("languages", []),
        },
        "nice_to_have": {"skills": [], "tools": [], "projects": [], "certifications": [], "languages": []},
        "weights": DEFAULT_WEIGHTS,
        "uncertain_fields": [],
        "source": {"type": source_type, "parser": "structured-form", "confidence": 1.0},
    })


def job_is_open(job: sqlite3.Row) -> bool:
    if job["status"] != "open":
        return False
    if job["open_at"]:
        try:
            opening = datetime.fromisoformat(job["open_at"])
            if opening.tzinfo is None:
                opening = opening.replace(tzinfo=timezone.utc)
            if opening > datetime.now(timezone.utc):
                return False
        except ValueError:
            return False
    if job["close_at"]:
        try:
            closing = datetime.fromisoformat(job["close_at"])
            if closing.tzinfo is None:
                closing = closing.replace(tzinfo=timezone.utc)
            if closing <= datetime.now(timezone.utc):
                return False
        except ValueError:
            return False
    if job["max_submissions"] is not None:
        count = db().execute("select count(*) from submissions where job_id=?", (job["id"],)).fetchone()[0]
        if count >= job["max_submissions"]:
            return False
    if job["close_when_qualified"] and job["qualified_threshold"] is not None and job["qualified_target"]:
        qualified = db().execute(
            "select count(*) from submissions where job_id=? and score is not null and score>=?",
            (job["id"], job["qualified_threshold"]),
        ).fetchone()[0]
        if qualified >= job["qualified_target"]:
            return False
    return True


def job_context(job: sqlite3.Row, submissions: list[sqlite3.Row]) -> dict[str, object]:
    jd = parse_json(job["jd_input"], {})
    threshold = job["qualified_threshold"]
    scored = sum(1 for row in submissions if row["score"] is not None)
    return {
        "job": job,
        "jd": jd if isinstance(jd, dict) else {},
        "submissions": submissions,
        "open_for_candidates": job_is_open(job),
        "qualified_count": sum(1 for row in submissions if threshold is not None and row["score"] is not None and row["score"] >= threshold),
        "scored_count": scored,
        "unscored_count": len(submissions) - scored,
        "display_date": display_date,
        "display_datetime": display_datetime,
    }


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name="home.html", context={})


@app.get("/jobs/open", response_class=HTMLResponse)
def open_jobs(request: Request):
    rows = db().execute("select * from jobs where visibility='public' and status='open' order by coalesce(last_opened_at, open_at) desc, rowid desc").fetchall()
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
def login(username: str = Form(...), password: str = Form(...)):
    conn = db()
    row = conn.execute("select * from recruiters where username=?", (username,)).fetchone()
    if row is None:
        initial_user = os.getenv("RECRUITER_USERNAME", "demo")
        initial_password = os.getenv("RECRUITER_PASSWORD", "demo-local-only")
        if username == initial_user and password == initial_password:
            rid = str(uuid.uuid4())
            conn.execute("insert or ignore into recruiters values (?,?,?)", (rid, username, hash_password(password)))
            conn.commit()
            row = conn.execute("select * from recruiters where username=?", (username,)).fetchone()
    if row is None or not check_password(password, row["password_hash"]):
        return RedirectResponse("/recruiter/login?error=invalid", status_code=303)
    response = RedirectResponse("/jobs", status_code=303)
    response.set_cookie("recruiter_id", row["id"], httponly=True, samesite="lax")
    return response


@app.get("/logout")
@app.post("/logout")
def logout():
    response = RedirectResponse("/recruiter/login", status_code=303)
    response.delete_cookie("recruiter_id")
    return response


@app.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    rows = conn.execute("select * from jobs where recruiter_id=? order by coalesce(last_opened_at, open_at) desc, rowid desc", (rid,)).fetchall()

    sub_count_rows = conn.execute("select job_id, count(*) from submissions group by job_id").fetchall()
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
    return templates.TemplateResponse(request=request, name="jobs.html", context={"jobs": rows, "counts": counts, "sub_counts": sub_counts, "display_date": display_date})


@app.post("/jobs")
async def create_job(
    request: Request,
    title: str = Form(""), description: str = Form(""), role: str = Form(""),
    skills: str = Form(""), tools: str = Form(""), min_years_experience: str = Form(""),
    education: str = Form(""), certifications: str = Form(""), languages: str = Form(""),
    input_mode: str = Form("structured"), jd_text: str = Form(""),
    status: str = Form("open"), open_at: str = Form(""), close_at: str = Form(""),
    max_submissions: str = Form(""), close_when_qualified: str = Form(""),
    qualified_threshold: str = Form(""), qualified_target: str = Form(""), jd_file: UploadFile | None = File(None),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    if status not in JOB_STATUSES or input_mode not in {"structured", "text"}:
        return HTMLResponse("Invalid job status", status_code=400)
    if close_when_qualified and (not qualified_threshold or not qualified_target):
        return HTMLResponse("Set the minimum score and number of qualified CVs for automatic closing", status_code=400)
    try:
        open_at = local_datetime_iso(open_at)
        close_at = local_datetime_iso(close_at)
        if max_submissions and int(max_submissions) < 1:
            raise ValueError("max_submissions")
        if qualified_target and int(qualified_target) < 1:
            raise ValueError("qualified_target")
        if qualified_threshold and not 0 <= float(qualified_threshold) <= 100:
            raise ValueError("qualified_threshold")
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
    weights = DEFAULT_WEIGHTS
    normalized = None
    validation_status = "valid"
    validation_error = None
    try:
        if input_mode == "structured":
            normalized = normalized_jd_preview(title, fields, "", source_type)
        elif source_type == "json":
            normalized = normalize_jd_json(json.loads(raw_text))
        else:
            normalized = normalize_jd_text(raw_text, weights=weights)
    except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
        validation_status = "blocked"
        validation_error = str(exc)
    if normalized:
        title = title.strip() or str(normalized["title"])
    if not title.strip():
        title = "JD đang chờ chuẩn hóa"
    if input_mode == "text" and not description.strip():
        description = raw_text[:600]
    if validation_status != "valid":
        status = "draft"
    jd_input = {"source_type": source_type, "file_name": file_name, "raw_text": raw_text if input_mode == "text" else "", "fields": fields if input_mode == "structured" else {}, "normalized": normalized, "validation_status": validation_status, "validation_error": validation_error}
    if status == "open" and not open_at:
        open_at = now_iso()
    conn.execute("insert into jobs (id,recruiter_id,title,description,jd_input,status,open_at,close_at,last_opened_at,max_submissions,close_when_qualified,qualified_threshold,qualified_target,scoring_weights,visibility) values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (jid, rid, title.strip(), description.strip(), json.dumps(jd_input, ensure_ascii=False), status, open_at, close_at, opened_timestamp(open_at) if status == "open" else None, int(max_submissions) if max_submissions else None, 1 if close_when_qualified else 0, float(qualified_threshold) if qualified_threshold else None, int(qualified_target) if qualified_target else None, json.dumps(weights), "public"))
    conn.commit()
    return RedirectResponse(f"/jobs/{jid}", status_code=303)


@app.post("/jobs/{job_id}/status")
def update_job_status(request: Request, job_id: str, status: str = Form(...), return_to: str = Form(None)):
    rid = recruiter_id(request)
    if not rid or status not in JOB_STATUSES:
        return HTMLResponse("Invalid request", status_code=400)
    conn = db()
    job = conn.execute("select jd_input,status,open_at from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(job["jd_input"], {})
    if status == "open" and jd.get("validation_status") != "valid":
        return HTMLResponse("JD must be normalized and validated before publishing", status_code=409)
    if status == "open" and job["status"] != "open":
        opened = now_iso()
        conn.execute("update jobs set status=?,open_at=?,last_opened_at=? where id=? and recruiter_id=?", (status, opened, opened, job_id, rid))
    else:
        conn.execute("update jobs set status=? where id=? and recruiter_id=?", (status, job_id, rid))
    conn.commit()
    if return_to and return_to.startswith("/"):
        return RedirectResponse(return_to, status_code=303)
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    submissions = conn.execute("select * from submissions where job_id=? order by coalesce(score,-1) desc, rowid desc", (job_id,)).fetchall()
    return templates.TemplateResponse(request=request, name="job.html", context=job_context(job, submissions))


@app.get("/jobs/{job_id}/edit", response_class=HTMLResponse)
def edit_job_page(request: Request, job_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    job = db().execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request=request, name="edit_job.html", context={
        "job": job, "jd": parse_json(job["jd_input"], {}), "datetime_local_value": datetime_local_value,
    })


@app.post("/jobs/{job_id}/edit")
async def edit_job(
    request: Request, job_id: str, title: str = Form(...), description: str = Form(""),
    role: str = Form(""), skills: str = Form(""), tools: str = Form(""),
    min_years_experience: str = Form(""), education: str = Form(""),
    certifications: str = Form(""), languages: str = Form(""), jd_text: str = Form(""),
    open_at: str = Form(""), close_at: str = Form(""), max_submissions: str = Form(""),
    qualified_threshold: str = Form(""), qualified_target: str = Form(""),
    close_when_qualified: str = Form(""),
):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    job = conn.execute("select * from jobs where id=? and recruiter_id=?", (job_id, rid)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    jd = parse_json(job["jd_input"], {})
    try:
        start = local_datetime_iso(open_at)
        end = local_datetime_iso(close_at)
        limit = int(max_submissions) if max_submissions else None
        threshold = float(qualified_threshold) if qualified_threshold else None
        target = int(qualified_target) if qualified_target else None
        if (limit is not None and limit < 1) or (target is not None and target < 1) or (threshold is not None and not 0 <= threshold <= 100):
            raise ValueError("Invalid limits")
        if close_when_qualified and (threshold is None or target is None):
            raise ValueError("Set score and target before automatic closing")
    except ValueError as exc:
        return HTMLResponse(f"Invalid job settings: {exc}", status_code=400)
    fields = {"role": role.strip(), "skills": [x.strip() for x in skills.split(",") if x.strip()], "tools": [x.strip() for x in tools.split(",") if x.strip()], "min_years_experience": min_years_experience or None, "education": [x.strip() for x in education.split(",") if x.strip()], "certifications": [x.strip() for x in certifications.split(",") if x.strip()], "languages": [x.strip() for x in languages.split(",") if x.strip()]}
    if jd.get("source_type") == "structured":
        jd.update(fields=fields, normalized=normalized_jd_preview(title, fields, "", "structured"), validation_status="valid", validation_error=None)
    elif jd_text.strip() and jd_text.strip() != jd.get("raw_text"):
        jd["raw_text"] = jd_text.strip()
        try:
            normalized = (normalize_jd_json(json.loads(jd_text.strip())) if jd.get("source_type") == "json"
                          else normalize_jd_text(jd_text.strip(), weights=DEFAULT_WEIGHTS))
            jd.update(normalized=normalized, validation_status="valid", validation_error=None)
        except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
            jd.update(normalized=None, validation_status="blocked", validation_error=str(exc))
    status = job["status"] if jd.get("validation_status") == "valid" else "draft"
    if status == "open" and not start:
        start = now_iso()
    opened = job["last_opened_at"]
    if status == "open" and start != job["open_at"]:
        opened = opened_timestamp(start)
    conn.execute("update jobs set title=?,description=?,jd_input=?,status=?,open_at=?,close_at=?,last_opened_at=?,max_submissions=?,qualified_threshold=?,qualified_target=?,close_when_qualified=? where id=? and recruiter_id=?", (title.strip(), description.strip(), json.dumps(jd, ensure_ascii=False), status, start, end, opened, limit, threshold, target, 1 if close_when_qualified else 0, job_id, rid))
    conn.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.post("/jobs/{job_id}/retry-jd")
def retry_jd(request: Request, job_id: str):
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
        normalized = (normalize_jd_json(json.loads(jd["raw_text"])) if jd["source_type"] == "json"
                      else normalize_jd_text(jd["raw_text"], weights=DEFAULT_WEIGHTS))
        jd.update(normalized=normalized, validation_status="valid", validation_error=None)
        title = job["title"] if job["title"] != "JD đang chờ chuẩn hóa" else str(normalized["title"])
        conn.execute("update jobs set title=?,jd_input=? where id=?", (title, json.dumps(jd, ensure_ascii=False), job_id))
    except (JDParserBlocked, JDValidationError, ValueError, KeyError, OSError) as exc:
        jd.update(validation_status="blocked", validation_error=str(exc))
        conn.execute("update jobs set jd_input=? where id=?", (json.dumps(jd, ensure_ascii=False), job_id))
    conn.commit()
    return RedirectResponse(f"/jobs/{job_id}", status_code=303)


@app.get("/apply/{job_id}", response_class=HTMLResponse)
def apply_page(request: Request, job_id: str):
    job = db().execute("select * from jobs where id=?", (job_id,)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    if not job_is_open(job):
        return templates.TemplateResponse(request=request, name="closed_job.html", context={"job": job})
    return templates.TemplateResponse(request=request, name="apply.html", context={"job": job, "jd": parse_json(job["jd_input"], {})})


@app.post("/submit/{job_id}")
async def submit_cv(job_id: str, request: Request, consent: str = Form(...), files: list[UploadFile] = File(...)):
    if consent != "on":
        return HTMLResponse("Consent is required", status_code=400)
    conn = db()
    job = conn.execute("select * from jobs where id=?", (job_id,)).fetchone()
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    if not job_is_open(job):
        return HTMLResponse("Job is closed or full", status_code=409)
    existing = conn.execute("select count(*) from submissions where job_id=?", (job_id,)).fetchone()[0]
    if job["max_submissions"] is not None and existing + len(files) > job["max_submissions"]:
        return HTMLResponse("Submission quota exceeded", status_code=409)
    target = UPLOAD_ROOT / job_id
    target.mkdir(parents=True, exist_ok=True)
    created = now_iso()
    for upload in files:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in {".pdf", ".docx"}:
            return HTMLResponse("Only PDF and DOCX are accepted", status_code=400)
        data = await upload.read()
        if len(data) > 20 * 1024 * 1024:
            return HTMLResponse("File exceeds 20MB", status_code=400)
        stored = target / f"{uuid.uuid4()}{suffix}"
        stored.write_bytes(data)
        sid = str(uuid.uuid4())
        conn.execute("insert into submissions (id,job_id,filename,path,status,created_at,updated_at) values (?,?,?,?,?,?,?)", (sid, job_id, upload.filename or stored.name, str(stored), "received", created, created))
    conn.commit()
    return templates.TemplateResponse(request=request, name="submitted.html", context={"job": job})


@app.get("/candidates/{submission_id}", response_class=HTMLResponse)
def candidate_detail(request: Request, submission_id: str):
    rid = recruiter_id(request)
    if not rid:
        return RedirectResponse("/recruiter/login", status_code=303)
    conn = db()
    row = conn.execute("select submissions.*, jobs.title, jobs.id as job_id from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    total = conn.execute("select count(*) from submissions where job_id=?", (row["job_id"],)).fetchone()[0]
    rank = None if row["score"] is None else conn.execute("select count(*) from submissions where job_id=? and score>?", (row["job_id"], row["score"])).fetchone()[0] + 1
    reviews = conn.execute("select * from field_reviews where submission_id=? order by reviewed_at desc", (submission_id,)).fetchall()
    score = parse_json(row["score_json"], {})
    contact = parse_json(row["contact_json"], {})
    revealed = any(a[0] for a in conn.execute("select 1 from contact_reveal_audits where submission_id=?", (submission_id,)).fetchall())
    return templates.TemplateResponse(request=request, name="candidate.html", context={"candidate": row, "rank": rank, "total": total, "score": score if isinstance(score, dict) else {}, "reviews": reviews, "contact": contact if revealed and isinstance(contact, dict) else None, "revealed": revealed})


@app.post("/candidates/{submission_id}/trust")
def update_trust(request: Request, submission_id: str, field: str = Form(...), value: str = Form(""), confidence: float = Form(...), review_status: str = Form("accepted")):
    rid = recruiter_id(request)
    if not rid or not 0 <= confidence <= 1:
        return HTMLResponse("Invalid confidence", status_code=400)
    conn = db()
    owned = conn.execute("select submissions.id from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if owned is None:
        return HTMLResponse("Not found", status_code=404)
    conn.execute("insert into field_reviews values (?,?,?,?,?,?,?,?)", (str(uuid.uuid4()), submission_id, field, value, confidence, "recruiter", review_status, now_iso()))
    conn.commit()
    return RedirectResponse(f"/candidates/{submission_id}", status_code=303)


@app.post("/candidates/{submission_id}/reveal")
def reveal_contact(request: Request, submission_id: str, reason: str = Form(...)):
    rid = recruiter_id(request)
    if not rid or not reason.strip():
        return HTMLResponse("A reveal reason is required", status_code=400)
    conn = db()
    contact = conn.execute("select contact_json from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, rid)).fetchone()
    if contact is None:
        return HTMLResponse("Not found", status_code=404)
    conn.execute("insert into contact_reveal_audits values (?,?,?,?,?)", (str(uuid.uuid4()), submission_id, rid, reason.strip(), now_iso()))
    conn.commit()
    return RedirectResponse(f"/candidates/{submission_id}", status_code=303)
