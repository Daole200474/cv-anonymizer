# Project overview
- Status: accepted
- Date: 2026-10-29
- Audience: Dao, AI implement, reviewers
- Scope: This file is the short map of the project. It does not replace module runbooks or decisions.
- Related files: [Architecture](architecture.md), [Pipeline](pipeline.md), [Dataset policy](dataset.md)

## System flow

```text
data/private/raw
  -> anonymize
data/private/anonymized
  -> extract
data/private/extracted
  -> scoring with a JD
data/private/scores
  -> local recruiter/candidate UI
```

The repository is the source of truth for code, tests, documentation, and safe
configuration examples. Real CVs, mappings, generated outputs, credentials, and
API keys stay local under ignored runtime paths.

## Module ownership

- `src/anonymize/`: redact direct identifiers and create UUID-named PDFs.
- `src/extract/`: read anonymized PDFs and write schema v1.0 JSON.
- `src/scoring/`: deterministic evidence-based JD scoring.
- `src/ui/`: local FastAPI/Jinja candidate and recruiter MVP.

Read the linked module files for commands and test details.
