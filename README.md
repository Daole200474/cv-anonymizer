# CV Anonymizer

An offline research project for privacy-preserving CV screening. It removes direct personal identifiers from a CV, extracts structured candidate information, compares it with a job description (JD), and presents explainable results for recruiters.

## Pipeline

```text
Raw CV → Anonymize → Extract → Score with JD → Recruiter UI
```

Original CVs, generated anonymized files, and credentials must stay local. They are excluded by `.gitignore` and must never be committed.

## Quick start

The anonymization module is implemented in `src/anonymize`.

```powershell
cd .\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
python -m pytest
```

To anonymize a local CV, place it in `src/anonymize/private_inputs/` and run:

```powershell
cv-anonymize anonymize "your-cv-file-name"
```

The result is written to `src/anonymize/private_outputs/`; both folders are ignored by Git.

## Project map

| Folder | Purpose |
| --- | --- |
| `src/anonymize/` | Detect and redact direct personal identifiers in CVs. |
| `src/extract/` | Extract text, layout, and structured candidate data. |
| `src/scoring/` | Score anonymized candidate data against a JD. |
| `src/ui/` | Recruiter-facing interface. |
| `data/` | Local raw, anonymized, and labeled datasets; never commit real data. |
| `docs/` | Design, rules, extraction, and dataset documentation. |
| `tests/` | Cross-module tests. |

## Documentation

- [Project pipeline](docs/pipeline.md)
- [Architecture](docs/architecture.md)
- [Anonymization rules](docs/anonymization-rules.md)
- [Extraction plan](docs/extraction-plan.md)
- [Dataset policy](docs/dataset.md)

## Collaboration workflow

The GitHub repository is private. Work on a feature branch and open a pull request (PR) to merge into `main`; do not push directly to `main`.

Before every commit, run `git status` and check that no real CV, personal information, `.env`, token, or generated document is staged.
