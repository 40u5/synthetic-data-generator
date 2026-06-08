from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from synthbank.api.deps import get_db
from synthbank.api.models import Transaction

router = APIRouter(prefix="/test-data/transactions", tags=["test-data"])


@router.get("", response_model=list[Transaction])
def list_transactions(
    account_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=1000),
    schema: str = Query("masked", pattern="^(masked|source)$"),
    db: Session = Depends(get_db),
) -> list[Transaction]:
    where = "WHERE account_id = :aid " if account_id is not None else ""
    params: dict = {"limit": limit}
    if account_id is not None:
        params["aid"] = account_id
    rows = db.execute(
        text(f"SELECT * FROM {schema}.transactions {where}ORDER BY txn_at DESC LIMIT :limit"),
        params,
    ).mappings().all()
    return [Transaction(**dict(r)) for r in rows]
