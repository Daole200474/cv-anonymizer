# Scoring module

## Purpose

Compare extracted CV JSON with a job description using a deterministic, explainable rubric.

## Inputs and outputs

- Input: the single canonical extracted CV JSON and a normalized JD JSON.
- Output: criterion-level scores, evidence, gaps, and an overall score.

## Rubric and labeling

Scoring receives validated CV JSON and validated JD JSON from the extraction module. A JD stores every item in `requirements[]`; each item has a criterion and a priority of `required` or `preferred`. It contains six weights: skills, tools, experience, projects, education/certifications, and languages. The default profile is 30%, 25%, 20%, 10%, 10%, and 5%; a canonical JD may override these values only when they sum to `1.0`. Keep ranking separate from the recruiter’s final decision. Scoring itself is deterministic and does not parse raw TXT/Markdown JDs.

An omitted JD criterion is `not_specified` (`score: null`) rather than a perfect score. Final totals renormalize weights across criteria that the JD actually specifies, so an incomplete JD does not award points for requirements it never stated.

Experience requirements normally use `experience_scope: "overall"` and compare the CV's derived total experience. Use `experience_scope: "evidence_scoped"` only when the JD explicitly requires a duration in a narrower specialty, such as years writing automated tests. In that mode, scoring requires dated work-experience evidence whose role or responsibilities mention both the specialty and the JD domain; it never awards the requirement from total years alone.

`minimum_years` uses decimal years for all JD sources. Explicit durations in years and months are normalized as `years + months / 12` (2 years 5 months is approximately `2.416667` years); a decimal `2.5` means 2.5 years, or 2 years 6 months.

`projects` is matched only against root `projects[]` in the CV contract. Work
projects use `source_type: "work"`; capstone/personal projects use
`source_type: "personal"`. Company, school and contact values are not scoring
inputs. An uncertain field marked `scoring_allowed: false` is excluded from a
criterion rather than silently treated as verified evidence.

Implementation and test details: [`src/scoring/README.md`](../../src/scoring/README.md).

Matching research and the recommended context-aware method are documented in
[`report/papers/scoring/README.md`](../../report/papers/scoring/README.md).
The current exact matcher remains the baseline; semantic/taxonomy matching is
not production-approved until the synthetic gold-set benchmark and an accepted
ADR define thresholds and aliases.
