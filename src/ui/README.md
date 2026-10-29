# src/ui

## 1. What does this directory do? / Thư mục này làm gì?

This module provides the local candidate application and recruiter dashboard for job submissions.

Module này cung cấp giao diện candidate và dashboard recruiter local cho việc đăng tuyển và nhận CV.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [app.py](app.py) — FastAPI routes and local persistence / route FastAPI và lưu trữ local.
- [templates/](templates/) — Jinja HTML pages / các trang HTML Jinja.
- [static/](static/) — browser styles and assets / style và asset trình duyệt.
- [Dockerfile](Dockerfile) — local UI container / container UI local.

## 3. How do I use it? / Sử dụng như thế nào?

From the repository root run `uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001`, then open `http://127.0.0.1:8001/`.

Từ thư mục gốc chạy `uvicorn src.ui.app:app --reload --host 127.0.0.1 --port 8001`, rồi mở `http://127.0.0.1:8001/`.
