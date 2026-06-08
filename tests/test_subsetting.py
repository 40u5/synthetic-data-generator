"""Subsetter integration test — produces a slice and checks FK closure."""
from __future__ import annotations

import shutil
from pathlib import Path

import polars as pl
import pytest

from synthbank.subsetting.sampler import subset_to_parquet

pytestmark = pytest.mark.db


def test_subset_preserves_referential_integrity(tmp_path: Path):
    counts = subset_to_parquet(pct=15.0, seed=123, out_dir=tmp_path, source_schema="masked")
    assert counts["customers"] > 0
    assert counts["accounts"] > 0
    assert counts["transactions"] > 0

    cust = pl.read_parquet(tmp_path / "customers.parquet")
    acct = pl.read_parquet(tmp_path / "accounts.parquet")
    card = pl.read_parquet(tmp_path / "cards.parquet")
    txn  = pl.read_parquet(tmp_path / "transactions.parquet")
    merch = pl.read_parquet(tmp_path / "merchants.parquet")

    cust_ids = set(cust["customer_id"].to_list())
    acct_ids = set(acct["account_id"].to_list())
    merch_ids = set(merch["merchant_id"].to_list())

    # FK 1: accounts → customers
    assert set(acct["customer_id"].to_list()).issubset(cust_ids)
    # FK 2: cards → accounts
    if card.height:
        assert set(card["account_id"].to_list()).issubset(acct_ids)
    # FK 3: transactions → accounts
    assert set(txn["account_id"].to_list()).issubset(acct_ids)
    # FK 4: transactions.merchant_id (when not null) → merchants
    non_null = txn.filter(pl.col("merchant_id").is_not_null())["merchant_id"].to_list()
    assert set(non_null).issubset(merch_ids)


def test_subset_seed_is_reproducible(tmp_path: Path):
    a_dir = tmp_path / "a"
    b_dir = tmp_path / "b"
    counts_a = subset_to_parquet(pct=10.0, seed=777, out_dir=a_dir, source_schema="masked")
    counts_b = subset_to_parquet(pct=10.0, seed=777, out_dir=b_dir, source_schema="masked")
    assert counts_a == counts_b
    a_cust = pl.read_parquet(a_dir / "customers.parquet")["customer_id"].sort().to_list()
    b_cust = pl.read_parquet(b_dir / "customers.parquet")["customer_id"].sort().to_list()
    assert a_cust == b_cust
