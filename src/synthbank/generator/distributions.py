"""Statistical helpers used across generators.

Banking data is *never* uniform. Real distributions matter for two reasons:
  1. Downstream tests behave like prod (heavy-tail amounts, weekday/weekend skew).
  2. Reviewers can tell when data is "obviously fake" — uniform amounts give it away.
"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta


# ----- Luhn -----------------------------------------------------------------

def luhn_check_digit(digits_no_check: str) -> int:
    """Return the Luhn check digit for a string of digits (no check digit included)."""
    total = 0
    # The check digit will be at the rightmost position. Doubling alternates
    # starting from the digit immediately left of the check digit.
    reversed_digits = digits_no_check[::-1]
    for i, ch in enumerate(reversed_digits):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return (10 - (total % 10)) % 10


def is_valid_luhn(digits: str) -> bool:
    if not digits.isdigit() or len(digits) < 2:
        return False
    return luhn_check_digit(digits[:-1]) == int(digits[-1])


def make_valid_luhn(digits_no_check: str) -> str:
    return digits_no_check + str(luhn_check_digit(digits_no_check))


# ----- Amount distributions -------------------------------------------------

def lognormal_cents(rng: random.Random, median_cents: int, sigma: float = 0.85) -> int:
    """Sample an amount in cents from a log-normal distribution.

    median_cents controls the typical value; sigma the spread. Higher sigma
    produces heavier tails (a few very large transactions).
    """
    mu = math.log(max(median_cents, 1))
    value = rng.lognormvariate(mu, sigma)
    return max(1, int(round(value)))


# ----- Time distributions ---------------------------------------------------

def random_datetime(
    rng: random.Random,
    start: datetime,
    end: datetime,
    weekend_multiplier: float = 1.0,
    hour_bias: str = "uniform",
) -> datetime:
    """Sample a datetime in [start, end) with optional weekend and hour bias.

    Strategy: rejection sample on day + sample hour according to bias.
    Cheap because windows are small.
    """
    span_seconds = int((end - start).total_seconds())
    if span_seconds <= 0:
        return start
    for _ in range(50):  # rejection cap to avoid pathological loops
        secs = rng.randrange(span_seconds)
        candidate = start + timedelta(seconds=secs)
        weekend = candidate.weekday() >= 5
        # Accept weekday days with prob 1; weekend days with prob = weekend_multiplier / max(...).
        if weekend:
            keep_prob = min(1.0, weekend_multiplier / max(1.0, weekend_multiplier))
        else:
            keep_prob = min(1.0, 1.0 / max(1.0, weekend_multiplier))
        if rng.random() <= keep_prob:
            hour = _sample_hour(rng, hour_bias)
            return candidate.replace(hour=hour, minute=rng.randrange(60), second=rng.randrange(60))
    # Fallback — return last candidate untouched.
    return candidate


def _sample_hour(rng: random.Random, bias: str) -> int:
    if bias == "uniform":
        return rng.randrange(24)
    if bias == "meal":  # bimodal lunch + dinner
        return rng.choice([11, 12, 12, 13, 13, 17, 18, 18, 19, 19, 20, 20, 21])
    if bias == "commute":  # AM rush + PM rush
        return rng.choice([7, 7, 8, 8, 9, 16, 17, 17, 18, 18, 19])
    if bias == "evening":
        return rng.choice([16, 17, 18, 19, 20, 21, 21, 22, 22, 23])
    if bias == "daytime":
        return rng.choice([9, 10, 11, 12, 13, 14, 15, 16, 17])
    return rng.randrange(24)


# ----- Discrete weighted choice --------------------------------------------

def weighted_choice(rng: random.Random, items: list[tuple[object, float]]):
    """items is [(value, weight), ...]. Returns one value."""
    total = sum(w for _, w in items)
    pick = rng.random() * total
    upto = 0.0
    for value, w in items:
        upto += w
        if upto >= pick:
            return value
    return items[-1][0]
