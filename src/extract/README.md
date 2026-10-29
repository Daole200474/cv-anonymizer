	

# CV extraction

## Lệnh review nhanh

Khi đã có PDF đã che và JSON tương ứng, thay `DocumentId` bằng ID của CV:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\extract\run-cv-review.ps1 `
  -DocumentId 24714f2c-9ef3-4085-8f48-2ce8ae9a3795
```

Lệnh này tự tạo và mở giao diện review offline trong trình duyệt.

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

## Thiết lập lần đầu

Chỉ cần chạy một lần để tạo môi trường extraction:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install pymupdf "docling>=2,<3" transformers
```

## Cách chạy thường dùng

Extraction có môi trường riêng, không dùng chung với anonymizer. Thực hiện
đúng thứ tự sau:

```powershell
# Bước 1: vào thư mục extraction
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract

# Bước 2: kích hoạt môi trường extraction
.\.venv\Scripts\Activate.ps1
```

Sau đó chọn **một** trong các lệnh sau:

```powershell
# Khuyến nghị: tự thử Docling → MinerU → PyMuPDF
.\run-cv-extract.ps1 -Reader auto

# Chỉ dùng PyMuPDF (nhẹ và nhanh)
.\run-cv-extract.ps1 -Reader pymupdf

# Chỉ dùng Docling (layout-aware)
.\run-cv-extract.ps1 -Reader docling

# Chỉ dùng MinerU (layout-aware/OCR)
.\run-cv-extract.ps1 -Reader mineru
```

Script đọc toàn bộ PDF đã che trong `data/private/anonymized/` và ghi JSON vào
`data/private/extracted/`.

Nếu PowerShell chặn chạy script, dùng trong terminal hiện tại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Generated JSON and the manifest are local runtime artifacts and must not be
committed with real candidate data.

## Cài reader và chạy nâng cao

Thông thường Đạo chỉ cần dùng `run-cv-extract.ps1`. Các lệnh dưới đây dành cho
việc cài package hoặc benchmark trực tiếp, không cần dùng trong quy trình hằng
ngày:

```powershell
# Cài Docling trong môi trường extraction
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\.venv\Scripts\python.exe -m pip install "docling>=2,<3"

# Cài MinerU trong môi trường extraction
.\.venv\Scripts\python.exe -m pip install "mineru>=4,<5"

# Chạy trực tiếp runner Python nếu cần debug
.\.venv\Scripts\python.exe .\run_extract.py --reader pymupdf
.\.venv\Scripts\python.exe .\run_extract.py --reader docling
.\.venv\Scripts\python.exe .\run_extract.py --reader mineru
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

## Gemini LLM enrichment (optional)

The normal command is offline and does not call Gemini. To enable the optional
second pass, set `LLM_API_KEY` and `LLM_MODEL` in the current
PowerShell session, then run:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer

$env:LLM_API_KEY="YOUR_GEMINI_API_KEY"
$env:LLM_MODEL="gemini-3.6-flash"

.\src\extract\run-cv-extract.ps1 -Reader pymupdf -Llm
```

This writes the enriched JSON to `data\private\extracted`. The native Gemini
endpoint is used; `gemini-3.6-flash` is the default stable model. Never commit the
API key or send non-anonymized CVs to an external model.
