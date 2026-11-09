"""Read-only authenticated viewer for anonymized CV PDFs."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from urllib.parse import quote
import zipfile

import bcrypt
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.background import BackgroundTask


ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(ROOT / "templates"))
app = FastAPI(title="CV Anonymized Viewer", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

SESSION_COOKIE = "viewer_session"
SESSION_MAX_AGE = 8 * 60 * 60


def data_dir() -> Path:
    configured = os.getenv("VIEWER_DATA_DIR", "data/private/cv/anonymized")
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


def _safe_relative_path(value: object) -> str | None:
    text = str(value or "")
    path = Path(text)
    if not text or path.is_absolute() or ".." in path.parts or "\\" in text:
        return None
    return path.as_posix()


def listed_cross_job_duplicates() -> list[dict[str, object]]:
    """Scan all transferred job packages for cross-job duplicate CV PDFs."""
    root = data_dir() / "jobs"
    if not root.is_dir():
        return []

    records_by_hash: dict[str, list[dict[str, object]]] = {}

    for manifest_path in root.glob("*/manifest.json"):
        if manifest_path.is_symlink():
            continue
        job_id = manifest_path.parent.name
        if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
            continue
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("job_id") != job_id or not isinstance(data.get("candidates"), list):
            continue

        job_dir = manifest_path.parent
        job_title = str(data.get("job_title") or "Job chưa đặt tên")

        for candidate in data.get("candidates", []):
            if not isinstance(candidate, dict):
                continue
            file_id = str(candidate.get("file_id") or "")
            cv_rel = candidate.get("cv")
            if not cv_rel or not file_id:
                continue
            cv_path = (job_dir / cv_rel).resolve()
            try:
                if not cv_path.is_file() or not cv_path.is_relative_to(job_dir):
                    continue
            except (OSError, RuntimeError):
                continue

            sha256 = candidate.get("anonymized_sha256") or candidate.get("raw_sha256")
            if not sha256:
                try:
                    sha256 = hashlib.sha256(cv_path.read_bytes()).hexdigest()
                except OSError:
                    continue

            stat = cv_path.stat()
            records_by_hash.setdefault(sha256, []).append({
                "job_id": job_id,
                "job_title": job_title,
                "file_id": file_id,
                "cv_path": cv_rel,
                "view_url": f"/job/{quote(job_id)}/asset/{quote(cv_rel)}",
                "file_size": stat.st_size,
                "sha256": sha256,
            })

    duplicate_groups: list[dict[str, object]] = []
    for sha256, items in records_by_hash.items():
        if len(items) > 1:
            distinct_jobs = len({str(it["job_id"]) for it in items})
            duplicate_groups.append({
                "sha256": sha256,
                "sha256_short": sha256[:12],
                "count": len(items),
                "distinct_jobs": distinct_jobs,
                "files": items,
            })

    return sorted(duplicate_groups, key=lambda g: (-int(g["count"]), str(g["sha256"])))


def listed_jobs(duplicate_groups: list[dict[str, object]] | None = None) -> list[dict[str, object]]:
    root = data_dir() / "jobs"
    if not root.is_dir():
        return []
    jobs: list[dict[str, object]] = []
    seen_job_ids: set[str] = set()

    for manifest_path in root.glob("*/manifest.json"):
        if manifest_path.is_symlink():
            continue
        job_id = manifest_path.parent.name
        if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
            continue
        seen_job_ids.add(job_id)
        try:
            data = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if data.get("job_id") != job_id or not isinstance(data.get("candidates"), list):
            continue

        job_dir = manifest_path.parent
        candidates = data.get("candidates", [])
        total_count = len(candidates)
        ready_count = 0
        for candidate in candidates:
            cv_rel = candidate.get("cv")
            if cv_rel and (job_dir / cv_rel).is_file():
                ready_count += 1

        is_transferring = (data.get("status") == "transferring") or (total_count > 0 and ready_count < total_count)
        if total_count == 0:
            status_label = "Chưa có ứng viên"
            status_class = "badge-warning"
            progress_percent = 0
        elif is_transferring:
            status_label = f"Đang chuyển: {ready_count}/{total_count} CV"
            status_class = "badge-info"
            progress_percent = int((ready_count / total_count) * 100) if total_count else 0
        else:
            status_label = f"Hoàn tất ({total_count} CV)"
            status_class = "badge-success"
            progress_percent = 100

        dup_count = 0
        if duplicate_groups:
            for g in duplicate_groups:
                dup_count += sum(1 for f in g.get("files", []) if f.get("job_id") == job_id)

        jobs.append(
            {
                "job_id": job_id,
                "title": str(data.get("job_title") or "Job chưa đặt tên"),
                "candidate_count": total_count,
                "ready_count": ready_count,
                "total_count": total_count,
                "status_label": status_label,
                "status_class": status_class,
                "is_transferring": is_transferring,
                "progress_percent": progress_percent,
                "detail_url": f"/job/{quote(job_id)}",
                "duplicate_count": dup_count,
            }
        )

    for folder in root.iterdir():
        if not folder.is_dir() or folder.is_symlink() or folder.name in seen_job_ids:
            continue
        job_id = folder.name
        if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
            continue
        cand_dir = folder / "candidates"
        cand_files = list(cand_dir.glob("*.pdf")) if cand_dir.is_dir() else []
        ready_count = len(cand_files)
        jobs.append(
            {
                "job_id": job_id,
                "title": "Đang khởi tạo job...",
                "candidate_count": ready_count,
                "ready_count": ready_count,
                "total_count": max(ready_count, 1),
                "status_label": f"Đang nhận dữ liệu: {ready_count} CV",
                "status_class": "badge-info",
                "is_transferring": True,
                "progress_percent": 50 if ready_count else 10,
                "detail_url": f"/job/{quote(job_id)}",
            }
        )

    return sorted(jobs, key=lambda item: str(item["job_id"]), reverse=True)


def load_job(job_id: str) -> dict[str, object]:
    if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
        raise FileNotFoundError
    package_dir = data_dir() / "jobs" / job_id
    manifest_path = package_dir / "manifest.json"
    if not manifest_path.is_file():
        if package_dir.is_dir():
            cand_files = list((package_dir / "candidates").glob("*.pdf")) if (package_dir / "candidates").is_dir() else []
            return {
                "job_id": job_id,
                "job_title": "Đang khởi tạo job...",
                "status": "transferring",
                "candidates": [
                    {
                        "file_id": f.stem,
                        "cv": f"candidates/{f.name}",
                        "score_files": [],
                        "is_ready": True,
                        "status_label": "Sẵn sàng",
                    }
                    for f in cand_files
                ],
                "ready_count": len(cand_files),
                "total_count": max(len(cand_files), 1),
                "progress_percent": 50 if cand_files else 10,
                "is_transferring": True,
            }
        raise FileNotFoundError
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise FileNotFoundError from None
    if data.get("job_id") != job_id or not isinstance(data.get("candidates"), list):
        raise FileNotFoundError

    candidates = data.get("candidates", [])
    duplicates = listed_cross_job_duplicates()
    dup_map: dict[str, list[str]] = {}
    for group in duplicates:
        in_this_job = [f for f in group.get("files", []) if f.get("job_id") == job_id]
        in_other_jobs = [f for f in group.get("files", []) if f.get("job_id") != job_id]
        if in_this_job and in_other_jobs:
            for item in in_this_job:
                dup_map[item["file_id"]] = [o["job_title"] for o in in_other_jobs]

    ready_count = 0
    for candidate in candidates:
        cv_rel = candidate.get("cv")
        is_ready = bool(cv_rel and (package_dir / cv_rel).is_file())
        candidate["is_ready"] = is_ready
        candidate["status_label"] = "Sẵn sàng" if is_ready else "Đang chuyển..."
        candidate["is_duplicate"] = candidate.get("file_id") in dup_map
        candidate["duplicate_jobs"] = dup_map.get(candidate.get("file_id"), [])
        if is_ready:
            ready_count += 1
        for score in candidate.get("score_files", []):
            s_rel = score.get("path")
            score["is_ready"] = bool(s_rel and (package_dir / s_rel).is_file())

    if data.get("jd"):
        jd_rel = data["jd"].get("path")
        data["jd"]["is_ready"] = bool(jd_rel and (package_dir / jd_rel).is_file())

    for score in data.get("job_score_files", []):
        s_rel = score.get("path")
        score["is_ready"] = bool(s_rel and (package_dir / s_rel).is_file())

    total_count = len(candidates)
    is_transferring = (data.get("status") == "transferring") or (total_count > 0 and ready_count < total_count)
    data["ready_count"] = ready_count
    data["total_count"] = total_count
    data["progress_percent"] = int((ready_count / total_count) * 100) if total_count else 0
    data["is_transferring"] = is_transferring
    return data


def job_manifest_path(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
        raise FileNotFoundError
    root = (data_dir() / "jobs" / job_id).resolve()
    manifest = (root / "manifest.json").resolve()
    if not manifest.is_file() or not manifest.is_relative_to(root):
        raise FileNotFoundError
    return manifest


def job_package_dir(job_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", job_id):
        raise FileNotFoundError
    jobs_root = (data_dir() / "jobs").resolve()
    package = (jobs_root / job_id).resolve()
    if package.is_symlink() or not package.is_dir() or not package.is_relative_to(jobs_root):
        raise FileNotFoundError
    return package


def append_deletion_audit(job_id: str, file_id: str, request: Request, result: str) -> None:
    """Record only opaque package identifiers; never retain CV content or PII."""
    raw_session = request.cookies.get(SESSION_COOKIE, "")
    actor = raw_session.split("|", 1)[0] if raw_session else "unknown"
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "action": "anonymized_candidate_delete",
        "job_id": job_id,
        "file_id": file_id,
        "actor": actor,
        "result": result,
    }
    try:
        audit_path = data_dir() / "deletion_audit.jsonl"
        with audit_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        # The deletion itself must not be blocked by an audit-storage outage.
        pass


def delete_job_candidate(job_id: str, file_id: str, request: Request) -> bool:
    """Remove one transferred anonymized candidate and its candidate-only scores."""
    manifest = load_job(job_id)
    candidates = manifest.get("candidates", [])
    if not isinstance(candidates, list):
        raise FileNotFoundError
    target = next(
        (item for item in candidates if isinstance(item, dict) and str(item.get("file_id")) == file_id),
        None,
    )
    if target is None:
        raise FileNotFoundError

    asset_names = [target.get("cv")]
    asset_names.extend(
        item.get("path") for item in target.get("score_files", []) if isinstance(item, dict)
    )
    assets = [safe_job_asset(job_id, str(name)) for name in asset_names if name]
    updated = dict(manifest)
    updated["candidates"] = [item for item in candidates if item is not target]
    manifest_path = job_manifest_path(job_id)
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(manifest_path)

    failed = False
    for asset in assets:
        try:
            asset.unlink()
        except OSError:
            failed = True
    append_deletion_audit(job_id, file_id, request, "partial_cleanup" if failed else "deleted")
    return not failed


def delete_job_package(job_id: str, request: Request) -> None:
    """Permanently remove one complete transferred anonymized job package."""
    load_job(job_id)
    package = job_package_dir(job_id)
    shutil.rmtree(package)
    append_deletion_audit(job_id, "all_candidates", request, "job_deleted")


def safe_job_asset(job_id: str, relative: str) -> Path:
    manifest = load_job(job_id)
    allowed: set[str] = set()
    jd = manifest.get("jd")
    if isinstance(jd, dict) and _safe_relative_path(jd.get("path")):
        allowed.add(_safe_relative_path(jd["path"]) or "")
    for item in manifest.get("job_score_files", []):
        if isinstance(item, dict) and _safe_relative_path(item.get("path")):
            allowed.add(_safe_relative_path(item["path"]) or "")
    for candidate in manifest.get("candidates", []):
        if not isinstance(candidate, dict):
            continue
        for value in [candidate.get("cv"), *[score.get("path") for score in candidate.get("score_files", []) if isinstance(score, dict)]]:
            cleaned = _safe_relative_path(value)
            if cleaned:
                allowed.add(cleaned)
    cleaned = _safe_relative_path(relative)
    if not cleaned or cleaned not in allowed:
        raise FileNotFoundError
    root = (data_dir() / "jobs" / job_id).resolve()
    candidate = (root / cleaned).resolve()
    if candidate.is_symlink() or not candidate.is_file() or not candidate.is_relative_to(root):
        raise FileNotFoundError
    return candidate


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
    configured_plain = os.getenv("VIEWER_PASSWORD", "")
    if not configured_user or (not configured_hash and not configured_plain) or not session_secret():
        return RedirectResponse("/login?error=not_configured", status_code=303)
    valid = username == configured_user
    if configured_plain and hmac.compare_digest(password, configured_plain):
        valid = valid and True
    elif configured_hash:
        try:
            valid = valid and bcrypt.checkpw(password.encode("utf-8"), configured_hash.encode("utf-8"))
        except ValueError:
            valid = False
    else:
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
    duplicate_groups = listed_cross_job_duplicates()
    jobs = listed_jobs(duplicate_groups)
    total_cv_count = sum(int(j.get("ready_count") or 0) for j in jobs)
    any_transferring = any(j.get("is_transferring") for j in jobs)
    return templates.TemplateResponse(
        request=request,
        name="list.html",
        context={
            "jobs": jobs,
            "total_cv_count": total_cv_count,
            "any_transferring": any_transferring,
            "duplicate_groups": duplicate_groups,
        },
    )


@app.get("/job/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: str):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        job = load_job(job_id)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    return templates.TemplateResponse(request=request, name="job.html", context={"job": job, "job_id": job_id})


@app.get("/job/{job_id}/asset/{relative:path}")
def job_asset(request: Request, job_id: str, relative: str):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        path = safe_job_asset(job_id, relative)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    disposition = "inline" if path.suffix.lower() == ".pdf" else "attachment"
    return FileResponse(path, filename=path.name, content_disposition_type=disposition)


@app.post("/job/{job_id}/candidate/{file_id}/delete")
def delete_job_candidate_route(request: Request, job_id: str, file_id: str):
    """Delete a selected anonymized CV from an AWS job package."""
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        removed = delete_job_candidate(job_id, file_id, request)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    if not removed:
        return HTMLResponse("Candidate package was hidden but one or more files could not be deleted", status_code=500)
    return RedirectResponse(f"/job/{quote(job_id)}", status_code=303)


@app.get("/duplicates", response_class=HTMLResponse)
def duplicates_page(request: Request):
    redirect = require_login(request)
    if redirect:
        return redirect
    duplicate_groups = listed_cross_job_duplicates()
    return templates.TemplateResponse(
        request=request,
        name="duplicates.html",
        context={
            "duplicate_groups": duplicate_groups,
        },
    )


@app.post("/duplicates/delete-candidate")
def delete_duplicate_candidate_route(
    request: Request,
    job_id: str = Form(...),
    file_id: str = Form(...),
    redirect_to: str = Form("/duplicates"),
):
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        delete_job_candidate(job_id, file_id, request)
    except FileNotFoundError:
        return HTMLResponse("Not found", status_code=404)
    target = redirect_to if redirect_to in {"/", "/duplicates"} else "/duplicates"
    return RedirectResponse(target, status_code=303)


@app.get("/api/duplicates")
def api_duplicates(request: Request):
    if not authenticated(request):
        return JSONResponse({"detail": "Chưa đăng nhập"}, status_code=401)
    return {"duplicate_groups": listed_cross_job_duplicates()}


@app.get("/job/{job_id}/download-zip")
def download_job_zip(request: Request, job_id: str):
    """Download all anonymized assets of a single job package as a zip archive."""
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        job = load_job(job_id)
        package = job_package_dir(job_id)
    except FileNotFoundError:
        return HTMLResponse("Không tìm thấy job trên server.", status_code=404)

    temp_zip = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    temp_zip_path = Path(temp_zip.name)
    temp_zip.close()

    try:
        with zipfile.ZipFile(temp_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for file_path in package.rglob("*"):
                if file_path.is_file() and not file_path.is_symlink():
                    archive.write(file_path, arcname=file_path.relative_to(package).as_posix())
    except Exception:
        temp_zip_path.unlink(missing_ok=True)
        raise

    raw_title = str(job.get("job_title") or "job")
    slug_title = re.sub(r"[^\w\-]+", "_", raw_title).strip("_") or "job"
    filename = f"{slug_title}_{job_id[:8]}.zip"

    return FileResponse(
        temp_zip_path,
        media_type="application/zip",
        filename=filename,
        background=BackgroundTask(temp_zip_path.unlink, missing_ok=True),
    )


@app.get("/jobs/download-all-zip")
def download_all_jobs_zip(request: Request):
    """Download all jobs and their anonymized assets as a single consolidated zip archive."""
    redirect = require_login(request)
    if redirect:
        return redirect
    jobs = listed_jobs()
    if not jobs:
        return HTMLResponse("Không có job nào để tải về.", status_code=404)

    temp_zip = tempfile.NamedTemporaryFile(delete=False, suffix=".zip")
    temp_zip_path = Path(temp_zip.name)
    temp_zip.close()

    added_files = 0
    try:
        with zipfile.ZipFile(temp_zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for job in jobs:
                job_id = str(job.get("job_id") or "")
                try:
                    package = job_package_dir(job_id)
                except FileNotFoundError:
                    continue
                raw_title = str(job.get("title") or "job")
                slug_title = re.sub(r"[^\w\-]+", "_", raw_title).strip("_") or "job"
                folder_name = f"{slug_title}_{job_id[:8]}"
                for file_path in package.rglob("*"):
                    if file_path.is_file() and not file_path.is_symlink():
                        archive.write(file_path, arcname=f"{folder_name}/{file_path.relative_to(package).as_posix()}")
                        added_files += 1
    except Exception:
        temp_zip_path.unlink(missing_ok=True)
        raise

    if added_files == 0:
        temp_zip_path.unlink(missing_ok=True)
        return HTMLResponse("Không có file nào để tải về.", status_code=404)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = f"all_jobs_{timestamp}.zip"

    return FileResponse(
        temp_zip_path,
        media_type="application/zip",
        filename=filename,
        background=BackgroundTask(temp_zip_path.unlink, missing_ok=True),
    )


@app.post("/job/{job_id}/delete")
def delete_job_package_route(request: Request, job_id: str):
    """Delete all transferred anonymized assets for a selected job."""
    redirect = require_login(request)
    if redirect:
        return redirect
    try:
        delete_job_package(job_id, request)
    except (FileNotFoundError, OSError):
        return HTMLResponse("Not found", status_code=404)
    return RedirectResponse("/", status_code=303)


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
