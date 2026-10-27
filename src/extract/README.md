# CV extraction

This module reads only anonymized PDFs from `data/private/anonymized/` and
writes one JSON file per document to the local-only `data/private/extracted/`.
The JSON contract follows `extracted_cv_sample.json`.

The first implementation is hybrid: PyMuPDF reconstructs text in PDF reading
order, a local multilingual encoder classifies short section headings when the
model is available, and deterministic parsers produce the structured fields.
The model is downloaded to `src/extract/models/`, which is ignored by Git.

Run from this directory:

```powershell
& ..\anonymize\.venv\Scripts\python.exe .\run_extract.py
```

Generated JSON and the manifest are local runtime artifacts and must not be
committed with real candidate data.

The default output directory is always resolved from the repository layout, so
the command can be run from the repository root or from `src/extract`:

```powershell
cd C:\Users\DaoLe\Documents\KLTN\cv-anonymizer
.\src\anonymize\.venv\Scripts\python.exe .\src\extract\run_extract.py
```

Results are written to:

```text
C:\Users\DaoLe\Documents\KLTN\cv-anonymizer\data\private\extracted\
```
