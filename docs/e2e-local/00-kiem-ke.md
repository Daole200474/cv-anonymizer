# E2E local MVP inventory

Date: 2026-10-29

## Current state on `main`

- `src/anonymize/`: working anonymization package, CLI, API, tests, and local UI.
- `src/extract/`: PyMuPDF baseline extractor and sample schema v1.0. The accepted
  extraction plan requires layout-first blocks, per-section LLM extraction, a
  second missing-field pass, and validation; those pieces were not complete on
  `main`.
- `src/scoring/`: placeholder only (`.gitkeep`). No deterministic JD rubric yet.
- `src/ui/`: not present on `main`; the local MVP UI must be added.
- `docs/decisions/`: not present on `main`; therefore no ADR is treated as
  accepted in this branch.
- Existing tests are concentrated in `src/anonymize/tests/`; there is one
  extractor test and no scoring/UI/e2e suite.

## Scope and blockers

- No real CVs, outputs, mappings, API keys, or `.env` files are used or added.
- A Gemini key is optional. The implementation must provide a deterministic mock
  provider so tests run without network access.
- AWS, domain, HTTPS, S3, and deployment are intentionally out of scope.

## Synthetic fixtures

The E2E command generates five clearly synthetic, anonymized PDF fixtures at
runtime. Generated files stay under `data/private/` and are never committed.
