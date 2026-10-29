# src/anonymize

## 1. What does this directory do? / Thư mục này làm gì?

This module redacts direct identifiers from local PDF, DOCX, and supported image inputs and produces UUID-named anonymized outputs.

Module này che thông tin định danh trực tiếp từ PDF, DOCX và image được hỗ trợ, sau đó tạo output ẩn danh tên UUID.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [pyproject.toml](pyproject.toml) — package and dependency definition / khai báo package và dependency.
- [src/](src/) — anonymization implementation / mã nguồn anonymize.
- [tests/](tests/) — anonymizer tests / test anonymizer.
- [config/](config/) — example and local policy configuration / cấu hình policy.
- [scripts/](scripts/) — local test scripts / script test local.
- [ui/](ui/README.md) — internal anonymizer UI / UI anonymizer nội bộ.
- [README_SERVER.md](README_SERVER.md) — server operation notes / ghi chú vận hành server.
- [Dockerfile](Dockerfile) — API container definition / định nghĩa container API.

## 3. How do I use it? / Sử dụng như thế nào?

From this directory create/activate `.venv`, install `python -m pip install -e ".[dev,ocr,server]"`, then run `cv-anonymize anonymize-all` or `.\scripts\run-cv-test.ps1`. Detailed server instructions are in [README_SERVER.md](README_SERVER.md); Git clone/branch/commit/push instructions are in [CONTRIBUTING.md](../../CONTRIBUTING.md); safety rules are in [AGENTS.md](../../AGENTS.md).

Từ thư mục này tạo/kích hoạt `.venv`, cài `python -m pip install -e ".[dev,ocr,server]"`, rồi chạy `cv-anonymize anonymize-all` hoặc `.\scripts\run-cv-test.ps1`. Hướng dẫn server ở [README_SERVER.md](README_SERVER.md); lệnh Git clone/branch/commit/push ở [CONTRIBUTING.md](../../CONTRIBUTING.md); quy tắc an toàn ở [AGENTS.md](../../AGENTS.md).

Minimal repository setup / Thiết lập repository tối thiểu:

```powershell
git clone https://github.com/Daole200474/cv-anonymizer.git
cd cv-anonymizer
git switch main
git pull --ff-only origin main
git switch -c feature/short-task-name
# sửa code rồi:
git add <file-da-sua>
git commit -m "feat: mo ta ngan gon"
git push -u origin feature/short-task-name
```

The complete branch, PR, and safety workflow is in [CONTRIBUTING.md](../../CONTRIBUTING.md).

Quy trình đầy đủ về branch, PR và an toàn xem tại [CONTRIBUTING.md](../../CONTRIBUTING.md).
