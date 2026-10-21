# CV Anonymizer

Local Python tool that removes direct identifiers from a CV and produces an anonymized PDF.

It detects and redacts names, email addresses, phone numbers, personal URLs, address, date of birth, gender, national ID, QR/person portrait regions, and reference-contact names. The generated PDF is checked so detected identifiers are not extractable from its text layer.

## Data boundary

This project is the first step of the pipeline:

`private_inputs (original CV) → private_outputs (anonymized PDF) → cv-layout-extractor`

Do not place original CVs in the extractor project. `private_inputs` and `private_outputs` are ignored by Git.

## Setup

```powershell
cd C:\Users\DaoLe\Documents\KLTN\danamic\cv-anonymizer
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev,ocr]"
```

## Run

Put a source PDF in `private_inputs`, then anonymize one file:

```powershell
cv-anonymize anonymize "CV_LeDao_InternTester_VN"
```

To anonymize every PDF in `private_inputs`:

```powershell
cv-anonymize anonymize-all
```

For an explicit path and output directory:

```powershell
cv-anonymize anonymize-pdf --input .\private_inputs\source.pdf --output .\private_outputs\
```

The output uses a UUID filename. Copy that anonymized PDF into `..\cv-layout-extractor\anonymized_inputs\` before extracting its text and layout.

## Test

```powershell
python -m pytest
```

## Current limit

A PDF that has no readable text layer is rejected with `PDF_TEXT_LAYER_REQUIRED`. OCR redaction-to-PDF is intentionally not enabled yet; inspect these files separately before any downstream use.
