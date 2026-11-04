# src/extract

## 1. What does this directory do? / Thư mục này làm gì?

This module reads anonymized PDFs and writes schema v1.0 structured JSON plus optional offline review artifacts.

Module này đọc PDF đã che và ghi JSON có cấu trúc theo schema v1.0, kèm artifact review offline nếu cần.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [scripts/](scripts/) — PowerShell and Python entrypoints for extraction and review / entrypoint PowerShell và Python.
- [src/cv_extraction/](src/cv_extraction/) — extraction package, readers, schema, and review builder / package extraction.
- [tests/](tests/) — extraction tests / test extraction.
- [extracted_cv_sample.json](extracted_cv_sample.json) — schema v1.0 sample / mẫu schema v1.0.
- Placeholder chuẩn là `[FULL_NAME]`, `[EMAIL]`, `[+84_PHONE]`, `[SCHOOL]` và `[ORGANIZATION]`. Suffix số như `[ORGANIZATION_1]` chỉ dùng khi cần phân biệt nhiều occurrence và phải được ghi trong `uncertain_fields`.
- [models/](models/) — local ignored model cache; never commit it.
- `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/` — local generated environment/cache; never commit them.
- Runtime JSON, manifests, and HTML reviews are written to `data/private/`, not this directory.

## 3. How do I use it? / Sử dụng như thế nào?

### First-time setup / Chạy lần đầu

Create a separate environment for extraction. Run once, or repeat only after deleting `.venv` or changing dependencies:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install pymupdf transformers
```

Install optional layout readers only when needed:

```powershell
python -m pip install "docling>=2,<3"
python -m pip install "mineru>=4,<5"
```

### Every later run / Chạy những lần sau

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\.venv\Scripts\Activate.ps1
```

Choose one reader. The script reads all anonymized PDFs from `data/private/cv/anonymized/` and writes JSON plus `manifest.json` to `data/private/cv/extracted/`:

```powershell
# Recommended fallback chain: Docling -> MinerU -> PyMuPDF
.\scripts\run-cv-extract.ps1 -Reader auto

# Lightweight local reader
.\scripts\run-cv-extract.ps1 -Reader pymupdf

# Optional layout-aware readers (must be installed first)
.\scripts\run-cv-extract.ps1 -Reader docling
.\scripts\run-cv-extract.ps1 -Reader mineru
```

Optional Gemini enrichment reads `LLM_API_KEY` and `LLM_MODEL` from the environment; it sends only anonymized text:

```powershell
.\scripts\run-cv-extract.ps1 -Reader pymupdf -Llm
```

The enrichment prompt is provider/model-independent: it requires JSON-only output
matching [`extracted_cv_sample.json`](extracted_cv_sample.json). The post-processor
normalizes common model variations (string-or-array fields, `tools_and_frameworks`,
GPA text, `YYYY/M` dates, nested projects and language objects), then validates the
contract before writing a file. Values that are inferred, ambiguous or estimated
must be listed in `uncertain_fields`; they are never silently converted into facts.
This makes changing `LLM_MODEL` safe without changing the downstream scoring code.

To create and open an offline visual review for one document, where `<document-id>` matches both the anonymized PDF and extracted JSON:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\scripts\run-cv-review.ps1 -DocumentId <document-id>
```

The review HTML is created in `data/private/cv/reviews/`. Do not commit files from `data/private/` or API keys.

### Candidate dashboard / Dashboard trực quan ứng viên

Open the offline dashboard to inspect one extracted JSON as a candidate card. The dashboard reads only the file you choose in the browser; it makes no network request and does not edit the JSON:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\scripts\run-cv-dashboard.ps1
```

Choose one JSON from `data/private/cv/extracted/`. Optionally paste a JD or choose a `.txt`/`.md` JD file. To customize role matching, choose `ui/role_profiles.json`; the default profiles are QA/Tester, Automation QA, Backend, Frontend and Data Analyst.

For a safe demo without CV data, use one of the synthetic files in `ui/demo-data/`: `candidate-qa.json`, `candidate-frontend.json` or `candidate-data.json`. Matching JD examples are available as `jd-manual-tester.txt`, `jd-frontend.txt`, `jd-automation-qa.txt`, `jd-backend-developer.txt` and `jd-data-analyst.txt`.

The six cards show extracted facts only: technical skills, tools, experience, education/GPA, certifications and languages. JD matching and role fit are derived review signals, not hiring decisions. Do not open or commit real CVs or files from `data/private/`.

To compare several synthetic/extracted candidates against a normalized JD JSON, open the offline ranking dashboard:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\scripts\run-cv-ranking.ps1
```

Select multiple candidate JSON files and `data/private/scored/<run-id>/normalized-jd.json`. The page sorts candidates by derived score and does not make network requests.
