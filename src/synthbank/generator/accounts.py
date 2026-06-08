"""Account generation."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from synthbank.generator.distributions import lognormal_cents, weighted_choice

ACCOUNT_TYPE_WEIGHTS = [
    ("chequing", 40),
    ("savings", 30),
    ("credit", 20),
    ("tfsa", 8),
    ("rrsp", 2),
]

# Median balance by type (cents).
MEDIAN_BALANCE_CENTS = {
    "chequing": 250_000,      # $2,500
    "savings":  900_000,      # $9,000
    "credit":  -120_000,      # carries debt by convention (negative)
    "tfsa":   2_500_000,      # $25,000
    "rrsp":   4_500_000,      # $45,000
}

ACCOUNTS_PER_CUSTOMER_WEIGHTS = [(1, 25), (2, 40), (3, 20), (4, 10), (5, 5)]


def gen_accounts(
    customers: list[dict],
    rng: random.Random,
    start_id: int = 1,
) -> list[dict]:
    rows: list[dict] = []
    now = datetime.now(tz=timezone.utc)
    next_id = start_id
    for cust in customers:
        n_accounts = weighted_choice(rng, ACCOUNTS_PER_CUSTOMER_WEIGHTS)
        # Each customer gets at least one chequing account first.
        types_used: set[str] = set()
        for j in range(n_accounts):
            if j == 0:
                acct_type = "chequing"
            else:
                # avoid duplicate types until exhausted
                remaining = [(t, w) for t, w in ACCOUNT_TYPE_WEIGHTS if t not in types_used]
                if not remaining:
                    remaining = ACCOUNT_TYPE_WEIGHTS
                acct_type = weighted_choice(rng, remaining)
            types_used.add(acct_type)

            # Opened sometime after the customer joined.
            max_offset = max((now - cust["created_at"]).days, 1)
            opened_at = cust["created_at"] + timedelta(days=rng.randrange(max_offset))

            median = MEDIAN_BALANCE_CENTS[acct_type]
            sign = -1 if median < 0 else 1
            balance = sign * lognormal_cents(rng, abs(median), sigma=0.9)
            rows.append(
                {
                    "account_id": next_id,
                    "customer_id": cust["customer_id"],
                    "account_type": acct_type,
                    "balance_cents": balance,
                    "opened_at": opened_at,
                    "status": weighted_choice(rng, [("active", 92), ("dormant", 6), ("closed", 2)]),
                }
            )
            next_id += 1
    return rows
