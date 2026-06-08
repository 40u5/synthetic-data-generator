from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from synthbank.api.deps import get_db
from synthbank.api.models import (
    Account,
    Card,
    Customer,
    CustomerWithRelations,
    Transaction,
)

router = APIRouter(prefix="/test-data/customers", tags=["test-data"])


@router.get("", response_model=list[Customer])
def list_customers(
    n: int = Query(10, ge=1, le=1000, description="Number of customers to return"),
    seed: int | None = Query(None, description="Optional deterministic sampling seed"),
    schema: str = Query("masked", pattern="^(masked|source)$"),
    db: Session = Depends(get_db),
) -> list[Customer]:
    if seed is not None:
        db.execute(text("SELECT setseed(:s)"), {"s": ((seed % 10_000) / 10_000) * 2 - 1})
    rows = db.execute(
        text(f"SELECT * FROM {schema}.customers ORDER BY random() LIMIT :n"),
        {"n": n},
    ).mappings().all()
    return [Customer(**dict(r)) for r in rows]


@router.get("/{customer_id}", response_model=CustomerWithRelations)
def get_customer(
    customer_id: int,
    schema: str = Query("masked", pattern="^(masked|source)$"),
    recent_txns: int = Query(20, ge=0, le=500),
    db: Session = Depends(get_db),
) -> CustomerWithRelations:
    cust = db.execute(
        text(f"SELECT * FROM {schema}.customers WHERE customer_id = :id"),
        {"id": customer_id},
    ).mappings().first()
    if cust is None:
        raise HTTPException(status_code=404, detail="customer_not_found")

    accounts = db.execute(
        text(f"SELECT * FROM {schema}.accounts WHERE customer_id = :id ORDER BY account_id"),
        {"id": customer_id},
    ).mappings().all()
    account_ids = [a["account_id"] for a in accounts]

    cards: list[dict] = []
    txns:  list[dict] = []
    if account_ids:
        cards = db.execute(
            text(f"SELECT * FROM {schema}.cards WHERE account_id = ANY(:ids) ORDER BY card_id"),
            {"ids": account_ids},
        ).mappings().all()
        if recent_txns:
            txns = db.execute(
                text(
                    f"SELECT * FROM {schema}.transactions "
                    f"WHERE account_id = ANY(:ids) ORDER BY txn_at DESC LIMIT :n"
                ),
                {"ids": account_ids, "n": recent_txns},
            ).mappings().all()

    return CustomerWithRelations(
        **dict(cust),
        accounts=[Account(**dict(a)) for a in accounts],
        cards=[Card(**dict(c)) for c in cards],
        recent_transactions=[Transaction(**dict(t)) for t in txns],
    )
