"""Small localhost-only FastAPI/Jinja MVP for recruiter and candidate flows."""

from __future__ import annotations

import os
import sqlite3
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import bcrypt

ROOT = Path(__file__).resolve().parents[2]
RUNTIME = Path(os.getenv("CV_ANONYMIZER_RUNTIME_DIR", ROOT / "data" / "private"))
DB_PATH = Path(os.getenv("DATABASE_PATH", RUNTIME / "e2e.sqlite3"))
UPLOAD_ROOT = RUNTIME / "e2e_uploads"
templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
app = FastAPI(title="CV Anonymizer Local MVP")


def db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("create table if not exists recruiters (id text primary key, username text unique, password_hash text not null)")
    conn.execute("create table if not exists jobs (id text primary key, recruiter_id text not null, title text not null, description text not null)")
    conn.commit()
    return conn


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, stored: str) -> bool:
    return bcrypt.checkpw(password.encode(), stored.encode())


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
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
def create_job(request: Request, title: str = Form(...), description: str = Form(...)):
    recruiter = request.cookies.get("recruiter_id")
    if not recruiter:
        return RedirectResponse("/", status_code=303)
    jid = str(uuid.uuid4())
    conn = db()
    conn.execute("insert into jobs values (?,?,?,?)", (jid, recruiter, title, description))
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
    return templates.TemplateResponse(request=request, name="job.html", context={"job": row})


@app.post("/submit/{job_id}")
async def submit_cv(job_id: str, request: Request, consent: str = Form(...), files: list[UploadFile] = File(...)):
    if consent != "on":
        return HTMLResponse("Consent is required", status_code=400)
    job = db().execute("select id from jobs where id=?", (job_id,)).fetchone()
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
        (target / f"{uuid.uuid4()}{suffix}").write_bytes(data)
    return HTMLResponse("CV received for local processing")
