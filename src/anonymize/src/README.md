# cv_privacy_processor

## 1. What does this directory do? / Thư mục này làm gì?

This package implements the anonymizer intake, detection, redaction, validation, review, API, and storage boundaries.

Package này triển khai intake, detection, redaction, validation, review, API và boundary storage của anonymizer.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `*.py` at this level — pipeline, models, policy, API, and storage / pipeline, model, policy, API và storage.
- [detectors/](detectors/) — identifier detection rules / luật phát hiện định danh.
- [extractors/](extractors/) — PDF, DOCX, image, layout, and OCR readers / reader PDF, DOCX, image, layout, OCR.

## 3. How do I use it? / Sử dụng như thế nào?

Use the public CLI and API documented in [src/anonymize/README.md](../../README.md); do not import internal modules as a replacement for the public interface.

Dùng CLI và API công khai được mô tả trong [README src/anonymize](../../README.md); không dùng module nội bộ thay cho public interface.
