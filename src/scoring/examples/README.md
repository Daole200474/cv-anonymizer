# Scoring examples

Safe synthetic fixtures for testing deterministic CV–JD scoring.

- `cv/` — anonymized synthetic candidate JSON files.
- `jd/` — raw TXT/Markdown JD examples and three synthetic canonical
  `qa-pilot-*.json` templates (Manual, API and Automation QA). Review these
  before adopting them as experimental JDs; they are not company job posts.
  They intentionally cover only skills, tools and overall experience, so this
  initial pilot cannot support claims about education, certifications or languages.
  Normalized real JD JSON is generated locally under `data/private/jd/normalized/`.

The [evaluation protocol](../../../docs/modules/scoring-evaluation.md) provides
the manual review table and commands to prepare blank labels and summarize
Precision, Recall, F1 and MAE. Use separate human-confirmed labels before
looking at matching predictions.

Runtime scoring results belong in `data/private/results/scoring/`, not in this directory.
