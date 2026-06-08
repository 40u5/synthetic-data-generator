"""Referentially-intact subset extraction.

Sample a percentage of customers and pull every row that is reachable from
them through the FK graph — accounts, cards, transactions, and the merchants
those transactions reference. Result is written as Parquet files.

This is exactly what real test-data-management tools (CA TDM, Delphix) do
when they "carve out" a tiny version of prod for a dev sandbox.
"""
from __future__ import annotations

import time
from pathlib import Path

import polars as pl
from sqlalchemy import text

from synthbank.db import get_engine

TABLES = ["customers", "accounts", "cards", "merchants", "transactions"]


def _fetch_polars(raw_conn, sql: str, params: dict | None = None) -> pl.DataFrame:
    """psycopg2 → polars without depending on connectorx."""
    with raw_conn.cursor() as cur:
        cur.execute(sql, params or {})
        cols = [d.name for d in cur.description]
        rows = cur.fetchall()
    if not rows:
        return pl.DataFrame(schema={c: pl.Object for c in cols})
    return pl.DataFrame(rows, schema=cols, orient="row")


def subset_to_parquet(
    pct: float,
    seed: int,
    out_dir: Path,
    source_schema: str = "masked",
) -> dict[str, int]:
    """Extract a subset and write each table as parquet under ``out_dir``.

    Args:
        pct: percentage of customers (0 < pct <= 100).
        seed: sampling seed for reproducibility.
        out_dir: target directory.
        source_schema: 'masked' (default) or 'source'.

    Returns:
        Mapping table-name → row count written.
    """
    if not 0 < pct <= 100:
        raise ValueError("pct must be in (0, 100]")
    if source_schema not in {"masked", "source"}:
        raise ValueError("source_schema must be 'masked' or 'source'")

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    counts: dict[str, int] = {}
    started = time.time()
    engine = get_engine()

    with engine.connect() as conn:
        raw = conn.connection
        # Postgres uses an int seed in setseed(); normalize our seed to (-1, 1).
        with raw.cursor() as cur:
            cur.execute("SELECT setseed(%s)", (((seed % 10_000) / 10_000.0) * 2 - 1,))

        frac = pct / 100.0

        print(f"[subset] sampling {pct}% of {source_schema}.customers (seed={seed})")
        customers = _fetch_polars(
            raw,
            f"""
            SELECT * FROM {source_schema}.customers
            WHERE random() < %(frac)s
            ORDER BY customer_id
            """,
            {"frac": frac},
        )
        if customers.height == 0:
            raise RuntimeError(
                f"Sample is empty — try a larger --pct or check {source_schema}.customers is populated"
            )
        customer_ids = customers["customer_id"].to_list()

        accounts = _fetch_polars(
            raw,
            f"SELECT * FROM {source_schema}.accounts WHERE customer_id = ANY(%(ids)s) ORDER BY account_id",
            {"ids": customer_ids},
        )
        account_ids = accounts["account_id"].to_list() if accounts.height else []

        cards = _fetch_polars(
            raw,
            f"SELECT * FROM {source_schema}.cards WHERE account_id = ANY(%(ids)s) ORDER BY card_id",
            {"ids": account_ids},
        )

        transactions = _fetch_polars(
            raw,
            f"""
            SELECT * FROM {source_schema}.transactions
            WHERE account_id = ANY(%(ids)s)
            ORDER BY transaction_id
            """,
            {"ids": account_ids},
        )

        merchant_ids = (
            transactions.filter(pl.col("merchant_id").is_not_null())["merchant_id"].unique().to_list()
            if transactions.height
            else []
        )
        merchants = _fetch_polars(
            raw,
            f"SELECT * FROM {source_schema}.merchants WHERE merchant_id = ANY(%(ids)s) ORDER BY merchant_id",
            {"ids": merchant_ids},
        )

    frames = {
        "customers":    customers,
        "accounts":     accounts,
        "cards":        cards,
        "merchants":    merchants,
        "transactions": transactions,
    }

    for name, df in frames.items():
        path = out_dir / f"{name}.parquet"
        if df.height == 0:
            # Polars refuses to write an empty schema-less frame to parquet.
            df.write_parquet(path)
        else:
            df.write_parquet(path)
        counts[name] = df.height

    _verify_referential_integrity(frames)

    elapsed = time.time() - started
    print(f"[subset] wrote {sum(counts.values()):,} rows to {out_dir} in {elapsed:.1f}s")
    return counts


def _verify_referential_integrity(frames: dict[str, pl.DataFrame]) -> None:
    """Defensive check: every FK in the subset must resolve to a row we also kept."""
    cust_ids = set(frames["customers"]["customer_id"].to_list()) if frames["customers"].height else set()
    acct_ids = set(frames["accounts"]["account_id"].to_list()) if frames["accounts"].height else set()
    merch_ids = set(frames["merchants"]["merchant_id"].to_list()) if frames["merchants"].height else set()

    if frames["accounts"].height:
        orphan = set(frames["accounts"]["customer_id"].to_list()) - cust_ids
        if orphan:
            raise AssertionError(f"accounts → customer_id orphans: {len(orphan)}")
    if frames["cards"].height:
        orphan = set(frames["cards"]["account_id"].to_list()) - acct_ids
        if orphan:
            raise AssertionError(f"cards → account_id orphans: {len(orphan)}")
    if frames["transactions"].height:
        orphan = set(frames["transactions"]["account_id"].to_list()) - acct_ids
        if orphan:
            raise AssertionError(f"transactions → account_id orphans: {len(orphan)}")
        non_null_merch = (
            frames["transactions"].filter(pl.col("merchant_id").is_not_null())["merchant_id"].to_list()
        )
        orphan = set(non_null_merch) - merch_ids
        if orphan:
            raise AssertionError(f"transactions → merchant_id orphans: {len(orphan)}")
