FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends libpq5 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src

# Install only what the API needs at runtime — skip pyspark to keep the image small.
# (polars is needed by the /test-data/subset route which writes parquet.)
RUN pip install \
        "faker>=30.0.0" \
        "polars>=1.10.0" \
        "sqlalchemy>=2.0.30" \
        "psycopg2-binary>=2.9.9" \
        "fastapi>=0.115.0" \
        "uvicorn[standard]>=0.30.0" \
        "pydantic>=2.8.0" \
        "pydantic-settings>=2.4.0" \
        "cryptography>=43.0.0" \
        "python-dotenv>=1.0.1" \
        "structlog>=24.4.0" \
    && pip install --no-deps -e .

EXPOSE 8000
CMD ["uvicorn", "synthbank.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
