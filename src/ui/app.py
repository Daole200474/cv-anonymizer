"""Small localhost-only FastAPI/Jinja MVP for recruiter and candidate flows."""

from __future__ import annotations

import os
import json
import sqlite3
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
import bcrypt

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.getenv("CV_ANONYMIZER_RUNTIME_DIR", ROOT / "data" / "private"))
DB_PATH = Path(os.getenv("DATABASE_PATH", RUNTIME / "ui.sqlite3"))
UPLOAD_ROOT = RUNTIME / "uploads"
templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
app = FastAPI(title="CV Anonymizer Local MVP")
app.mount("/static", StaticFiles(directory=str(Path(__file__).with_name("static"))), name="static")


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("create table if not exists recruiters (id text primary key, username text unique, password_hash text not null)")
    conn.execute("create table if not exists jobs (id text primary key, recruiter_id text not null, title text not null, description text not null, jd_input text not null default '{}')")
    columns = {row[1] for row in conn.execute("pragma table_info(jobs)").fetchall()}
    if "jd_input" not in columns:
        conn.execute("alter table jobs add column jd_input text not null default '{}'")
    conn.execute("create table if not exists submissions (id text primary key, job_id text not null, filename text not null, path text not null, status text not null)")
    conn.commit()
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, stored: str) -> bool:
    return bcrypt.checkpw(password.encode(), stored.encode())


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name="home.html", context={})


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
        return RedirectResponse("/?error=invalid", status_code=303)
    response = RedirectResponse("/jobs", status_code=303)
    response.set_cookie("recruiter_id", row["id"], httponly=True, samesite="lax")
    return response


@app.get("/jobs", response_class=HTMLResponse)
def jobs(request: Request):
    recruiter = request.cookies.get("recruiter_id")
    if not recruiter:
        return RedirectResponse("/", status_code=303)
    conn = db()
    rows = conn.execute("select * from jobs where recruiter_id=? order by rowid desc", (recruiter,)).fetchall()
    return templates.TemplateResponse(request=request, name="jobs.html", context={"jobs": rows})


@app.post("/jobs")
async def create_job(
    request: Request,
    title: str = Form(...),
    description: str = Form(...),
    role: str = Form(""),
    skills: str = Form(""),
    tools: str = Form(""),
    min_years_experience: str = Form(""),
    education: str = Form(""),
    certifications: str = Form(""),
    languages: str = Form(""),
    jd_file: UploadFile | None = File(None),
):
    recruiter = request.cookies.get("recruiter_id")
    if not recruiter:
        return RedirectResponse("/", status_code=303)
    jid = str(uuid.uuid4())
    conn = db()
    file_name = None
    file_text = ""
    if jd_file and jd_file.filename:
        suffix = Path(jd_file.filename).suffix.lower()
        if suffix not in {".txt", ".md", ".json"}:
            return HTMLResponse("JD chỉ nhận .txt, .md hoặc .json", status_code=400)
        file_text = (await jd_file.read()).decode("utf-8-sig")
        if len(file_text.encode("utf-8")) > 2 * 1024 * 1024:
            return HTMLResponse("JD vượt quá 2MB", status_code=400)
        if suffix == ".json":
            try:
                json.loads(file_text)
            except json.JSONDecodeError as exc:
                return HTMLResponse(f"JD JSON không hợp lệ: {exc.msg}", status_code=400)
        file_name = jd_file.filename
    jd_input = {
        "source_type": "file" if file_text else "fields",
        "file_name": file_name,
        "raw_text": file_text,
        "fields": {
            "role": role.strip(),
            "skills": [x.strip() for x in skills.split(",") if x.strip()],
            "tools": [x.strip() for x in tools.split(",") if x.strip()],
            "min_years_experience": min_years_experience.strip() or None,
            "education": [x.strip() for x in education.split(",") if x.strip()],
            "certifications": [x.strip() for x in certifications.split(",") if x.strip()],
            "languages": [x.strip() for x in languages.split(",") if x.strip()],
        },
    }
    conn.execute("insert into jobs (id,recruiter_id,title,description,jd_input) values (?,?,?,?,?)", (jid, recruiter, title, description, json.dumps(jd_input, ensure_ascii=False)))
    conn.commit()
    return RedirectResponse(f"/jobs/{jid}", status_code=303)


@app.get("/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: str):
    recruiter = request.cookies.get("recruiter_id")
    if not recruiter:
        return RedirectResponse("/", status_code=303)
    row = db().execute("select * from jobs where id=? and recruiter_id=?", (job_id, recruiter)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    submissions = db().execute("select * from submissions where job_id=? order by rowid desc", (job_id,)).fetchall()
    return templates.TemplateResponse(request=request, name="job.html", context={"job": row, "submissions": submissions, "apply_url": f"/apply/{job_id}"})


@app.get("/apply/{job_id}", response_class=HTMLResponse)
def apply_page(request: Request, job_id: str):
    job = db().execute("select * from jobs where id=?", (job_id,)).fetchone()
    if job is None and job_id == "demo":
        job = {"id": "demo", "title": "Synthetic QA Engineer", "description": "A demo candidate intake link using synthetic local data."}
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request=request, name="apply.html", context={"job": job})


@app.post("/submit/{job_id}")
async def submit_cv(job_id: str, request: Request, consent: str = Form(...), files: list[UploadFile] = File(...)):
    if consent != "on":
        return HTMLResponse("Consent is required", status_code=400)
    job = db().execute("select id from jobs where id=?", (job_id,)).fetchone()
    if job is None and job_id == "demo":
        return templates.TemplateResponse(request=request, name="submitted.html", context={"job": job_id})
    if job is None:
        return HTMLResponse("Not found", status_code=404)
    target = UPLOAD_ROOT / job_id
    target.mkdir(parents=True, exist_ok=True)
    for upload in files:
        suffix = Path(upload.filename or "").suffix.lower()
        if suffix not in {".pdf", ".docx"}:
            return HTMLResponse("Only PDF and DOCX are accepted", status_code=400)
        data = await upload.read()
        if len(data) > 20 * 1024 * 1024:
            return HTMLResponse("File exceeds 20MB", status_code=400)
        stored = target / f"{uuid.uuid4()}{suffix}"
        stored.write_bytes(data)
        db().execute("insert into submissions values (?,?,?,?,?)", (str(uuid.uuid4()), job_id, upload.filename or stored.name, str(stored), "received"))
    db().commit()
    return templates.TemplateResponse(request=request, name="submitted.html", context={"job": job_id})


@app.get("/candidates/{submission_id}", response_class=HTMLResponse)
def candidate_detail(request: Request, submission_id: str):
    recruiter = request.cookies.get("recruiter_id")
    if not recruiter:
        return RedirectResponse("/recruiter/login", status_code=303)
    row = db().execute("select submissions.*, jobs.title from submissions join jobs on jobs.id=submissions.job_id where submissions.id=? and jobs.recruiter_id=?", (submission_id, recruiter)).fetchone()
    if row is None:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request=request, name="candidate.html", context={"candidate": row})
