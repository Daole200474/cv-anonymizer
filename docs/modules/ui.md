# UI module
- Status: draft
- Date: 2026-10-29
- Audience: AI implement, reviewers
- Scope: Local candidate and recruiter MVP. It does not expose raw CV downloads.
- Related files: [UI README](../../src/ui/README.md), [Boss-test UI spec](../boss-test/ui-spec.md)

## Purpose
Provide local browser flows for creating jobs, receiving candidate uploads, and
reviewing submission metadata.

## Run

```powershell
uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

Runtime database and uploads stay under `data/private/` or the configured local
runtime directory.

## Test

```powershell
python -m pytest tests/test_ui.py
```
