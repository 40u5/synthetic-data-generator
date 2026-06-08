from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Query

from synthbank.api.models import SubsetResponse
from synthbank.subsetting.sampler import subset_to_parquet

router = APIRouter(prefix="/test-data/subset", tags=["test-data"])


@router.post("", response_model=SubsetResponse)
def create_subset(
    pct: float = Query(1.0, gt=0, le=100, description="Percentage of customers"),
    seed: int = Query(42, description="Sampling seed"),
    out_dir: str = Query("output/subset_api", description="Destination directory for Parquet files"),
    source_schema: str = Query("masked", pattern="^(masked|source)$"),
) -> SubsetResponse:
    counts = subset_to_parquet(
        pct=pct,
        seed=seed,
        out_dir=Path(out_dir),
        source_schema=source_schema,
    )
    return SubsetResponse(pct=pct, seed=seed, out_dir=str(Path(out_dir).resolve()), counts=counts)
