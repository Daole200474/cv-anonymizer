# CV extraction

## Lệnh review nhanh

Khi đã có PDF đã che và JSON tương ứng, chỉ cần thay `DocumentId` bằng ID CV:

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
The main method is PyMuPDF with layout-aware reading order. Docling and MinerU
are optional benchmark readers for difficult CVs; they are not the default
pipeline.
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
python -m pip install pymupdf transformers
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
# Khuyến nghị: phương pháp chính PyMuPDF + layout ordering
.\run-cv-extract.ps1 -Reader pymupdf

# Baseline: block order thô để so sánh
.\run-cv-extract.ps1 -Reader baseline

# Chỉ dùng Docling (layout-aware)
.\run-cv-extract.ps1 -Reader docling

# Chỉ dùng MinerU (layout-aware/OCR)
.\run-cv-extract.ps1 -Reader mineru
```

Script đọc toàn bộ PDF đã che trong `data/private/anonymized/` và ghi JSON vào
`data/private/extracted/`.

`baseline` là cách đọc block thô để benchmark. `pymupdf` là phương pháp layout
chính. `docling`, `mineru` và `auto` chỉ dùng khi muốn so sánh trên CV khó.

Nếu PowerShell chặn chạy script, dùng trong terminal hiện tại:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## Review trực quan offline

Sau khi đã có một PDF đã che và JSON tương ứng, tạo trang review bằng một lệnh:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\extract\run-cv-review.ps1 -DocumentId 24714f2c-9ef3-4085-8f48-2ce8ae9a3795
```

Script tự tạo và mở file HTML bằng trình duyệt. Trang review không cần server
và không upload dữ liệu. Màn hình chính chỉ giữ ảnh PDF với khung
màu theo section và thanh legend cố định khi cuộn. Màu xanh là field đúng,
vàng là uncertain, đỏ là thiếu/sai định dạng. Bảng JSON chỉ dùng trong bước
review nâng cao khi cần chỉnh trực tiếp.

Nếu chỉ muốn tạo file mà không mở trình duyệt:

```powershell
.\src\extract\run-cv-review.ps1 `
  -DocumentId 24714f2c-9ef3-4085-8f48-2ce8ae9a3795 `
  -NoOpen
```

Ground truth được tải xuống từ trình duyệt dưới dạng
`ground-truth-<document_id>.json`; bản sửa cũng được lưu tạm trong
`localStorage`. File HTML review và JSON ground truth đều là dữ liệu local-only,
không commit lên Git.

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

`--reader docling` hoặc `--reader mineru` sẽ báo lỗi rõ ràng nếu package/CLI
chưa được cài; không im lặng đổi sang reader khác để kết quả benchmark không bị
trộn phương pháp.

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
