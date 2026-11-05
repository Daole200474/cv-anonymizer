FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "fastapi>=0.115,<1" "uvicorn[standard]>=0.30,<1" "jinja2>=3.1,<4" "python-multipart>=0.0.9,<1" "bcrypt>=4,<5"
COPY src/ui /app/src/ui
COPY src/scoring /app/src/scoring
COPY src/extract/src/jd_extraction /app/src/extract/src/jd_extraction
CMD ["uvicorn", "src.ui.app:app", "--host", "0.0.0.0", "--port", "8001"]
