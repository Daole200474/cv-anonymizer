# Extraction Plan
> Archived on 2026-10-29. The active module map is [docs/modules/extract.md](../modules/extract.md).

1. Accept only an anonymized document.
2. Extract text blocks and their coordinates from the PDF.
3. Reconstruct reading order for multi-column and table-based layouts.
4. Convert relevant content to structured JSON: skills, education, work experience, projects, and certificates.
5. Evaluate extraction quality against a labeled synthetic dataset using precision, recall, and F1 score.

The initial baseline is raw PyMuPDF block order. The proposed method compares it with a layout-aware XY-Cut reading-order step.
