# Scoring module

## Purpose

Compare extracted CV JSON with a job description using a deterministic, explainable rubric.

## Inputs and outputs

- Input: schema v1.0 extracted JSON and a JD JSON.
- Output: criterion-level scores, evidence, gaps, and an overall score.

## Rubric and labeling

Scoring receives validated CV JSON and validated JD JSON from the extraction module. It contains six weights: skills, tools, experience, projects, education/certifications, and languages. The default profile is 30%, 25%, 20%, 10%, 10%, and 5%; a canonical JD may override these values only when they sum to `1.0`. Keep ranking separate from the recruiter’s final decision. Scoring itself is deterministic and does not parse raw TXT/Markdown JDs.

An omitted JD criterion is `not_specified` (`score: null`) rather than a perfect score. Final totals renormalize weights across criteria that the JD actually specifies, so an incomplete JD does not award points for requirements it never stated.

Implementation and test details: [`src/scoring/README.md`](../../src/scoring/README.md).

Matching research and the recommended context-aware method are documented in
[`docs/reports/semantic-matching-comparison.md`](../reports/semantic-matching-comparison.md).
The current exact matcher remains the baseline; semantic/taxonomy matching is
not production-approved until the synthetic gold-set benchmark and an accepted
ADR define thresholds and aliases.
