# Extract module

## Purpose

Read anonymized CVs and produce schema v1.0 JSON without accessing raw CVs.

## Input and output

- Input: `data/private/anonymized/`
- Output: `data/private/extracted/` and optional `data/private/reviews/`
- Schema: [`src/extract/extracted_cv_sample.json`](../../src/extract/extracted_cv_sample.json)

## Method

Layout-aware reading, section detection, deterministic validation, and optional LLM enrichment. The detailed research pipeline is [`docs/research/giai-phap-trich-xuat-da-layout.md`](../research/giai-phap-trich-xuat-da-layout.md).

## Run and test

See [`src/extract/README.md`](../../src/extract/README.md) for setup, readers, Gemini configuration, and review commands.
