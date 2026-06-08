"""Deterministic identity replacement (names, emails, phones, addresses).

Same input → same output, every time, so joins across the masked dataset
behave consistently. Reachable from Spark UDFs (Faker is constructed lazily
per-executor to avoid pickling instability).
"""
from __future__ import annotations

import hashlib
import hmac
from functools import lru_cache

from faker import Faker


@lru_cache(maxsize=1)
def _faker() -> Faker:
    return Faker("en_CA")


def _seed_from(secret: bytes, key: str) -> int:
    digest = hmac.new(secret, key.encode(), hashlib.sha256).digest()
    return int.from_bytes(digest[:4], "big")


def deterministic_name(customer_id: int, secret: bytes) -> tuple[str, str]:
    f = _faker()
    f.seed_instance(_seed_from(secret, f"name:{customer_id}"))
    return f.first_name(), f.last_name()


def deterministic_email(customer_id: int, original_email: str, secret: bytes) -> str:
    """Replace the local part with HMAC-derived alphanumeric; preserve the domain."""
    domain = original_email.rsplit("@", 1)[-1] if "@" in original_email else "example.com"
    digest = hmac.new(secret, f"email:{customer_id}".encode(), hashlib.sha256).hexdigest()
    return f"user_{digest[:12]}@{domain}"


def deterministic_phone(customer_id: int, secret: bytes) -> str:
    f = _faker()
    f.seed_instance(_seed_from(secret, f"phone:{customer_id}"))
    return f.phone_number()


def deterministic_address(customer_id: int, secret: bytes) -> str:
    f = _faker()
    f.seed_instance(_seed_from(secret, f"addr:{customer_id}"))
    return f.street_address()
