# Internal CV anonymizer UI

This folder contains the small HTML/CSS/JavaScript page used only for the
anonymization boss-test flow. It is served by the FastAPI app; it is not a
candidate upload portal or a recruiter/JD UI.

Run the API from `src/anonymize`:

```powershell
python -m pip install -e ".[dev,ocr,server]"
python -m uvicorn cv_privacy_processor.api:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/`. The page can upload one or many PDF/DOCX files,
configure school/company/date-of-birth/gender redaction, poll job status,
download the whole job or selected files as a ZIP, preview up to three
anonymized PDFs in the browser, and delete jobs. It never displays the
mapping table or offers a raw-CV download.
