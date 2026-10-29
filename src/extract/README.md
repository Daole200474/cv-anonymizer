# src/extract

## 1. What does this directory do? / Thư mục này làm gì?

This module reads anonymized PDFs and writes schema v1.0 structured JSON plus optional offline review artifacts.

Module này đọc PDF đã che và ghi JSON có cấu trúc theo schema v1.0, kèm artifact review offline nếu cần.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [run-cv-extract.ps1](run-cv-extract.ps1) — normal extraction command / lệnh extraction thường dùng.
- [run-cv-review.ps1](run-cv-review.ps1) — offline visual review command / lệnh review trực quan offline.
- [run_extract.py](run_extract.py) — extraction runner / runner extraction.
- [extractor.py](extractor.py) — layout and field extraction / trích xuất layout và trường.
- [schema.py](schema.py) — schema normalization and validation / chuẩn hóa và kiểm tra schema.
- [extracted_cv_sample.json](extracted_cv_sample.json) — schema v1.0 sample / mẫu schema v1.0.
- [models/](models/) — local ignored model cache / cache model local bị bỏ qua.

## 3. How do I use it? / Sử dụng như thế nào?

Create/activate `src/extract/.venv`, install its reader dependencies, then from the repository root run `.\src\extract\run-cv-extract.ps1 -Reader pymupdf`. Input is `data/private/anonymized/`; output is `data/private/extracted/`.

Tạo/kích hoạt `src/extract/.venv`, cài dependency reader, rồi từ thư mục gốc chạy `.\src\extract\run-cv-extract.ps1 -Reader pymupdf`. Input là `data/private/anonymized/`; output là `data/private/extracted/`.
