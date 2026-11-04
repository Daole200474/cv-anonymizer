# Project pipeline

The current flow is intentionally short. Detailed implementation belongs in `docs/modules/`, and research belongs in `docs/research/`.

```text
CV input
  → Anonymize: redact direct identifiers
  → Extract: read anonymized PDF and write schema v1.0 JSON
  → Score with JD: apply an explainable rubric
  → UI: show candidate submissions, evidence, and results locally
```

| Step | Input | Output | Owner |
|---|---|---|---|
| Anonymize | PDF/DOCX/image CV | Redacted PDF + restricted audit mapping | [`docs/modules/anonymize.md`](modules/anonymize.md) |
| Extract | Redacted PDF | Structured JSON + optional review HTML | [`docs/modules/extract.md`](modules/extract.md) |
| Score | JSON + JD | Criteria scores, evidence, and gaps | [`docs/modules/scoring.md`](modules/scoring.md) |
| UI | Jobs, submissions, JSON, scores | Local candidate/recruiter screens | [`docs/modules/ui.md`](modules/ui.md) |

Raw CVs stay under `data/private/cv/raw/`. Extract, scoring, and UI must consume anonymized or structured outputs and must not read raw CVs directly. Source JDs stay under `data/private/jd/raw/`, normalized JDs under `data/private/jd/normalized/`, and scoring runs under `data/private/scored/`.
