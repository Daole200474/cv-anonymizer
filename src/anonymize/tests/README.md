# src/anonymize/tests

## 1. What does this directory do? / Thư mục này làm gì?

This directory tests anonymizer detectors, extractors, redaction, policy behavior, API, and security safeguards.

Thư mục này kiểm thử detector, extractor, redaction, policy, API và cơ chế bảo mật của anonymizer.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- `test_*.py` — synthetic unit and integration tests / test unit và integration synthetic.
- [fixtures_synthetic/](fixtures_synthetic/) — safe synthetic fixtures / fixture synthetic an toàn.

## 3. How do I use it? / Sử dụng như thế nào?

From `src/anonymize/`, run `python -m pytest tests -q`. Tests must remain synthetic and must not stage files from `data/private/`.

Từ `src/anonymize/`, chạy `python -m pytest tests -q`. Test phải dùng dữ liệu synthetic và không stage file từ `data/private/`.

## Synthetic evaluation / Đánh giá synthetic

The direct-PII benchmark is committed at
[`data/samples/synthetic_pii_eval.json`](../../../data/samples/synthetic_pii_eval.json).
It reports precision, recall and F1 by PII type without reading or writing any
private runtime data:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\anonymize\.venv\Scripts\python.exe .\src\anonymize\scripts\evaluate_synthetic.py
```

The benchmark is a regression signal for the included synthetic cases. It is
not a claim about performance on real CVs; any real-data evaluation must remain
local and follow the project data policy.
