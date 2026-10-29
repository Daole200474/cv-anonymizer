# CV Anonymizer

## 1. What does this project do? / Dự án này làm gì?

This repository is an offline-first CV privacy and screening pipeline: it redacts direct identifiers, extracts structured data from anonymized CVs, scores candidates against a job description, and provides local review interfaces.

Repository này là pipeline bảo vệ và sàng lọc CV ưu tiên chạy offline: che thông tin định danh, trích xuất dữ liệu từ CV đã che, chấm điểm theo JD và cung cấp giao diện review local.

The overall flow is `raw CV → anonymize → extract → score with JD → local UI`; details are in [docs/pipeline.md](docs/pipeline.md).

Luồng tổng thể là `CV gốc → anonymize → extract → chấm theo JD → UI local`; chi tiết xem [docs/pipeline.md](docs/pipeline.md).

## 2. What does this project contain? / Dự án này chứa những gì?

- [AGENTS.md](AGENTS.md) — mandatory instructions for AI agents / hướng dẫn bắt buộc cho AI.
- [CONTRIBUTING.md](CONTRIBUTING.md) — branch, PR, review workflow / quy trình branch, PR, review.
- [docs/](docs/README.md) — technical documentation map / bản đồ tài liệu kỹ thuật.
- [data/](data/README.md) — data locations and safety rules / vị trí và quy tắc dữ liệu.
- [src/anonymize/](src/anonymize/README.md) — CV redaction module / module che CV.
- [src/extract/](src/extract/README.md) — structured extraction module / module trích xuất.
- [src/scoring/](src/scoring/README.md) — deterministic JD scoring / chấm điểm theo JD.
- [src/ui/](src/ui/README.md) — candidate and recruiter local UI / UI local.
- [src/e2e_local/](src/e2e_local/README.md) — synthetic integration check / kiểm thử tích hợp synthetic.
- [tests/](tests/README.md) — cross-module tests / test liên module.
- [.github/](.github/README.md) — CI and GitHub templates / CI và template GitHub.
- [report/](report/README.md) — local report, slides, and figures / báo cáo, slide, hình local.

## 3. How do I use it? / Sử dụng như thế nào?

From the repository root, install the anonymizer module and run its tests:

Từ thư mục gốc, cài module anonymizer và chạy test:

```powershell
cd .\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,ocr,server]"
python -m pytest
```

Use the linked module README for anonymize, extract, scoring, and UI commands. Before committing, read the [security rules](AGENTS.md) and never add real CVs, mappings, secrets, or `.env` files.

Dùng README của từng module để chạy anonymize, extract, scoring và UI. Trước khi commit, đọc [quy tắc an toàn](AGENTS.md) và không thêm CV thật, mapping, secret hoặc file `.env`.
