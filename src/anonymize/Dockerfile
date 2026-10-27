FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir ".[server,ocr]"

EXPOSE 8000
CMD ["uvicorn", "cv_privacy_processor.api:app", "--host", "0.0.0.0", "--port", "8000"]
