# docs/e2e-local

## 1. What does this directory do? / Thư mục này làm gì?

This directory documents the synthetic end-to-end integration check. It is for regression testing, not real CV processing.

Thư mục này mô tả kiểm thử tích hợp end-to-end bằng dữ liệu synthetic. Nó dùng để regression test, không xử lý CV thật.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [README.md](README.md) — this scope and usage map / phạm vi và cách dùng.
- [00-kiem-ke.md](00-kiem-ke.md) — local E2E inventory / kiểm kê E2E local.

## 3. How do I use it? / Sử dụng như thế nào?

Run `python -m src.e2e_local.run` from the repository root when a synthetic integration check is needed. Generated artifacts stay under ignored `data/private/e2e-local/`.

Chạy `python -m src.e2e_local.run` từ thư mục gốc khi cần kiểm thử tích hợp synthetic. Output sinh ra nằm trong `data/private/e2e-local/` và bị Git bỏ qua.
