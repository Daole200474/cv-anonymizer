FROM python:3.12-slim

WORKDIR /app
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice tesseract-ocr libglib2.0-0 libgl1 openssh-client \
    && mkdir -p /run/secrets \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md ./
COPY src ./src
COPY ui ./ui
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir ".[server,ocr]"

EXPOSE 8000
CMD ["uvicorn", "cv_privacy_processor.api:app", "--host", "0.0.0.0", "--port", "8000"]
