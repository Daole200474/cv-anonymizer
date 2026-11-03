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

- `/apply/demo` — candidate submission demo.
- `/recruiter/login` — recruiter workspace. For local-only testing, the default credentials are `demo` / `demo-local-only`; set `RECRUITER_USERNAME` and `RECRUITER_PASSWORD` before starting the server to change them.

When creating a job, a recruiter may provide a `.txt`, `.md`, or normalized `.json` JD file, or fill the structured fields (role, skills, tools, minimum years, education, certifications, languages). The UI stores the JD input with the job so the scoring pipeline can normalize and validate it later. Candidates only upload PDF/DOCX; they do not need to know the extraction schema.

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
