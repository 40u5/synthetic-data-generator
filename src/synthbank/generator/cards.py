"""Card generation. Only Visa and Mastercard (16 digits) for simplicity."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from synthbank.generator.distributions import luhn_check_digit, weighted_choice

# Realistic-ish BIN prefixes. (Not real issuer BINs — for test data only.)
NETWORK_BIN_PREFIXES = {
    "visa":       ["400000", "411111", "455555", "476173", "424242"],
    "mastercard": ["510000", "520000", "530000", "540000", "550000"],
}

CARD_NETWORK_WEIGHTS = [("visa", 55), ("mastercard", 45)]


def make_card_number(rng: random.Random, network: str) -> str:
    """16-digit card number with valid Luhn checksum and a network-appropriate BIN."""
    bin6 = rng.choice(NETWORK_BIN_PREFIXES[network])
    middle9 = "".join(str(rng.randrange(10)) for _ in range(9))
    body = bin6 + middle9
    return body + str(luhn_check_digit(body))


def gen_cards(
    customers_by_id: dict[int, dict],
    accounts: list[dict],
    rng: random.Random,
    start_id: int = 1,
) -> list[dict]:
    rows: list[dict] = []
    now = datetime.now(tz=timezone.utc)
    next_id = start_id
    for acct in accounts:
        if acct["account_type"] not in {"chequing", "credit"}:
            continue
        # 0-2 cards per eligible account, modal at 1.
        n_cards = weighted_choice(rng, [(0, 15), (1, 70), (2, 15)])
        cust = customers_by_id[acct["customer_id"]]
        for _ in range(n_cards):
            network = weighted_choice(rng, CARD_NETWORK_WEIGHTS)
            issued_offset = rng.randrange(max((now - acct["opened_at"]).days, 1))
            issued_at = acct["opened_at"] + timedelta(days=issued_offset)
            exp_year = issued_at.year + rng.choice([3, 4, 5])
            rows.append(
                {
                    "card_id": next_id,
                    "account_id": acct["account_id"],
                    "card_number": make_card_number(rng, network),
                    "cvv": f"{rng.randrange(1000):03d}",
                    "exp_month": rng.randint(1, 12),
                    "exp_year": exp_year,
                    "holder_name": f"{cust['first_name']} {cust['last_name']}".upper(),
                    "network": network,
                    "issued_at": issued_at,
                    "status": weighted_choice(rng, [("active", 90), ("locked", 5), ("expired", 5)]),
                }
            )
            next_id += 1
    return rows
