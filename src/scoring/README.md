# src/scoring

## 1. What does this directory do? / Thư mục này làm gì?

This module computes deterministic, evidence-based candidate scores against a job description.

Module này chấm điểm ứng viên theo JD bằng rubric deterministic và evidence rõ ràng.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [rubric.py](rubric.py) — scoring rules / luật chấm điểm.
- [cli.py](cli.py) — scoring command-line entry / entry point CLI.
- [__init__.py](__init__.py) — package marker / khai báo package.

## 3. How do I use it? / Sử dụng như thế nào?

Use the scoring CLI from the repository root with extracted JSON and a JD JSON; run `python -m pytest tests/test_ui.py` for the current cross-module smoke test.

Dùng scoring CLI từ thư mục gốc với JSON extraction và JD JSON; chạy `python -m pytest tests/test_ui.py` để smoke test liên module hiện tại.
