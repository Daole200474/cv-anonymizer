# CV Anonymizer

Local Python tool that removes direct identifiers from a CV and produces an anonymized PDF.

It detects and redacts names, email addresses, phone numbers, personal URLs, address, date of birth, gender, national ID, QR/person portrait regions, and reference-contact names. The generated PDF is checked so detected identifiers are not extractable from its text layer.

## Data boundary

This project is the first step of the pipeline:

`private_inputs (original CV) → private_outputs (anonymized PDF) → cv-layout-extractor`

Do not place original CVs in the extractor project. `private_inputs` and `private_outputs` are ignored by Git.

## Setup

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
```

## Activate the virtual environment / Kích hoạt virtual environment

Each time you open a new PowerShell window, activate the project's virtual environment before using the short `cv-anonymize` command:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize
.\.venv\Scripts\Activate.ps1
```

After activation, the prompt starts with `(.venv)`, for example:

```text
(.venv) PS C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\anonymize>
```

Mỗi lần mở cửa sổ PowerShell mới, hãy chạy hai lệnh trên để kích hoạt `.venv`. Khi thành công, đầu dòng lệnh sẽ có `(.venv)`.

If PowerShell blocks `Activate.ps1`, you can still run every command directly with `.\.venv\Scripts\cv-anonymize.exe`, as shown below.

Nếu PowerShell chặn file `Activate.ps1`, vẫn có thể chạy lệnh trực tiếp qua `.\.venv\Scripts\cv-anonymize.exe` như các ví dụ bên dưới.

## Run one CV / Chạy một CV

Put one source PDF or DOCX in `private_inputs`, then anonymize it by filename. The filename may include or omit the `.pdf` or `.docx` extension:

```powershell
.\.venv\Scripts\cv-anonymize.exe anonymize "synthetic_cv"
```

Đặt một CV PDF hoặc Word (.docx) vào thư mục `private_inputs`, sau đó chạy lệnh theo tên file. Có thể ghi hoặc không ghi đuôi `.pdf` / `.docx`.

## Run all input CVs / Chạy toàn bộ CV đầu vào

To anonymize every PDF and DOCX in `private_inputs`:

```powershell
.\.venv\Scripts\cv-anonymize.exe anonymize-all
```

Chạy lệnh trên để xử lý toàn bộ file PDF và Word (.docx) trong `private_inputs`.

Both commands write anonymized PDF files to `private_outputs`. The output uses a UUID filename. Copy that anonymized PDF into `..\cv-layout-extractor\anonymized_inputs\` before extracting its text and layout.

Cả hai lệnh đều tạo PDF đã ẩn danh trong `private_outputs`. Tên file đầu ra là UUID để không làm lộ tên file CV gốc. Chỉ chuyển file đã ẩn danh sang bước extract.

For an explicit path and output directory:

```powershell
.\.venv\Scripts\cv-anonymize.exe anonymize-pdf --input .\private_inputs\source.pdf --output .\private_outputs\
```

Nếu muốn chỉ rõ đường dẫn file đầu vào và thư mục đầu ra:

```powershell
.\.venv\Scripts\cv-anonymize.exe anonymize-pdf --input .\private_inputs\source.pdf --output .\private_outputs\
```

## Test

```powershell
python -m pytest
```

## Scanned PDF safety

Image-only PDF pages are processed with local OCR to obtain text and coordinates. Before an anonymized scan is exported, every scan page must be manually reviewed and OCR confidence must meet the configured threshold. First create and inspect the local review artifact, then pass `--manual-review-completed` only after that review:

```powershell
.\.venv\Scripts\cv-anonymize.exe review --input .\private_inputs\scan.pdf --output .\protected_reviews\
.\.venv\Scripts\cv-anonymize.exe anonymize-pdf --input .\private_inputs\scan.pdf --output .\private_outputs\ --manual-review-completed
```

If OCR cannot read a page or its confidence is too low, the command fails closed and creates no output PDF.
