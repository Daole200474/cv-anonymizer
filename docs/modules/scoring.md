# Scoring module
- Status: draft
- Date: 2026-10-29
- Audience: AI implement, reviewers
- Scope: Deterministic CV-to-JD scoring. It does not define anonymization or UI behavior.
- Related files: [Pipeline](../pipeline.md), [Dataset policy](../dataset.md)

## Purpose
Compare extracted schema v1.0 data with a JD and return evidence-based scores.

## Input and output
- Input: extracted JSON in `data/private/extracted/` and a JD JSON.
- Output: score JSON in `data/private/scores/`.

## Test

```powershell
python -m pytest tests/test_ui.py
```

The scoring rubric is deterministic and must not invent candidate evidence.
