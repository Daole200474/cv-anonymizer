# CV extraction

This module reads only anonymized PDFs from `data/private/anonymized/` and
writes one JSON file per document to the local-only `data/private/extracted/`.
The JSON contract follows `extracted_cv_sample.json`.

The pipeline is hybrid: a selectable PDF layout reader produces text in reading
order, a local multilingual encoder classifies short section headings when the
model is available, and deterministic parsers produce the structured fields.
The default `auto` reader tries Docling, then MinerU, and finally falls back to
PyMuPDF so the module still works offline without optional layout packages.
The model is downloaded to `src/extract/models/`, which is ignored by Git.

Extraction uses a separate virtual environment at `src/extract/.venv`. Do not
install Docling or MinerU into `src/anonymize/.venv`, because their large native
dependencies can conflict with the anonymizer/API environment.

## Chạy một lệnh giống workflow anonymize

Sau khi đã tạo `src/extract/.venv` và cài dependencies, chạy từ bất kỳ thư mục
nào trong PowerShell:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\extract\run-cv-extract.ps1
```

Script mặc định dùng Docling, đọc toàn bộ PDF trong
`data/private/anonymized/`, rồi ghi JSON vào `data/private/extracted/`.
Có thể chọn reader khác:

```powershell
.\src\extract\run-cv-extract.ps1 -Reader auto
.\src\extract\run-cv-extract.ps1 -Reader pymupdf
.\src\extract\run-cv-extract.ps1 -Reader mineru
```

Nếu PowerShell chặn chạy script, dùng trong terminal hiện tại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Run from this directory:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install pymupdf "docling>=2,<3" transformers
python .\run_extract.py --reader docling
```

Generated JSON and the manifest are local runtime artifacts and must not be
committed with real candidate data.

The default output directory is always resolved from the repository layout, so
the command can be run from the repository root or from `src/extract`:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\extract\.venv\Scripts\python.exe .\src\extract\run_extract.py --reader docling
```

Chọn reader cụ thể để benchmark:

```powershell
# PyMuPDF: nhẹ, chạy trong môi trường extraction
.\src\extract\.venv\Scripts\python.exe .\src\extract\run_extract.py --reader pymupdf

# Docling: layout-aware, chạy local sau khi cài package
.\src\extract\.venv\Scripts\python.exe -m pip install "docling>=2,<3"
.\src\extract\.venv\Scripts\python.exe .\src\extract\run_extract.py --reader docling

# MinerU: layout-aware/OCR, cài local CLI sau khi chuẩn bị model theo hướng dẫn MinerU
.\src\extract\.venv\Scripts\python.exe -m pip install "mineru>=4,<5"
.\src\extract\.venv\Scripts\python.exe .\src\extract\run_extract.py --reader mineru
```

`--reader auto` là lựa chọn khuyến nghị khi chạy thực tế. `--reader docling`
hoặc `--reader mineru` sẽ báo lỗi rõ ràng nếu package/CLI chưa được cài; không
im lặng đổi sang reader khác để kết quả benchmark không bị trộn phương pháp.

### Lỗi Windows `WinError 1314` khi Docling tải model

Docling tải model từ Hugging Face ở lần chạy đầu. Nếu Windows báo
`A required privilege is not held by the client`, hãy chọn một trong hai cách:

1. Windows Settings → System → For developers → bật **Developer Mode**, rồi mở
   lại terminal và chạy lại lệnh Docling.
2. Đóng terminal, mở PowerShell bằng **Run as administrator**, rồi chạy lại.

Đây là quyền tạo symbolic link trong model cache, không phải lỗi của file CV.

Mỗi lần chạy ghi reader đã chọn vào `manifest.json`, giúp so sánh kết quả giữa
Docling, MinerU và PyMuPDF.

Results are written to:

```text
C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\data\private\extracted\
```
