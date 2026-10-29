# Architecture
- Trang thai: accepted
- Ngay: 2026-10-29
- Doi tuong doc: Ca nhom
- Pham vi: File nay mo ta kien truc module va data flow. File nay KHONG noi ve lenh cai dat chi tiet.
- File lien quan: [Pipeline](pipeline.md), [Overview](overview.md)

The system is organized as four pipeline modules:

1. `anonymize`: removes direct personal identifiers and produces a safe CV copy.
2. `extract`: reconstructs reading order and extracts structured CV data.
3. `scoring`: compares extracted data with a JD using an explainable rubric.
4. `ui`: lets recruiters upload CVs, review rankings, filters, and score explanations.

Data flows only forward: raw CV → anonymized CV → structured JSON → score and explanation. The extraction, scoring, and UI modules must never access `data/private/raw/`.

See [pipeline.md](pipeline.md) for the complete process.
