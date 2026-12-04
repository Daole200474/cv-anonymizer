FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-nogui \
    && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir "fastapi>=0.115,<1" "opentelemetry-api>=1.44,<1.46" "uvicorn[standard]>=0.30,<1" "jinja2>=3.1,<4" "python-multipart>=0.0.9,<1" "bcrypt>=4,<5" "cryptography>=43,<46" "pymupdf>=1.24,<2" "pypdf>=6.20,<7" "pydantic>=2.7,<3" "PyYAML>=6,<7" "python-docx>=1.1,<2" "Pillow>=10,<12" "docx2pdf>=0.1.8" "psycopg[binary]>=3.2,<4" "boto3>=1.34,<2" "jsonschema>=4.22,<5"
RUN pip install --no-cache-dir "fastembed==0.7.4"
# Bake public model weights into the image; no model download during CV processing.
ENV SCORING_SEMANTIC_MODEL=sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 \
    SCORING_MODEL_CACHE_DIR=/opt/cv-anonymizer/fastembed \
    SCORING_MODEL_LOCAL_ONLY=1 \
    SCORING_SEMANTIC_THREADS=1 \
    SCORING_SEMANTIC_BATCH_SIZE=8 \
    SCORING_VECTOR_CACHE_SIZE=1024
COPY src/scoring/semantic.py src/scoring/prepare_model.py /app/src/scoring/
RUN python -m src.scoring.prepare_model
COPY src/ui /app/src/ui
COPY src/common /app/src/common
COPY src/scoring /app/src/scoring
COPY data/rubrics /app/data/rubrics
COPY src/extract/src/jd_extraction /app/src/extract/src/jd_extraction
COPY src/extract/schemas /app/src/extract/schemas
COPY src/extract/src/cv_extraction /app/src/extract/src/cv_extraction
# The anonymizer package is flat under src/anonymize/src.
COPY src/anonymize/src /app/src/anonymize/src
CMD ["uvicorn", "src.ui.app:app", "--host", "0.0.0.0", "--port", "8001"]
