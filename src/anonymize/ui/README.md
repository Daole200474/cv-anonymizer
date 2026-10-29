# src/anonymize/ui

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains the internal anonymizer upload/review UI served by the anonymizer API; it is not the recruiter UI.

Thư mục này chứa UI upload/review anonymizer nội bộ do API anonymizer phục vụ; đây không phải recruiter UI.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [index.html](index.html) — static upload, policy, preview, and download UI / UI upload, policy, preview và download.

## 3. How do I use it? / Sử dụng như thế nào?

Start the anonymizer API from [src/anonymize/README.md](../README.md), then open `http://127.0.0.1:8000/`; do not expose raw CVs or mapping data in the browser.

Chạy API anonymizer theo [README src/anonymize](../README.md), sau đó mở `http://127.0.0.1:8000/`; không hiển thị CV gốc hoặc mapping trên trình duyệt.
