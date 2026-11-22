# JD normalization policy

## Purpose

JD normalization converts recruiter-provided Markdown, text or validated JSON
into a canonical contract used by deterministic CV scoring. It does not alter
the CV extraction pipeline and an LLM never determines the final score.

## Data boundary

For text-based JDs, the system creates a transient sanitized copy before an
external parser is called. It removes benefit, compensation, contact, work
schedule, location and application-instruction sections. The original JD stays
in the recruiter workflow; the filtered copy is not written as a replacement.

## Requirement classes

- `requirements[]` contains only explicit, scoreable criteria: skills, tools,
  numeric experience duration, projects/domain, education, certificates and
  languages. The deterministic rubric reads only this array.
- `review_requirements[]` contains explicit qualitative criteria such as
  teamwork, communication, problem solving, work style and non-numeric
  experience. It is visible to recruiter and candidate as reference material,
  but never changes the score.
- `responsibilities[]` contains duties of the role, not candidate criteria.

If text says "experience with SQL" without a numeric duration, it becomes a
review requirement rather than an invented years threshold. Direct normalized
JSON remains strict: an `experience` item must contain `minimum_years`.

When the JD explicitly permits numeric experience alternatives, for example
“2 years of Java or .NET”, the contract retains one choice group. Scoring
requires dated work evidence for the stated number of years in each matched
option; it never substitutes unrelated total experience. A phrase such as
“good English” without a CEFR/test threshold is review-only, not a
deterministic language pass.

## Corpus evaluation

`src/extract/scripts/normalize_jd_corpus.py` produces an exact deterministic
75/25 development/holdout split from sorted SHA-256 source hashes. It writes its manifest and
normalized results under `data/private/jd/`; these outputs must not be
committed. CI uses only synthetic tests and never reads the private corpus.
