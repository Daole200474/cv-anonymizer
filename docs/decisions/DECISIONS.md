# Decisions index

Only ADRs marked `status: accepted` are effective. Proposed ADRs are discussion items and must not silently change implementation behavior.

| ADR | Topic | Status |
|---|---|---|
| ADR-001 | Preserve school and company fields for scoring | accepted |
| ADR-002 | Anonymized data boundary and raw-data access | proposed |
| ADR-003 | Schema v1.0 as extraction contract | proposed |
| ADR-004 | Extraction reader and validation policy | proposed |
| ADR-005 | Semantic tags instead of invented replacement data | accepted |
| ADR-006 | Configurable redaction policy for blind/scoring tests | proposed |

## ADR-001: Preserve school and company fields for scoring

**Status:** accepted

Keep school and company fields when the job is intended for downstream scoring. A blind-cleanliness test may use a separate policy that redacts them, but that output must not be used for scoring.

## ADR-002: Data boundary

**Status:** proposed

Keep raw CVs local-only and prevent extract, scoring, and UI modules from reading `data/private/cv/raw/` directly.

## ADR-003: Schema v1.0 extraction contract

**Status:** proposed

Treat `src/extract/schemas/extracted_cv_sample.json` as the extraction contract until a newer decision is accepted.

## ADR-004: Reader and validation policy

**Status:** proposed

Use layout-aware reading followed by deterministic schema/date validation and explicit uncertainty fields.

## ADR-005: Semantic redaction tags

**Status:** accepted

Use semantic placeholders such as `[FULL_NAME]`, `[EMAIL]`, and `[+84_PHONE]` instead of invented replacement identities.

## ADR-006: Configurable redaction policy

**Status:** proposed

Make blind-test and scoring-test redaction policies explicit per job, including whether school and company are redacted.
