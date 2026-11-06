# Extract module

## Purpose

Read anonymized CVs and normalize recruitment JDs into validated JSON without accessing raw CVs.

## Input and output

- Input: `data/private/cv/anonymized/`
- Output: `data/private/cv/extracted/` and optional `data/private/cv/reviews/`
- CV schema: [`src/extract/schemas/extracted_cv_sample.json`](../../src/extract/schemas/extracted_cv_sample.json)
- JD parser: [`src/extract/src/jd_extraction/`](../../src/extract/src/jd_extraction/)

## Method

Layout-aware reading, section detection, deterministic validation, and optional LLM enrichment. Research notes are kept with the literature inventory in [`report/papers/extract/README.md`](../../report/papers/extract/README.md).

## Run and test

See [`src/extract/README.md`](../../src/extract/README.md) for setup, readers, Gemini configuration, and review commands.
