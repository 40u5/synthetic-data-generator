# Architecture

## Components

```
                            ┌─────────────────────────────┐
                            │     Single Postgres 16      │
                            │   (Docker, port 5433)       │
                            │                             │
   ┌────────────┐   write   │  ┌───────────┐              │
   │ GENERATOR  │──────────▶│  │  source.* │              │
   │ Faker +    │           │  └─────┬─────┘              │
   │ Polars     │           │        │                    │
   └────────────┘           │        ▼                    │
                            │  ┌──────────────────────┐   │
   ┌────────────┐  read+write  │ MASKER (PySpark 3.5) │   │  read
   │  MASKER    │◀────────────▶│ FPE / vault / k-anon │   │  ┌──────────────┐
   │ (PySpark)  │           │  └──────────┬───────────┘   │◀─│  FASTAPI     │
   └────────────┘           │             ▼                │  │  uvicorn 8000│
                            │       ┌───────────┐          │  └──────────────┘
                            │       │ masked.*  │          │
                            │       └───────────┘          │
                            │                              │
                            │   ┌───────────────────────┐  │
                            │   │ token_vault.sin_…     │  │  privileged
                            │   │ token → original SIN  │  │  re-identification
                            │   └───────────────────────┘  │
                            └──────────────────────────────┘
                                          ▲
                                          │ read masked
                            ┌──────────────────────────────┐
                            │  SUBSETTER (Python + SQL)    │
                            │  referentially-intact slice  │──▶ parquet files
                            └──────────────────────────────┘
```

## Data flow

1. **Generate** — `synthbank generate` populates `source.*` with realistic
   Canadian banking data (Faker + log-normal amounts + weekday/weekend skew).
2. **Mask** — `synthbank mask` reads `source.*`, applies the masking
   transformations described in `threat_model.md`, and writes `masked.*`.
   The SIN tokenization vault is written in the same transaction.
3. **Subset** — `synthbank subset` carves out a referentially-intact slice
   of `masked.*` (or `source.*`) as Parquet files, suitable for shipping to
   a downstream dev/test environment.
4. **Serve** — the FastAPI service exposes `masked.*` via a small HTTP API
   so test consumers can fetch on demand instead of taking a static dump.

## Why three schemas?

- `source` is the analogue of "production" — we keep it so we can
  re-mask if the masking logic changes, and so we can verify properties
  like "BIN preserved" by joining.
- `masked` is what every non-prod environment should see.
- `token_vault` lives logically apart — in real life it would be its own
  hardened database with break-glass access controls.

## Engines used

| Step | Engine | Why |
|---|---|---|
| Generation | Python + Polars + `psycopg2.extras.execute_values` | Fast, no JVM, Windows-friendly |
| Masking | **PySpark 3.5** | Resume keyword; demonstrates DE workflow; UDFs encapsulate FPE/tokenization |
| Subsetting | Python + SQL + Polars | Small output (1% of data); Polars writes parquet directly |
| API | FastAPI + SQLAlchemy | Async-capable, auto-generated `/docs`, type-safe responses |

## Local-dev quirks documented in code

- `src/synthbank/masking/spark.py::_ensure_hadoop_winutils` — auto-downloads
  the Hadoop `winutils.exe` shim into `~/.synthbank/hadoop` on Windows so the
  user does not have to set `HADOOP_HOME` manually.
- `_ensure_python_env` — pins `PYSPARK_PYTHON` to `sys.executable` so workers
  match the driver (fixes the common Python-version-mismatch error).
- `_ensure_java_tool_options` — sets `--add-opens` flags via
  `JAVA_TOOL_OPTIONS` so Spark 3.5 runs on Java 17/21 without
  `--illegal-access=warn` failures.

## What this project is not

- It is **not** a production CA TDM / Delphix replacement. The FPE here is
  a custom Feistel construction, not NIST FF1/FF3-1 certified.
- It does **not** ship a UI; the FastAPI `/docs` page is the demo surface.
- It does **not** target cloud deployment. Everything is Docker Compose on
  one machine.
