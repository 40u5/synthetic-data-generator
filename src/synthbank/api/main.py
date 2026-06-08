"""FastAPI application — serves masked test data over HTTP."""
from __future__ import annotations

from fastapi import FastAPI

from synthbank import __version__
from synthbank.api.routes import customers, health, subset, transactions

app = FastAPI(
    title="synthbank — test data service",
    description=(
        "Serves PII-masked banking test data on demand. "
        "Use `/test-data/customers` for paginated samples and `/test-data/subset` "
        "to carve out a referentially-intact slice."
    ),
    version=__version__,
)

app.include_router(health.router)
app.include_router(customers.router)
app.include_router(transactions.router)
app.include_router(subset.router)


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "service": "synthbank",
        "version": __version__,
        "docs": "/docs",
        "endpoints": [
            "/health",
            "/stats",
            "/test-data/customers",
            "/test-data/customers/{id}",
            "/test-data/transactions",
            "/test-data/subset",
        ],
    }
