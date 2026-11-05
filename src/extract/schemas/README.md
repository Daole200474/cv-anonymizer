# Extraction schemas

This directory contains the canonical JSON contract used by the extraction module.

- `extracted_cv_sample.json` — CV schema v1.0 sample. It defines the field shape; runtime outputs stay in `data/private/cv/extracted/`.
- `jd_sample.json` — normalized JD JSON sample. Runtime normalized JDs stay in `data/private/jd/normalized/`.

## Field order

The CV sample is intentionally ordered for human review:

1. schema and extraction metadata;
2. candidate profile and anonymized contact;
3. education, work experience, and projects;
4. skills, certifications, awards, and activities;
5. `uncertain_fields` as the final review queue.

JSON object order is not used by the parser; this order only makes the contract easier to read.

Do not place generated CV JSON or private documents here.
