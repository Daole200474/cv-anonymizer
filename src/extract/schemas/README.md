# Extraction schemas

Runtime outputs belong only in `data/private/`; this directory defines the
committed contracts used by source code and synthetic tests.

- `cv.schema.json` is the one canonical, privacy-safe CV contract.
- `jd.schema.json` is the one normalized JD contract. It is a Draft 2020-12
  JSON Schema, not a documentation-only example. `validate_jd()` loads it for
  every canonical output, while Python retains cross-field business rules such
  as weights summing to 1.0 and a valid `minimum_matches` value.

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

When a JD permits alternatives, such as “at least 2 of TypeScript, Python and
Rust”, one requirement stores the complete `alternatives[]` list and its
`minimum_matches`. The scorer marks it matched only when the CV evidences the
specified number of distinct alternatives. It must not turn every option into a
separate mandatory requirement.

An experience choice such as “2 years of Java or .NET” is valid only with an
explicit numeric duration. It is evaluated against dated work records for each
named option; unrelated total years must not satisfy it.

`minimum_years` is measured in decimal years. Structured UI forms collect whole
years and months separately, then convert them to this canonical value; for
example, 2 years and 5 months is stored as approximately `2.416667`. UI views
format it back into years and months rather than presenting a confusing decimal.

`review_requirements[]` contains explicit qualitative requirements such as
teamwork, communication, problem solving, work style, or experience that has no
numeric duration. It is displayed as reference information only and never read
by deterministic scoring. Benefits, compensation, contact details, working
hours and location are excluded before a text JD is sent to an external parser.
Qualitative language adjectives such as “good English” remain review-only
unless the JD supplies CEFR, TOEIC, IELTS or another measurable threshold.
