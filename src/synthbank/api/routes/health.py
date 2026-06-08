from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from synthbank import __version__
from synthbank.api.deps import get_db
from synthbank.api.models import HealthResponse, StatsResponse

router = APIRouter(tags=["meta"])

_TABLES = ["customers", "accounts", "cards", "merchants", "transactions"]


@router.get("/health", response_model=HealthResponse)
def health(db: Session = Depends(get_db)) -> HealthResponse:
    ok = True
    try:
        db.execute(text("SELECT 1")).scalar()
    except Exception:
        ok = False
    return HealthResponse(status="ok" if ok else "degraded", postgres=ok, version=__version__)


@router.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)) -> StatsResponse:
    out: dict[str, dict[str, int]] = {"source": {}, "masked": {}}
    for schema in ("source", "masked"):
        for t in _TABLES:
            out[schema][t] = db.execute(text(f"SELECT count(*) FROM {schema}.{t}")).scalar() or 0
    return StatsResponse(**out)
