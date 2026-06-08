"""Orchestrates generation and bulk-loads into Postgres."""
from __future__ import annotations

import random
import time
from collections import defaultdict

from faker import Faker
from psycopg2.extras import execute_values
from sqlalchemy import text

from synthbank.db import get_engine
from synthbank.generator.accounts import gen_accounts
from synthbank.generator.cards import gen_cards
from synthbank.generator.customers import gen_customers
from synthbank.generator.merchants import gen_merchants
from synthbank.generator.transactions import gen_transactions

SOURCE_TABLES_IN_ORDER = [
    "source.transactions",
    "source.cards",
    "source.accounts",
    "source.merchants",
    "source.customers",
]


def _truncate_source(conn) -> None:
    """Wipe source tables in FK-safe order. Run inside an open SQLA transaction."""
    for t in SOURCE_TABLES_IN_ORDER:
        conn.execute(text(f"TRUNCATE {t} RESTART IDENTITY CASCADE"))


# Column order MUST match the INSERT statements below.
_COLS = {
    "source.customers": (
        "customer_id","first_name","last_name","email","phone","sin","dob",
        "address_line","city","province","postal_code","country","created_at",
    ),
    "source.accounts": (
        "account_id","customer_id","account_type","balance_cents","opened_at","status",
    ),
    "source.cards": (
        "card_id","account_id","card_number","cvv","exp_month","exp_year",
        "holder_name","network","issued_at","status",
    ),
    "source.merchants": (
        "merchant_id","name","mcc","city","country",
    ),
    "source.transactions": (
        "transaction_id","account_id","card_id","merchant_id","amount_cents",
        "currency","txn_type","status","txn_at","description",
    ),
}


def _bulk_insert(raw_conn, table: str, rows: list[dict], page_size: int = 5000) -> None:
    if not rows:
        return
    cols = _COLS[table]
    placeholders = "(" + ",".join(["%s"] * len(cols)) + ")"
    sql = f"INSERT INTO {table} ({', '.join(cols)}) VALUES %s"
    tuples = [tuple(r[c] for c in cols) for r in rows]
    with raw_conn.cursor() as cur:
        execute_values(cur, sql, tuples, template=placeholders, page_size=page_size)


def run(
    n_customers: int = 1000,
    n_merchants: int = 200,
    months: int = 6,
    seed: int = 42,
    reset: bool = True,
) -> dict[str, int]:
    """Generate a dataset and load it into source.* tables. Returns row counts."""
    rng = random.Random(seed)
    faker = Faker("en_CA")
    Faker.seed(seed)

    started = time.time()
    print(f"[gen] generating {n_customers} customers / {n_merchants} merchants / {months}mo window…")

    customers = gen_customers(n_customers, rng, faker)
    customers_by_id = {c["customer_id"]: c for c in customers}
    merchants = gen_merchants(n_merchants, rng, faker)
    accounts = gen_accounts(customers, rng)
    cards = gen_cards(customers_by_id, accounts, rng)
    cards_by_account: dict[int, list[dict]] = defaultdict(list)
    for c in cards:
        cards_by_account[c["account_id"]].append(c)
    transactions = gen_transactions(accounts, cards_by_account, merchants, rng, months=months)

    print(
        f"[gen] in-memory: customers={len(customers)} merchants={len(merchants)} "
        f"accounts={len(accounts)} cards={len(cards)} txns={len(transactions)}"
    )

    engine = get_engine()
    with engine.begin() as conn:
        if reset:
            _truncate_source(conn)
        raw = conn.connection  # underlying psycopg2 connection for execute_values
        _bulk_insert(raw, "source.customers",    customers)
        _bulk_insert(raw, "source.merchants",    merchants)
        _bulk_insert(raw, "source.accounts",     accounts)
        _bulk_insert(raw, "source.cards",        cards)
        _bulk_insert(raw, "source.transactions", transactions)

    elapsed = time.time() - started
    print(f"[gen] done in {elapsed:.1f}s")
    return {
        "customers":    len(customers),
        "merchants":    len(merchants),
        "accounts":     len(accounts),
        "cards":        len(cards),
        "transactions": len(transactions),
    }
