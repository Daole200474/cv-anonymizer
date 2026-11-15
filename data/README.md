# Data

## 1. What does this directory do? / Thư mục này làm gì?

This directory defines where project inputs, generated outputs, and safe shared samples live. Real candidate data is local-only and ignored by Git.

Thư mục này quy định nơi chứa input, output sinh ra và sample an toàn. Dữ liệu ứng viên thật chỉ ở local và bị Git bỏ qua.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `private/` — local-only runtime data. Its working layout is grouped by data lifecycle and service ownership:
  - `cv/` — CV inputs and pipeline artifacts (`raw`, `converted`, `anonymized`, `extracted`, `reviews`, `audit`).
  - `jd/` — JD inputs and normalized JSON (`raw`, `normalized`).
  - `inputs/import_staging/` — staged imported anonymized CV packages.
  - `results/scoring/` and `results/evaluation/` — generated scoring and evaluation results.
  - `services/api/` — API job metadata, raw/anonymized objects, mappings and attachments.
  - `services/ui.sqlite3` and `services/uploads/` — local recruiter UI database and temporary uploads.
- `rubrics/` — optional location for reusable, non-sensitive evaluation rubrics when shared rubric data is present / vị trí tùy chọn cho rubric đánh giá dùng chung không nhạy cảm.

## 3. How do I use it? / Sử dụng như thế nào?

Place local CV input under `data/private/cv/raw/` and JD source files under `data/private/jd/raw/`; run the module command from [src/anonymize/README.md](../src/anonymize/README.md). Never commit or share `data/private/`; delete local runtime data after the test according to the retention policy.

Đặt CV input vào `data/private/cv/raw/`, JD gốc vào `data/private/jd/raw/`; chạy lệnh trong [README anonymize](../src/anonymize/README.md). Không commit hoặc chia sẻ `data/private/`; xóa dữ liệu runtime local sau test theo chính sách lưu trữ.
