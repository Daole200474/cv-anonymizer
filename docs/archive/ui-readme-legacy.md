# Local recruiter/candidate MVP

Run from the repository root after installing the existing anonymizer server
dependencies:

```powershell
uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Open `http://127.0.0.1:8001/`. The local demo login defaults to `demo` /
`demo-local-only`; override `RECRUITER_USERNAME` and `RECRUITER_PASSWORD` in
the environment. Data is written only under `data/private/`. This MVP accepts
PDF/DOCX uploads with a 20MB per-file limit and never exposes a real CV download
route.
