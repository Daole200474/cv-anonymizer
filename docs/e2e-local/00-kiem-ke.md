# E2E local MVP inventory

Date: 2026-10-29

## Current state on `main`

- `src/anonymize/`: working anonymization package, CLI, API, tests, and local UI.
- `src/extract/`: PyMuPDF baseline extractor and sample schema v1.0. The accepted
  extraction plan requires layout-first blocks, per-section LLM extraction, a
  second missing-field pass, and validation; those pieces were not complete on
  `main`.
- `src/scoring/`: deterministic JD rubric is implemented in `rubric.py` and exposed by the scoring CLI.
- `src/ui/`: local candidate/recruiter MVP is implemented with FastAPI and Jinja2.
- `docs/decisions/`: not present on `main`; therefore no ADR is treated as
  accepted in this branch.
- Tests now cover anonymization, extraction schema, deterministic scoring, UI
  authentication/upload validation, E2E fixtures, and synthetic leakage scans.

## Scope and blockers

- No real CVs, outputs, mappings, API keys, or `.env` files are used or added.
- A Gemini key is optional. The implementation must provide a deterministic mock
  provider so tests run without network access.
- AWS, domain, HTTPS, S3, and deployment are intentionally out of scope.

## Synthetic fixtures

The E2E command generates five clearly synthetic, anonymized PDF fixtures at
runtime. Generated files stay under `data/private/` and are never committed.
