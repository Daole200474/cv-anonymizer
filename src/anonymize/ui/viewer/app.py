"""Read-only authenticated viewer for anonymized CV PDFs."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import os
from pathlib import Path
import time
from urllib.parse import quote

import bcrypt
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates


ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(ROOT / "templates"))
app = FastAPI(title="CV Anonymized Viewer", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

SESSION_COOKIE = "viewer_session"
SESSION_MAX_AGE = 8 * 60 * 60


def data_dir() -> Path:
    configured = os.getenv("VIEWER_DATA_DIR", "data/private/anonymized")
    return Path(configured).expanduser().resolve()


def secure_cookie() -> bool:
    return os.getenv("VIEWER_COOKIE_SECURE", "false").strip().lower() == "true"


def session_secret() -> bytes:
    return os.getenv("VIEWER_SESSION_SECRET", "").encode("utf-8")


def session_value(username: str, issued_at: int | None = None) -> str:
    issued_at = issued_at or int(time.time())
    payload = f"{username}|{issued_at}"
    signature = hmac.new(session_secret(), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}|{signature}"


def authenticated(request: Request) -> bool:
    secret = session_secret()
    raw = request.cookies.get(SESSION_COOKIE, "")
    if not secret or not raw:
        return False
    parts = raw.split("|")
    if len(parts) != 3:
        return False
    username, issued_at_text, signature = parts
    try:
        issued_at = int(issued_at_text)
    except ValueError:
        return False
    if not username or int(time.time()) - issued_at > SESSION_MAX_AGE:
        return False
    expected = hmac.new(secret, f"{username}|{issued_at}".encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)


def require_login(request: Request) -> RedirectResponse | None:
    if not authenticated(request):
        return RedirectResponse("/login", status_code=303)
    return None


def safe_pdf(filename: str) -> Path:
    root = data_dir()
    if not filename or Path(filename).name != filename or "/" in filename or "\\" in filename:
        raise FileNotFoundError
    if Path(filename).suffix.lower() != ".pdf":
        raise FileNotFoundError
    candidate = root / filename
    if candidate.is_symlink():
        raise FileNotFoundError
    try:
        resolved = candidate.resolve(strict=True)
    except (OSError, RuntimeError):
        raise FileNotFoundError from None
    if not resolved.is_file() or not resolved.is_relative_to(root):
        raise FileNotFoundError
    return resolved


def listed_pdfs() -> list[dict[str, object]]:
    root = data_dir()
    if not root.is_dir():
        return []
    files: list[dict[str, object]] = []
    for path in root.iterdir():
        if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".pdf":
            continue
        try:
            resolved = safe_pdf(path.name)
            stat = resolved.stat()
        except FileNotFoundError:
            continue
        files.append(
            {
                "filename": resolved.name,
                "size": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                "view_url": f"/cv/{quote(resolved.name)}",
                "download_url": f"/cv/{quote(resolved.name)}/download",
                "delete_url": f"/cv/{quote(resolved.name)}/delete",
            }
        )
    return sorted(files, key=lambda item: str(item["filename"]).casefold())


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str | None = None):
    if authenticated(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request=request, name="login.html", context={"error": error})


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    configured_user = os.getenv("VIEWER_USERNAME", "")
    configured_hash = os.getenv("VIEWER_PASSWORD_HASH", "")
    if not configured_user or not configured_hash or not session_secret():
        return RedirectResponse("/login?error=not_configured", status_code=303)
    valid = username == configured_user
    try:
        valid = valid and bcrypt.checkpw(password.encode("utf-8"), configured_hash.encode("utf-8"))
    except ValueError:
        valid = False
    if not valid:
        return RedirectResponse("/login?error=invalid", status_code=303)
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        session_value(username),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        samesite="lax",
        secure=secure_cookie(),
    )
    return response


@app.post("/logout")
def logout():
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/", response_class=HTMLResponse)
def listing(request: Request):
    redirect = require_login(request)
    if redirect:
        return redirect
    files = listed_pdfs()
    return templates.TemplateResponse(request=request, name="list.html", context={"files": files})


@app.get("/cv/{filename}", response_class=HTMLResponse)
def detail(request: Request, filename: str):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        path = safe_pdf(filename)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(
        request=request,
        name="detail.html",
        context={"filename": path.name, "file_url": f"/cv/{quote(path.name)}/content"},
    )


@app.get("/cv/{filename}/content")
def inline_pdf(request: Request, filename: str):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        path = safe_pdf(filename)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    return FileResponse(path, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{path.name}"'})


@app.get("/cv/{filename}/download")
def download_pdf(request: Request, filename: str):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        path = safe_pdf(filename)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    return FileResponse(path, media_type="application/pdf", filename=path.name)


@app.post("/cv/{filename}/delete")
def delete_pdf(request: Request, filename: str):
    """Delete one anonymized PDF after authenticated confirmation in the UI."""
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        path = safe_pdf(filename)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    path.unlink()
    return RedirectResponse("/", status_code=303)
