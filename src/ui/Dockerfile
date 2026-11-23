FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-nogui \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "jinja2>=3.1,<4" "python-multipart>=0.0.9,<1" "bcrypt>=4,<5" "cryptography>=43,<46" "pymupdf>=1.24,<2" "pypdf>=6.20,<7" "pydantic>=2.7,<3" "PyYAML>=6,<7" "python-docx>=1.1,<2" "Pillow>=10,<12" "docx2pdf>=0.1.8" "psycopg[binary]>=3.2,<4" "boto3>=1.34,<2" "jsonschema>=4.22,<5"
COPY src/ui /app/src/ui
COPY src/common /app/src/common
COPY src/scoring /app/src/scoring
COPY data/rubrics /app/data/rubrics
COPY src/extract/src/jd_extraction /app/src/extract/src/jd_extraction
COPY src/extract/schemas /app/src/extract/schemas
COPY src/extract/src/cv_extraction /app/src/extract/src/cv_extraction
# The anonymizer package is flat under src/anonymize/src.  The former
# cv_privacy_processor directory no longer exists, while the recruiter worker
# imports this source tree at runtime for the anonymize stage.
COPY src/anonymize/src /app/src/anonymize/src
CMD ["uvicorn", "src.ui.app:app", "--host", "0.0.0.0", "--port", "8001"]
