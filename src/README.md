# src

## 1. What does this directory do? / Thư mục này làm gì?

This directory contains the project implementation modules.

Thư mục này chứa các module triển khai của project.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [anonymize/](anonymize/README.md) — redact CV identifiers / che định danh CV.
- [extract/](extract/README.md) — extract structured data / trích xuất dữ liệu có cấu trúc.
- [scoring/](scoring/README.md) — score candidates against JD / chấm ứng viên theo JD.
- [ui/](ui/README.md) — local candidate/recruiter UI / UI local.
- `common/` — shared infrastructure used by multiple modules / hạ tầng dùng chung giữa các module.

The implementation is organized as four pipeline modules:

1. `anonymize` removes direct personal identifiers and produces a safe CV copy.
2. `extract` reconstructs reading order and extracts structured CV data.
3. `scoring` compares extracted data with a JD using an explainable rubric.
4. `ui` provides the local candidate/recruiter interface.

Data flows forward only:

```text
raw CV → anonymized CV → structured JSON → score and explanation
```

The `extract`, `scoring`, and `ui` modules must never access `data/private/cv/raw/` directly. Use their module README for implementation and run commands.
## 3. How do I use it? / Sử dụng như thế nào?

Use the README of the module you are changing; install dependencies in that module's environment before running its commands.

Dùng README của module đang sửa; cài dependency trong môi trường riêng của module trước khi chạy lệnh.

