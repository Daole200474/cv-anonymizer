# src/extract

## 1. What does this directory do? / Thư mục này làm gì?

This module reads anonymized PDFs and writes canonical structured CV JSON plus optional offline review artifacts.

Module này đọc PDF đã che và ghi một JSON CV canonical duy nhất, kèm artifact review offline nếu cần.

## 2. What does this directory contain? / Thư mục này chứa những gì?

- [scripts/](scripts/) — PowerShell and Python entrypoints for extraction and review / entrypoint PowerShell và Python.
- [src/cv_extraction/](src/cv_extraction/README.md) — CV pipeline, canonical contract, ordered stages, and local review artifacts / xử lý CV.
- [src/jd_extraction/](src/jd_extraction/) — JD TXT/Markdown/JSON normalization and validation / xử lý JD.
- [tests/](tests/) — extraction tests / test extraction.
- [schemas/](schemas/) — canonical CV and JD schema samples and contracts / mẫu và contract schema CV, JD chuẩn.

### CV extraction stages / Các giai đoạn trích xuất CV

The main CV pipeline is organised in importable Python packages under
`src/cv_extraction/stages/`:

1. `stage_01_coordinate_extraction/` — reads the anonymized PDF and creates
   deterministic section evidence, including unassigned text and warnings.
2. `stage_02_gemini_enrichment/` — sends only anonymized text and Stage 01
   evidence to Gemini for source-bounded structure repair.
3. `stage_03_contract_validation/` — normalizes and validates the privacy-safe
   contract before scoring JSON is written; it excludes redacted identifiers.
4. `stage_04_grid_zone_review/` — creates independent Grid-zone review
   evidence; it never overwrites the canonical scoring JSON.

`pipeline/stages.py` provides the stable import names for the extraction stages.
The package layout is documented in [src/cv_extraction/README.md](src/cv_extraction/README.md):
`pipeline/` owns orchestration, `contract/` owns canonical JSON rules, and
`review/` owns optional local-only review artifacts.
- [schemas/cv.schema.json](schemas/cv.schema.json) — type-only canonical CV field template.
- [schemas/jd.schema.json](schemas/jd.schema.json) — type-only normalized JD field template.
- The CV extractor runs once. Scoring reads only the six required matching groups; optional display fields are never required for scoring.
- Placeholder từ PDF đã che được dùng để bảo vệ source text, nhưng không được ghi vào canonical CV JSON. `uncertain_fields` chỉ ghi nhận việc loại trừ đó, không sao chép placeholder.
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

For visual layout-region detection with Paddle, install the local-only optional dependency:

```powershell
python -m pip install "paddleocr>=3,<4" "paddlepaddle>=3,<4"
```

### Every later run / Chạy những lần sau

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\.venv\Scripts\Activate.ps1
```

The default command uses coordinate-aware extraction plus Gemini. It reads all anonymized PDFs from `data/private/cv/anonymized/` and writes canonical JSON plus `manifest.json` to `data/private/cv/extracted/`:

`layout-gemini` is the default reader. It uses a coordinate-rule section baseline, then sends anonymized CV text and that deterministic evidence to Google Gemini; it requires `LLM_API_KEY`, blocks a document if Gemini fails validation, and must only be used where this outbound processing has been approved. Use `pymupdf` for a fully local fallback.

```powershell
# Default main pipeline: coordinate-aware evidence + Gemini
.\scripts\run-cv-extract.ps1

# Resume an interrupted batch or run with bounded parallel workers
python .\scripts\run_extract.py --reader layout-gemini --workers 2 --resume

# Fully local fallback / benchmark
.\scripts\run-cv-extract.ps1 -Reader pymupdf

# Optional layout-aware readers (must be installed first)
.\scripts\run-cv-extract.ps1 -Reader docling
.\scripts\run-cv-extract.ps1 -Reader mineru
```

Optional Gemini enrichment for a non-default local reader reads `LLM_API_KEY` and `LLM_MODEL` from the environment; it sends only anonymized text:

```powershell
.\scripts\run-cv-extract.ps1 -Reader pymupdf -Llm
```

The enrichment prompt is provider/model-independent: it requires JSON-only output
matching [`schemas/cv.schema.json`](schemas/cv.schema.json). The post-processor
normalizes common model variations (string-or-array fields, `tools_and_frameworks`,
GPA text, `YYYY/M` dates, legacy nested projects and language objects) into root
`projects[]`, then validates the
contract before writing a file. Values that are inferred, ambiguous or estimated
must be listed in `uncertain_fields`; they are never silently converted into facts.
This makes changing `LLM_MODEL` safe without changing the downstream scoring code.

### Normalize a private JD corpus / Chuẩn hóa bộ JD private

The JD corpus remains local-only. The following command creates a stable
development/holdout split from file hashes and writes only development-set
normalized JSON plus an aggregate manifest to a private output directory. The
holdout files are deliberately not sent to Gemini unless `--include-holdout`
is supplied for a final evaluation run. Before every Gemini call,
the parser removes benefits, compensation, contact details, work schedule and
location from the transient prompt. The original JD files are never changed.

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
python .\src\extract\scripts\normalize_jd_corpus.py `
  --input-dir .\data\private\jd\raw `
  --output-dir .\data\private\jd\normalized\corpus-v1 `
  --holdout-percent 25 `
  --dry-run
```

Remove `--dry-run` only after checking the aggregate manifest. The full run
uses the configured `LLM_API_KEY`; it does not print JD text or file names.
Each Development JD is retried once only if Gemini returns JSON that fails the
JD schema; this prevents a transient malformed model response from becoming a
permanent corpus failure. Use `--normalization-attempts 1` to disable it.
If an interrupted or partially-invalid run already has normalized JSON files,
rerun with `--resume` to retain those files and retry only the missing ones.
The manifest reports only non-sensitive aggregate error codes.
After tuning on Development, run `--only-holdout` with a separate output
directory to measure schema stability on the untouched holdout set.

### Evaluate the live JD parser with synthetic cases / Đánh giá parser JD bằng dữ liệu tổng hợp

The repeatable benchmark contains only synthetic JDs. It compares the live
parser output with an independently written expected contract, then stores a
local-only summary. It calls the configured LLM and therefore consumes API
quota; it never reads the private JD corpus.

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
python .\src\extract\scripts\evaluate_jd_parser.py --live `
  --output .\data\private\results\evaluation\jd-parser-benchmark-v1.json
```

The console prints only aggregate counts. Open the local JSON report to see
which requirement class was missing, incorrectly retained, or misclassified.

To create and open an offline visual review for one document, where `<document-id>` matches both the anonymized PDF and extracted JSON:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\src\extract
.\scripts\run-cv-review.ps1 -DocumentId <document-id>
```

The review HTML is created in `data/private/cv/reviews/`. Do not commit files from `data/private/` or API keys.

The extraction module no longer ships a standalone JSON visualization dashboard. Use the review HTML generated by `run-cv-review.ps1` for visual source-to-field inspection, and use the scoring module to produce deterministic `ranking.html` reports from validated CV/JD JSON.

To inspect field regions before extraction, generate a local layout overlay for one anonymized PDF:

```powershell
python .\scripts\run-layout-review.py --input ..\..\data\private\cv\anonymized\<document-id>.pdf --output ..\..\data\private\cv\layout-reviews\<document-id>
```

The default provider is Paddle `PP-DocLayout_plus-L`. It detects visual regions such as `text`, `paragraph_title`, and `table`; then the local semantic step assigns PDF text inside those regions to CV fields. Text missed by the visual model is retained as an explicit `text_fallback` region sourced from the anonymized PDF text layer, never silently discarded or presented as Paddle output. The baseline output contains `01-layout-regions.json`, `02-layout-overlay.html`, `04-region-text-blocks.json`, `05-field-regions.json`, `06-field-overlay.html`, rendered page images, and `03-layout-summary.json`.

The same local review also creates `07-grid-zones.json` and `08-grid-zone-field-overlay.html`. A page may contain several vertical grid zones, each with its own one-, two-, or three-lane layout. A recognized heading only anchors content beneath it inside its own lane, until the next recognized heading in that lane. Visual gaps, cards and tables help find zones but never create a new CV field by themselves. Content without a compatible heading anchor is labelled `other` and excluded; date rows use the nearest preceding heading when lane geometry is ambiguous. The grid-zone overlay has an `Ẩn vùng bao` control for inspecting the rendered CV without annotation, then showing all annotations again. These artifacts do not change canonical extracted JSON or scoring. `04-region-text-blocks.json` and all review artifacts are local-only and must not be committed. The first use downloads the model cache locally. On Windows CPU the command disables Paddle oneDNN for this detector because the current Paddle runtime is incompatible with this model under oneDNN.

Use the prior rule-based field-region review only when comparing results or when Paddle is unavailable:

```powershell
python .\scripts\run-layout-review.py --layout-provider rules --input ..\..\data\private\cv\anonymized\<document-id>.pdf --output ..\..\data\private\cv\layout-reviews\<document-id>-rules
```

To create one local review set for every anonymized PDF, run the batch command. It creates `batch-manifest.json` and `index.html`; the index links to the raw layout, baseline field overlay, and grid-zone field overlay for each anonymous document ID.

```powershell
python .\scripts\run-layout-batch-review.py --input-dir ..\..\data\private\cv\anonymized --output ..\..\data\private\cv\layout-reviews\batch-review
```

To compare Grid-zone field assignment with another section extractor, create local-only section-text evidence from a completed Grid-zone batch. This output is review-stage evidence, not canonical JSON for scoring:

```powershell
python .\scripts\run-grid-zone-extract.py --review-root ..\..\data\private\cv\layout-reviews\batch-review --output ..\..\data\private\cv\extracted\grid-zone-review
```

Recognized review fields include `interests` for headings such as `Sở thích`, `Interests`, and `Hobbies`; this field remains separate from skills and is not used for scoring.
The review also labels languages, courses, portfolio, publications, references, licenses, achievements, and clear unknown all-caps headings. Each local region includes an `action`: `extract`, `ignore`, `classify_before_extract`, `review`, or `exclude`.
