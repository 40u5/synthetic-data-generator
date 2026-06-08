"""Merchant generation. MCC = Merchant Category Code (ISO 18245)."""
from __future__ import annotations

import random

from faker import Faker

# (mcc, label, median_amount_cents, hour_bias, weekend_multiplier)
MCC_PROFILES: list[tuple[str, str, int, str, float]] = [
    ("5411", "grocery",        7_500,   "daytime",  1.4),
    ("5812", "restaurant",     4_500,   "meal",     1.8),
    ("5814", "fast_food",      1_500,   "meal",     1.5),
    ("5541", "gas",            6_000,   "commute",  1.0),
    ("5912", "pharmacy",       3_500,   "daytime",  1.1),
    ("5311", "department",    12_000,   "daytime",  1.6),
    ("4121", "rideshare",      2_200,   "evening",  1.6),
    ("4111", "transit",          400,   "commute",  0.4),
    ("5732", "electronics",   28_000,   "daytime",  1.3),
    ("7011", "hotel",        140_000,   "daytime",  1.2),
    ("4511", "airline",      280_000,   "daytime",  1.0),
    ("5942", "books",          3_000,   "evening",  1.0),
    ("5813", "bars",           4_200,   "evening",  2.5),
    ("7832", "movies",         2_500,   "evening",  2.0),
    ("8062", "hospital",      18_000,   "daytime",  0.8),
    ("8211", "schools",       40_000,   "daytime",  0.5),
    ("6011", "atm",            8_000,   "uniform",  1.0),
]


def gen_merchants(n: int, rng: random.Random, faker: Faker, start_id: int = 1) -> list[dict]:
    rows: list[dict] = []
    for i in range(n):
        mcc, *_ = rng.choice(MCC_PROFILES)
        rows.append(
            {
                "merchant_id": start_id + i,
                "name": faker.company(),
                "mcc": mcc,
                "city": faker.city(),
                "country": "CA",
            }
        )
    return rows
