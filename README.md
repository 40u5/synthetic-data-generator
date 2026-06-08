# synthbank

Synthetic banking data — generated, masked, subsettable, and served over an API.
A portable, open-source stand-in for tools like **CA TDM** and **Delphix** for safely populating non-production environments.

> Built as a portfolio project for a Data Engineer Co-op application. It demonstrates the test-data-management workflow that banks rely on: produce realistic data, strip identifiers, slice referentially-intact subsets, and serve them on demand.

---

## What it does

```
 ┌────────────────┐    ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐
 │  GENERATOR     │───▶│  SOURCE (Postgres)│───▶│  MASKER (PySpark)│───▶│  MASKED (Postgres)│
 │  Faker + stats │    │  realistic PII   │    │  FPE / token /   │    │  safe for test   │
 │                │    │                  │    │  k-anonymity     │    │                  │
 └────────────────┘    └──────────────────┘    └──────────────────┘    └──────────────────┘
                                                                                │
                                                                                ▼
                                                                       ┌──────────────────┐
                                                                       │  SUBSETTER       │
                                                                       │  referentially-  │
                                                                       │  intact 1% slice │
                                                                       └──────────────────┘
                                                                                │
                                                                                ▼
                                                                       ┌──────────────────┐
                                                                       │  FASTAPI         │
                                                                       │  serves test     │
                                                                       │  data on request │
                                                                       └──────────────────┘
```

| Component | Stack |
|---|---|
| Generator | Python, Faker, Polars |
| Storage   | PostgreSQL 16 (schemas: `source`, `masked`, `token_vault`) |
| Masker    | PySpark 3.5 (FPE on cards, HMAC vault for SINs, k-anonymity on ZIP/DOB) |
| Subsetter | Python + SQL — preserves FK integrity |
| API       | FastAPI + uvicorn |
| Infra     | Docker Compose |

---

## Quickstart

Prereqs:
- **Docker Desktop**
- **Python 3.11** (3.12 is not currently supported by PySpark 3.5 — a known upstream issue)
- **Java 17 or 21** (only needed by the masking pipeline; the open-module flags are wired automatically)

```bash
# 1. Configure
cp .env.example .env        # defaults assume Postgres on port 5433

# 2. Bring up Postgres
docker compose up -d postgres

# 3. Install in a venv on Python 3.11
py -3.11 -m venv .venv
.venv/Scripts/activate                # Windows
# source .venv/bin/activate            # macOS/Linux
pip install -e ".[dev]"

# 4. Generate source data
synthbank generate --customers 1000 --months 6

# 5. Run the masking pipeline   (PySpark — first run downloads winutils + the PG JDBC jar)
synthbank mask

# 6. Carve out a referentially-intact 1% subset as Parquet
synthbank subset --pct 1 --out ./output/subset_v1

# 7. Run the API
docker compose up -d api
# or locally:  uvicorn synthbank.api.main:app --reload

# 8. Try it
curl http://localhost:8000/health
curl "http://localhost:8000/test-data/customers?n=5"
open http://localhost:8000/docs       # auto-generated OpenAPI UI

# 9. Run tests
pytest                                # 51 tests — fast unit + DB integration
```

---

## Documentation

- [`docs/demo.md`](docs/demo.md) — end-to-end transcript on a 1K-customer / 170K-txn dataset
- [`docs/architecture.md`](docs/architecture.md) — components, data flow, deployment
- [`docs/threat_model.md`](docs/threat_model.md) — masking choices and why each one is safe
- [`docs/data_model.md`](docs/data_model.md) — table-by-table schema reference
- [`docs/distributions.md`](docs/distributions.md) — what the synthetic data actually looks like (with plots)

---

## License

MIT
