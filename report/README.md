# report

## 1. What does this directory do? / Thư mục này làm gì?

This directory is reserved for local research reports, presentation slides, and figures.

Thư mục này dành cho báo cáo nghiên cứu, slide thuyết trình và hình minh họa local.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [slides/](slides/) — presentation files / file slide.
- [figures/](figures/) — figures and charts / hình và biểu đồ.
- [papers/](papers/) — literature organized in four module folders and one shared `references.xlsx` workbook / tài liệu chia theo bốn module và một workbook `references.xlsx` dùng chung.

## 3. How do I use it? / Sử dụng như thế nào?

Keep generated or sensitive report artifacts local unless they are synthetic and explicitly approved for Git. Follow [AGENTS.md](../AGENTS.md) before committing.

Giữ artifact báo cáo sinh ra hoặc nhạy cảm ở local trừ khi là synthetic và được duyệt để commit. Đọc [AGENTS.md](../AGENTS.md) trước khi commit.

Paper PDFs are kept local by default because publication licenses may restrict redistribution. Commit only metadata, DOI/links, and analysis notes unless the paper license explicitly permits redistribution.

## Reproducible synthetic evaluation

The repository includes a small, fully synthetic direct-PII benchmark at
[`data/samples/synthetic_pii_eval.json`](../data/samples/synthetic_pii_eval.json).
Run the evaluation from the repository root:

```powershell
.\src\anonymize\.venv\Scripts\python.exe .\src\anonymize\scripts\evaluate_synthetic.py
```

It prints per-entity and micro precision, recall and F1 without reading or
writing private runtime data. At the committed baseline, the nine synthetic
labels produce 1.0000 micro precision, recall and F1. This is a regression
benchmark, not a claim of equivalent performance on real CVs. Any experiment
on real documents remains local and must report its sample selection, manual
labeling method, policy configuration and limitations.

Mặc định chỉ giữ PDF bài báo ở máy local vì giấy phép xuất bản có thể hạn chế việc phân phối lại. Chỉ commit metadata, DOI/link và ghi chú phân tích, trừ khi giấy phép cho phép chia sẻ.
