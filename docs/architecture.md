# System architecture

## Current local architecture

The repository is split into four implementation modules:

```text
CV input
  → src/anonymize   → anonymized PDF
  → src/extract     → structured JSON
  → src/scoring     → score and explanation
  → src/ui          → local candidate/recruiter views
```

Runtime data stays under `data/private/`. The extract, scoring, and UI modules must never read `data/private/cv/raw/` directly; they consume anonymized outputs or structured results.

## Internal/server deployment boundary

The browser calls the FastAPI service. FastAPI calls the anonymize service and storage, and serves the Jinja2 UI/API responses. The database stores job and recruiter metadata; object storage stores file objects. The Google API is optional and receives anonymized text only when LLM enrichment is enabled.

```text
Browser
  → Nginx (internal deployment only)
  → FastAPI API/UI
      ├─→ anonymize module
      ├─→ SQLite/PostgreSQL metadata database
      ├─→ MinIO/RustFS object storage (local/internal test)
      └─→ Google Gemini API (optional, anonymized text only)
```

For a future approved production deployment, Nginx/FastAPI may run on an EC2 instance and object storage may use private S3. EC2, public domains, HTTPS, and AWS deployment are not part of the current local MVP and must not be assumed to be active.

Module-level commands and implementation details live in `docs/modules/` and the linked `src/*/README.md` files.
