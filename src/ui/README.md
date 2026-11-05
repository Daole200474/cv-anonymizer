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

If `src/anonymize/.venv` is already installed with the `server` extra, use its Python directly. This also works while the extract `.venv` is active:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\anonymize\.venv\Scripts\python.exe -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

If you chose the separate `.venv-ui` setup above instead, run:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\.venv-ui\Scripts\Activate.ps1
python -m uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/` in a browser. Stop the server with `Ctrl+C`.

The home page links to two flows:

- `/jobs/open` — public job listing; only `open` jobs within deadline and quota are shown.
- `/recruiter/login` — recruiter workspace. For local-only testing, the default credentials are `demo` / `demo-local-only`; set `RECRUITER_USERNAME` and `RECRUITER_PASSWORD` before starting the server to change them.

The Create job form has two input modes:

- **Nhập từng trường:** enter the title, role, requirements and summary directly. The UI maps these fields into a validated JD JSON without an LLM call.
- **Dán JD đầy đủ:** paste a complete recruitment post or select one `.txt`, `.md`, or normalized `.json` file. TXT/Markdown use the extraction module's Gemini JD parser and require `LLM_API_KEY` (optionally `LLM_MODEL` and `LLM_GEMINI_BASE_URL`) in the server process environment. JSON is validated directly. If parsing fails or the key is missing, the job stays in `draft`, shows the error on its detail page, and cannot be published. The `raw_text` is retained so it can be retried later.

Both modes store the normalized JD in `jd_input.normalized`. The UI still does not run background CV processing.

Publication settings use a score threshold from 0 to 100 to define which scored CV counts as qualified. For example, a threshold of 75 and a target of 10 means automatic intake closing after 10 CVs score at least 75. This option becomes meaningful when the scoring worker is connected. Date/time fields are entered in Vietnam local time (UTC+07:00).

The recruiter and public job lists show the latest posting time. When a job opens without a start date, the opening time is saved in `open_at`. Closing and reopening replaces `open_at` with the new opening time. Recruiters can edit a job at `/jobs/{job_id}/edit`, including JD fields/text and intake limits. Existing open jobs created before this field was introduced may show “Chưa ghi nhận” because their earlier opening time cannot be recovered reliably; editing the start date records a chosen value.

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

## Manual AWS deployment / Deploy thủ công lên AWS

The repository workflow [`deploy-ui-aws.yml`](../../.github/workflows/deploy-ui-aws.yml)
deploys this UI to the prepared EC2 host. It is manual-only and deploys only
the `web` service; the anonymizer API and `viewer.daole.me` remain separate.

Run it from GitHub:

1. Open **Actions → Deploy UI to AWS**.
2. Click **Run workflow**.
3. Enter `main` as the ref unless a reviewed branch is intentionally being tested.
4. Confirm the UI tests pass, then open `https://cvanonymizer.daole.me`.

The workflow expects the `DEPLOY_PATH` GitHub Actions environment secret. The
EC2 checkout must already contain this repository and Docker Compose. The
self-hosted runner executes the deployment locally on EC2, so no SSH key is
stored in GitHub Actions. The workflow runs:

```bash
git fetch origin <ref>
git checkout <ref>
git pull --ff-only origin <ref>
docker compose up -d --build web
```

For Nginx, use the example config at
[`deploy/nginx/cvanonymizer.daole.me.conf.example`](../../deploy/nginx/cvanonymizer.daole.me.conf.example),
point `cvanonymizer.daole.me` to the EC2 Elastic IP, and proxy the domain to
`http://127.0.0.1:8001`. Do not expose port 8001 publicly. Enable HTTPS with
Certbot after the HTTP proxy works. If a deployment is bad, check the previous
commit with `git log --oneline -5`, check it out on EC2, and rebuild the `web`
service.
