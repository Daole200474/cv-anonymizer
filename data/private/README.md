# data/private

## 1. What does this directory do? / Thư mục này làm gì?

This is the local-only runtime area for candidate files, generated results, review artifacts, and mappings.

Đây là vùng runtime chỉ dùng local cho CV ứng viên, kết quả sinh ra, artifact review và mapping.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `raw/` — original PDF, DOCX, or image inputs before anonymization.
- `anonymized/` — redacted PDF files and generated ZIP downloads.
- `audit/` — restricted mapping CSV and audit records that may link source values to replacements.
- `api/` — API job metadata and per-job raw uploads, outputs, ZIP files, and mappings.
- `extracted/` — structured JSON extracted from anonymized CVs; keep only approved or synthetic results.
- `reviews/` — offline HTML review pages and preview assets.

Each folder has one pipeline role. Do not mix files between folders. Delete a completed test job from every related folder. If a new pipeline creates another artifact type, add a documented subdirectory here before writing files to it. All contents remain local-only and must be excluded from commits, uploads, and logs.

## 3. How do I use it? / Sử dụng như thế nào?

Use only on the local machine or approved internal server. Never commit, upload, or paste its filenames/content into GitHub; delete test jobs after use.

Chỉ dùng trên máy local hoặc server nội bộ được duyệt. Không commit, upload hoặc dán tên/nội dung file lên GitHub; xóa job test sau khi dùng.
