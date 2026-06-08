"""Customer generation — Canadian-flavoured PII."""
from __future__ import annotations

import random
from datetime import date, datetime, timedelta, timezone

from faker import Faker

from synthbank.generator.distributions import luhn_check_digit, weighted_choice

# Canadian provinces + territories with rough population weights.
PROVINCES: list[tuple[str, float]] = [
    ("ON", 39), ("QC", 22), ("BC", 14), ("AB", 12), ("MB", 4), ("SK", 3),
    ("NS", 3), ("NB", 2), ("NL", 1), ("PE", 0.5), ("NT", 0.3), ("YT", 0.2), ("NU", 0.2),
]

# Valid leading letters per Canada Post rules (no D F I O Q U W Z).
_FIRST_LETTERS = "ABCEGHJKLMNPRSTVXY"
_LATER_LETTERS = "ABCEGHJKLMNPRSTVWXYZ"  # forward letters allow more


def _canadian_postal_code(rng: random.Random) -> str:
    """6-char Canadian postal code (no space), format A1A1A1."""
    return (
        rng.choice(_FIRST_LETTERS) + str(rng.randrange(10))
        + rng.choice(_LATER_LETTERS) + str(rng.randrange(10))
        + rng.choice(_LATER_LETTERS) + str(rng.randrange(10))
    )


def _canadian_sin(rng: random.Random) -> str:
    """A random 9-digit Canadian SIN with a valid Luhn check digit."""
    body = "".join(str(rng.randrange(10)) for _ in range(8))
    return body + str(luhn_check_digit(body))


def _adult_dob(rng: random.Random, today: date | None = None) -> date:
    """Roughly: peak age ~35, tails to 18 and 80."""
    today = today or date.today()
    # Sample an age from a Gaussian centred at 38, sd 14, clipped to [18,80].
    for _ in range(20):
        age = int(round(rng.gauss(38, 14)))
        if 18 <= age <= 80:
            break
    else:
        age = 38
    # Random day within that age year.
    born_year = today.year - age
    start = date(born_year, 1, 1)
    end = date(born_year, 12, 31)
    return start + timedelta(days=rng.randrange((end - start).days + 1))


def gen_customers(
    n: int,
    rng: random.Random,
    faker: Faker,
    start_id: int = 1,
    account_open_window_days: int = 365 * 5,
) -> list[dict]:
    """Generate n customer rows."""
    now = datetime.now(tz=timezone.utc)
    rows: list[dict] = []
    for i in range(n):
        first = faker.first_name()
        last = faker.last_name()
        # email local part is roughly first.last + small number to keep cardinality
        local = f"{first}.{last}{rng.randrange(10, 9999)}".lower()
        provider = rng.choices(
            ["gmail.com", "outlook.com", "yahoo.com", "icloud.com", "hotmail.com"],
            weights=[5, 3, 2, 2, 1],
        )[0]
        created_offset_days = rng.randrange(account_open_window_days)
        rows.append(
            {
                "customer_id": start_id + i,
                "first_name": first,
                "last_name": last,
                "email": f"{local}@{provider}",
                "phone": faker.phone_number(),
                "sin": _canadian_sin(rng),
                "dob": _adult_dob(rng),
                "address_line": faker.street_address(),
                "city": faker.city(),
                "province": weighted_choice(rng, PROVINCES),
                "postal_code": _canadian_postal_code(rng),
                "country": "CA",
                "created_at": now - timedelta(days=created_offset_days),
            }
        )
    return rows
