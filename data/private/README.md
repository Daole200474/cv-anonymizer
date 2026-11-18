# data/private

## 1. What does this directory do? / Thư mục này làm gì?

This is the local-only runtime area for candidate files, generated results, review artifacts, and mappings.

Đây là vùng runtime chỉ dùng local cho CV ứng viên, kết quả sinh ra, artifact review và mapping.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `cv/raw/` — original PDF, DOCX, or image inputs before anonymization.
- `cv/converted/` — temporary PDF conversions made from DOCX inputs.
- `cv/anonymized/` — redacted PDF files and generated ZIP downloads.
- `cv/extracted/` — structured JSON extracted from anonymized CVs.
- `cv/reviews/` — offline HTML review pages and preview assets.
- `cv/audit/` — restricted mapping CSV and audit records that may link source values to replacements.
- `jd/raw/` — source JD files in TXT/Markdown format.
- `jd/normalized/` — validated JD JSON produced from a source JD.
- `inputs/import_staging/` — staged imported anonymized CV packages.
- `results/scoring/<run-id>/` — scoring results, manifests, and ranking HTML.
- `results/evaluation/` — saved evaluation batch reports.
- `services/api/` — API job metadata and per-job raw uploads, outputs, ZIP files, and mappings.
- `services/ui.sqlite3` — local recruiter UI database.
- `services/uploads/` — recruiter UI uploads before anonymization and retention cleanup.

Each folder has one pipeline role. Do not mix files between folders. Delete a completed test job from every related folder. If a new pipeline creates another artifact type, add a documented subdirectory here before writing files to it. All contents remain local-only and must be excluded from commits, uploads, and logs.

## 3. How do I use it? / Sử dụng như thế nào?

Use only on the local machine or approved internal server. Put CV inputs in `cv/raw/` and source JDs in `jd/raw/`. Never commit, upload, or paste its filenames/content into GitHub; delete test jobs after use.

Chỉ dùng trên máy local hoặc server nội bộ được duyệt. Đặt CV vào `cv/raw/`, JD gốc vào `jd/raw/`. Không commit, upload hoặc dán tên/nội dung file lên GitHub; xóa job test sau khi dùng.
