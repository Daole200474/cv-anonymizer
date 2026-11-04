# src/ui

## 1. What does this directory do? / Thư mục này làm gì?

This module provides the local candidate application and recruiter dashboard for job submissions.

Module này cung cấp giao diện candidate và dashboard recruiter local cho việc đăng tuyển và nhận CV.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [app.py](app.py) — FastAPI routes and local persistence / route FastAPI và lưu trữ local.
- [templates/](templates/) — Jinja HTML pages / các trang HTML Jinja.
- [static/](static/) — browser styles and assets / style và asset trình duyệt.
- [Dockerfile](Dockerfile) — local UI container / container UI local.
- [tests/](tests/) — recruiter UI regression tests / regression test cho recruiter UI.

## 3. How do I use it? / Sử dụng như thế nào?

### First-time setup / Chạy lần đầu

This UI has its own local dependencies. From the repository root:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
py -3.12 -m venv .venv-ui
.\.venv-ui\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "jinja2>=3.1,<4" "python-multipart>=0.0.9,<1" "bcrypt>=4,<5"
```

### Every later run / Chạy những lần sau

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\.venv-ui\Scripts\Activate.ps1
uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/` in a browser. Stop the server with `Ctrl+C`.

The home page links to two flows:

- `/jobs/open` — public job listing; only `open` jobs within deadline and quota are shown.
- `/recruiter/login` — recruiter workspace. For local-only testing, the default credentials are `demo` / `demo-local-only`; set `RECRUITER_USERNAME` and `RECRUITER_PASSWORD` before starting the server to change them.

When creating a job, a recruiter may provide a `.txt`, `.md`, or normalized `.json` JD file, or fill structured fields (role, skills, tools, minimum years, education, certifications, languages). The job detail shows a transparent `ui-preview` normalized JD and validation state; this is a preview only, not the final LLM parser.

Candidates apply at `/apply/{job_id}` and can upload PDF/DOCX only. The UI-first pipeline stores `received` submissions and exposes later states (`anonymized`, `extracted`, `scored`, `reviewed`, `failed`) for the worker integration. Recruiters review one candidate at `/candidates/{submission_id}`: contact is hidden by default, confidence overrides are stored as auditable field reviews, and reveal requires a reason plus an audit record. Contact is never used for scoring.

The UI stores its SQLite database and uploaded files under `data/private/` (or `CV_ANONYMIZER_RUNTIME_DIR` if configured). Use synthetic/anonymized files only and never commit the database, uploads, or credentials.

### Docker / Chạy bằng Docker

Build and start the UI container from the repository root:

```powershell
docker build -f src/ui/Dockerfile -t cv-anonymizer-ui .
docker run --rm -p 8001:8001 cv-anonymizer-ui
```

Then open `http://127.0.0.1:8001/`.

### Tests / Kiểm thử

From the repository root, run:

```powershell
python -m pytest src/ui/tests -q
```

The tests use synthetic data only and do not read `data/private/`.
