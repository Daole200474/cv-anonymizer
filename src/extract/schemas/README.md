# Extraction schemas

Runtime outputs belong only in `data/private/`; this directory defines the
committed contracts used by source code and synthetic tests.

- `cv.schema.json` is the one canonical, privacy-safe CV contract.
- `jd.schema.json` is the one normalized JD contract.

## Canonical CV contract

There is no CV schema version and there is no legacy CV shape. A CV JSON must
contain every top-level field in `cv.schema.json`; use `null` for an unknown
scalar and `[]` for a verified empty collection. Do not use `0`, `""`, or
`"Not specified"` to mean unknown.

The contract excludes `contact`, school/institution, company/client, profile
links and all anonymization placeholders. These values must never reach the
scoring JSON.

`projects[]` is the single project collection:

- `source_type: "work"` links to `work_experience_id`.
- `source_type: "personal"` has `work_experience_id: null`.

Every scoreable item can reference source evidence through `evidence_ids`.
Ambiguous or inferred data is recorded in `uncertain_fields`; only entries
with `scoring_allowed: true` may be used by a future scorer policy.

JD requirements with `criterion: "projects"` map to the scoring criterion
named `projects`. They are matched against root `projects[]`, not against a
project name alone.

## Canonical JD contract

JD also has no schema version. Every requirement is one object in
`requirements[]`, with a `criterion` and `priority` of `required` or
`preferred`. This permits any number of skills, tools, languages and
different thresholds in one job description. The type-specific threshold is
kept beside that requirement, for example `minimum_years`, `domain`,
`minimum_cefr` or `minimum_score`.

`minimum_years` is measured in decimal years. Structured UI forms collect whole
years and months separately, then convert them to this canonical value; for
example, 2 years and 5 months is stored as approximately `2.416667`. UI views
format it back into years and months rather than presenting a confusing decimal.
