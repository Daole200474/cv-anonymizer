# src/anonymize

> [!IMPORTANT]
> **Phân định vai trò:** Đây là tài liệu **Hướng dẫn cài đặt, vận hành và lệnh chạy thực tế (How-to-run / Operational Guide)** cho module Anonymize.
> Để xem tài liệu thiết kế kiến trúc và đặc tả quy tắc che dữ liệu (**Design & Specification**), vui lòng xem tại [`docs/modules/anonymize.md`](../../docs/modules/anonymize.md).


## 1. What does this directory do? / Thư mục này làm gì?

This module redacts direct identifiers from local PDF and DOCX inputs and produces UUID-named anonymized PDF outputs.

Module này chỉ che thông tin định danh trực tiếp từ PDF và DOCX, sau đó tạo PDF ẩn danh tên UUID.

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

### First-time setup / Chạy lần đầu

Run these commands from the repository root. The virtual environment and package only need to be created and installed once (or again after dependency changes):

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr,server]"
python -m pytest
```

### Every later run / Chạy những lần sau

Open a new PowerShell, move to this directory, activate the existing environment, then choose the command you need:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
.\.venv\Scripts\Activate.ps1
```

```powershell
# Anonymize all supported input files
cv-anonymize anonymize-all

# Run the local test workflow
.\scripts\run-cv-test.ps1

# Anonymize one file by its name/path
cv-anonymize anonymize "<ten-file-cv>"

# Run tests only
python -m pytest
```

Do not run `py -3.12 -m venv .venv` or reinstall the package on every run. Repeat the setup commands only if `.venv` was deleted or `pyproject.toml` dependencies changed. Detailed server instructions are in [README_SERVER.md](README_SERVER.md); safety rules are in [AGENTS.md](../../AGENTS.md).

## 4. Private data directory rules / Quy tắc thư mục dữ liệu riêng tư

See [`data/private/README.md`](../../data/private/README.md) for the folder structure, data lifecycle, and privacy rules.

## 5. Post-redaction safety fallback / Xử lý khi hậu kiểm phát hiện PII còn sót

If post-redaction verification finds direct PII in a PDF output, the module performs
one local repair pass using the detector evidence already found for that document and
verifies the result again.  For uncommon producer-generated PDF structures that keep
selectable text after redaction, it safely flattens the already-redacted visual PDF and
adds back only an invisible, already-redacted text layer for downstream extraction.
If verification still detects PII, the output is deleted and the file remains blocked.
