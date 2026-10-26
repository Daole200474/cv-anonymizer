# Local data layout

`data/private/` is created locally when the pipeline runs and is ignored by Git.
It is the only location for real CVs, generated results, review artifacts, and
the anonymization mapping file.

```text
data/private/
├── raw/                       # Original CVs: anonymize may read this folder
├── anonymized/                # PDF CV đã che; chỉ chứa PDF output của anonymize
├── extracted/                 # Structured JSON output for the scoring module
├── scores/                    # Ranking and explanation output for the UI
├── reviews/                   # Restricted review artifacts
└── audit/
    └── anonymize-mapping.csv  # Links original and anonymized filenames
```

Rules:

- Never commit `data/private/` or share its contents through a GitHub Issue or PR.
- `extract`, `scoring`, and `ui` must never read `raw/`.
- The `process` command creates JSON and must write to `extracted/`, never `anonymized/`.
- Each `review` command creates one `.review.json`; the original CV remains in `raw/`.
- Put only synthetic, non-identifiable fixtures in `data/samples/` if the project
  needs shared sample data.
- Large approved datasets should live in controlled storage outside this repository;
  keep only metadata and instructions in `docs/`.
