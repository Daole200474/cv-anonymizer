# Extract module
- Status: accepted
- Date: 2026-10-29
- Audience: AI implement, reviewers
- Scope: Extraction input/output and commands. Detailed research remains in `docs/extract/`.
- Related files: [Extraction method](../extract/phuong-phap-trich-xuat-chuan-cho-ai-implement.md), [Sample schema](../../src/extract/extracted_cv_sample.json)

## Purpose
Read anonymized PDFs only and produce one schema v1.0 JSON document per file.

## Input and output
- Input: `data/private/anonymized/`
- Output: `data/private/extracted/`
- Runtime model/cache: local and ignored by Git.

## Run

```powershell
.\src\extract\run-cv-extract.ps1 -Reader pymupdf
```

Use `-Reader auto`, `docling`, or `mineru` when the optional reader is installed.
Use `-Llm` only with an API key loaded from the environment.

## Test

```powershell
python -m pytest src\extract\test_extractor.py
```
