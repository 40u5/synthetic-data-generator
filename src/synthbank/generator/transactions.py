"""Transaction generation.

Strategy
--------
Each account gets a Poisson-ish stream of transactions over the time window.
Mean txn/month depends on account_type. Each transaction picks:
  - a merchant (weighted by category popularity)
  - an amount sampled around that merchant's category median (log-normal)
  - a timestamp respecting weekday/weekend skew per category
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from synthbank.generator.distributions import (
    lognormal_cents,
    random_datetime,
    weighted_choice,
)
from synthbank.generator.merchants import MCC_PROFILES

# Average transactions per month per account type.
TXN_PER_MONTH = {
    "chequing": 45,
    "credit": 35,
    "savings": 4,
    "tfsa": 1,
    "rrsp": 1,
}

# When card is present, type is mostly purchase; without card → mostly transfer/withdrawal.
TXN_TYPE_WEIGHTS_WITH_CARD = [
    ("purchase", 85), ("refund", 5), ("withdrawal", 5), ("fee", 5),
]
TXN_TYPE_WEIGHTS_NO_CARD = [
    ("transfer", 45), ("withdrawal", 25), ("deposit", 25), ("fee", 5),
]

# By MCC, weight popularity.
MCC_POPULARITY = {
    "5411": 18,  # grocery
    "5812": 14,  # restaurant
    "5814": 12,  # fast food
    "5541": 10,  # gas
    "5912": 8,   # pharmacy
    "5311": 6,   # department
    "4121": 6,   # rideshare
    "4111": 5,   # transit
    "5732": 3,   # electronics
    "7011": 1,   # hotel
    "4511": 1,   # airline
    "5942": 2,   # books
    "5813": 4,   # bars
    "7832": 2,   # movies
    "8062": 1,   # hospital
    "8211": 1,   # schools
    "6011": 6,   # atm
}

# Quick lookup: mcc -> (median_cents, hour_bias, weekend_mult)
_MCC_INFO = {row[0]: (row[2], row[3], row[4]) for row in MCC_PROFILES}


def _pick_merchant(rng: random.Random, merchants: list[dict]) -> dict:
    """Weighted merchant pick by MCC popularity."""
    return weighted_choice(rng, [(m, MCC_POPULARITY.get(m["mcc"], 1)) for m in merchants])


def gen_transactions(
    accounts: list[dict],
    cards_by_account: dict[int, list[dict]],
    merchants: list[dict],
    rng: random.Random,
    months: int = 6,
    start_id: int = 1,
) -> list[dict]:
    rows: list[dict] = []
    now = datetime.now(tz=timezone.utc)
    window_start = now - timedelta(days=months * 30)
    next_id = start_id

    for acct in accounts:
        if acct["status"] == "closed":
            continue
        # Open date may be inside the window; clamp.
        eff_start = max(window_start, acct["opened_at"])
        if eff_start >= now:
            continue
        eff_months = max(1.0, (now - eff_start).days / 30.0)
        mean_n = TXN_PER_MONTH[acct["account_type"]] * eff_months
        # Cheap "Poisson-ish" via gauss around mean.
        n_txn = max(0, int(round(rng.gauss(mean_n, mean_n**0.5))))
        if n_txn == 0:
            continue
        acct_cards = cards_by_account.get(acct["account_id"], [])
        for _ in range(n_txn):
            merchant = _pick_merchant(rng, merchants)
            median, hour_bias, weekend_mult = _MCC_INFO.get(
                merchant["mcc"], (5_000, "uniform", 1.0)
            )
            use_card = bool(acct_cards) and rng.random() < 0.85
            card = rng.choice(acct_cards) if use_card else None
            txn_type = weighted_choice(
                rng,
                TXN_TYPE_WEIGHTS_WITH_CARD if use_card else TXN_TYPE_WEIGHTS_NO_CARD,
            )
            amount = lognormal_cents(rng, median, sigma=0.7)
            if txn_type in {"refund", "deposit"}:
                signed_amount = amount  # credit to account
            elif txn_type == "fee":
                signed_amount = -min(amount, 5_000)  # cap fees
            else:
                signed_amount = -amount  # debit
            txn_at = random_datetime(
                rng, eff_start, now, weekend_multiplier=weekend_mult, hour_bias=hour_bias
            )
            rows.append(
                {
                    "transaction_id": next_id,
                    "account_id": acct["account_id"],
                    "card_id": card["card_id"] if card else None,
                    "merchant_id": merchant["merchant_id"],
                    "amount_cents": signed_amount,
                    "currency": "CAD",
                    "txn_type": txn_type,
                    "status": weighted_choice(
                        rng,
                        [("settled", 92), ("pending", 4), ("reversed", 2), ("declined", 2)],
                    ),
                    "txn_at": txn_at,
                    "description": f"{merchant['name']} #{rng.randrange(1000,9999)}",
                }
            )
            next_id += 1
    return rows
