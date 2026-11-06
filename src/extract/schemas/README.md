# Extraction schemas

This directory contains the canonical JSON contract used by the extraction module.

- `extracted_cv_sample.json` — CV schema v1.0 sample. Runtime outputs stay in `data/private/cv/extracted/`.
- `jd_sample.json` — normalized JD schema v1.0 sample. Runtime normalized JDs stay in `data/private/jd/normalized/`.

## Two-layer contract

The samples keep one extraction output per document, but the fields are separated by use:

- **Required for scoring:** CV role/experience, technical skills, tools, languages, work and personal projects, education, certifications, extraction metadata, and uncertainty notes. JD skills, tools, minimum experience, education, certifications, languages, and `project_domains` are the matching inputs.
- **Optional for display/training:** CV summary, awards, activities, soft skills, domain knowledge, and contact links. The scoring module must ignore these fields.

The required/optional split is a contract for module ownership, not a second extraction pass. `src/scoring/` reads only the six matching criteria it needs.

For JD files, empty categories may be omitted. `project_domains` replaces `projects` because a JD normally asks for domain experience, not a named project.
The scoring weight key remains `projects` for compatibility; the scoring module explicitly maps `projects` to JD `project_domains`.

## Field order

The CV sample is intentionally ordered for human review:

1. schema and extraction metadata;
2. candidate profile and anonymized contact;
3. education, work experience, and projects;
4. skills, certifications, awards, and activities;
5. `uncertain_fields` as the final review queue.

JSON object order is not used by the parser; this order only makes the contract easier to read.

Do not place generated CV JSON or private documents here.
