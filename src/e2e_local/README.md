# src/e2e_local

## 1. What does this directory do? / Thư mục này làm gì?

This module runs a synthetic end-to-end check across extraction, schema validation, scoring, and leakage scanning.

Module này chạy kiểm thử end-to-end synthetic qua extraction, validation schema, scoring và leakage scan.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [run.py](run.py) — synthetic pipeline runner / runner pipeline synthetic.
- [leakage.py](leakage.py) — synthetic PII leakage scan / scan rò rỉ PII synthetic.
- [__init__.py](__init__.py) — package marker / khai báo package.

## 3. How do I use it? / Sử dụng như thế nào?

From the repository root run `python -m src.e2e_local.run`; use it only with generated synthetic fixtures, never with real CVs.

Từ thư mục gốc chạy `python -m src.e2e_local.run`; chỉ dùng fixture synthetic, không dùng CV thật.
