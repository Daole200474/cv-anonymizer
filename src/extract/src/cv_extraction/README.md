# CV extraction package layout

`cv_extraction` owns the structured-CV side of the extraction module. It only
receives anonymized PDFs and never reads raw CV input.

## Processing boundaries

- `pipeline/` — orchestrates document reading and invokes the numbered stages.
- `contract/` — normalizes and validates the sole canonical CV JSON contract
  consumed by scoring.
- `stages/` — the ordered extraction steps:
  `01_coordinate_extraction`, `02_gemini_enrichment`,
  `03_contract_validation`, and `04_grid_zone_review`.
- `review/` — optional, local-only layout and visual-review artifacts. These
  artifacts never overwrite the canonical JSON used for scoring.

The former modules at this package root are compatibility facades only. New
code must import the owning package above rather than adding processing logic
to a root facade.
