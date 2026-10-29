# Scoring module

## Purpose

Compare extracted CV JSON with a job description using a deterministic, explainable rubric.

## Inputs and outputs

- Input: schema v1.0 extracted JSON and a JD JSON.
- Output: criterion-level scores, evidence, gaps, and an overall score.

## Rubric and labeling

Start with equal weights and explicit evidence. Keep ranking separate from the recruiter’s final decision. Labelled synthetic CV/JD pairs are required before tuning weights or fine-tuning a model.

Implementation and test details: [`src/scoring/README.md`](../../src/scoring/README.md).
