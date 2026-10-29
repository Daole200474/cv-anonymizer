# tests

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains cross-module regression tests for the repository.

Thư mục này chứa regression test liên module của repository.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [test_e2e_local.py](test_e2e_local.py) — synthetic integration tests / test tích hợp synthetic.
- [test_ui.py](test_ui.py) — local UI authentication and upload tests / test auth và upload UI.

## 3. How do I use it? / Sử dụng như thế nào?

From the repository root run `python -m pytest src/anonymize/tests tests -q`. Tests use synthetic fixtures and must not read real `data/private` files.

Từ thư mục gốc chạy `python -m pytest src/anonymize/tests tests -q`. Test dùng fixture synthetic và không được đọc file thật trong `data/private`.
