# Project plan — November 2026 deadline

## 1. Purpose

This file is the delivery plan for the end-of-November deadline. It is separate from `pipeline.md` (technical flow), `architecture.md` (system design), and `reports/` (measured results).

## 2. Must-have scope

- **Anonymize:** accept PDF/DOCX, redact direct identifiers, produce anonymized PDF, keep mapping private, and pass leakage/regression tests.
- **Extract:** accept anonymized CVs only, produce schema v1.0 JSON, support the PyMuPDF + Gemini path, and provide offline HTML review.
- **Scoring:** compare extracted JSON with a JD using a deterministic rubric with score, evidence, and gaps. Fine-tuning is out of scope.
- **UI/API:** upload one or more CVs, create and track jobs, preview results, download PDF/ZIP, expose Swagger, and show recruiter-facing results.
- **Deployment:** run on the prepared internal server or AWS environment with Docker; add Nginx/domain/HTTPS when stable; keep storage private.

## 3. Deferred scope

Do not add these before the deadline unless all must-have work is complete:

- Fine-tuning or training a model.
- Mobile app, multi-tenant architecture, billing, or advanced matching.
- Kubernetes/ECS migration or production-scale optimization for 1,000 CVs.
- Complex retention automation beyond the minimum safe cleanup policy.

## 4. Milestones

| Dates | Milestone | Exit criteria |
|---|---|---|
| 29 Oct–02 Nov | Freeze architecture and schema | Pipeline, schema v1.0, ADRs, and documentation are stable. |
| 03–09 Nov | Finish anonymize and extract | Synthetic CV batch runs; missing fields are reviewed; extraction reports exist. |
| 10–16 Nov | Finish scoring and UI/API | Rubric, multi-file upload, preview, download, Swagger, and smoke tests work. |
| 17–21 Nov | Deploy and security test | Server/AWS demo works; domain/Nginx/HTTPS if ready; no raw CV or mapping leakage. |
| 22–25 Nov | Freeze code | Only critical bug fixes; full tests, screenshots, and demo video are complete. |
| 26–30 Nov | Report and presentation | Thesis report, slides, references, figures, and rehearsal are complete. |

## 5. Definition of done

A release is complete when:

1. The anonymize → extract → score → UI flow runs end-to-end on synthetic/anonymized CVs.
2. Automated tests pass and extraction has a dated PASS/REVIEW/FAIL report.
3. The deployed demo can be accessed by the intended internal users.
4. Raw CVs, mappings, secrets, and API keys are not exposed or committed.
5. The report, slides, research references, screenshots, and known limitations are ready for review.

## 6. Working rules until the deadline

- Do not change schema v1.0 or the main pipeline without an accepted decision in `docs/decisions/DECISIONS.md`.
- Prefer bug fixes and evidence over new features.
- Every result report records the date, command, input type, commit, and PASS/REVIEW/FAIL outcome.
- Use synthetic or already-anonymized CVs for shared tests.
