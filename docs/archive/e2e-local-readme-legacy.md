# Local E2E MVP

Run the synthetic end-to-end demo from the repository root:

```powershell
python -m src.e2e_local.run
```

The command creates five synthetic anonymized PDFs under
`data/private/e2e-local/`, extracts schema v1.0 JSON, validates the output,
scores it against a synthetic JD, and writes an HTML report. No real CV or API
key is needed; the LLM provider falls back to a deterministic mock.

Validate an existing extracted directory:

```powershell
python src/extract/check_extraction.py `
  --input data/private/e2e-local/extracted `
  --output data/private/e2e-local/reports/extract-check.json
```

Run the schema v1.0 extractor directly with the offline mock provider:

```powershell
python src/extract/run.py `
  --input data/private/e2e-local/anonymized `
  --output data/private/e2e-local/extracted `
  --provider mock
```

Use `--provider gemini` only when `LLM_API_KEY` is available in the environment.

Scan synthetic anonymized PDFs for email/phone leakage:

```powershell
python -m src.e2e_local.leakage `
  --input data/private/e2e-local/anonymized `
  --output data/private/e2e-local/reports/leakage.json
```

Run the local web MVP:

```powershell
uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001
```

This branch intentionally does not deploy to AWS or expose a real-CV download
route.
