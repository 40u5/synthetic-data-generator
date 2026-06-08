"""SIN tokenization via deterministic HMAC + vault writeback."""
from __future__ import annotations

import hashlib
import hmac

from sqlalchemy import text

from synthbank.db import get_engine
from synthbank.generator.distributions import luhn_check_digit


def sin_token(sin: str, secret: bytes) -> str:
    """9-digit token derived from HMAC-SHA256(secret, sin) with a valid Luhn check.

    Deterministic: identical SINs produce identical tokens so equality joins
    across the masked dataset still work, but no token can be reversed without
    consulting the vault.
    """
    if len(sin) != 9 or not sin.isdigit():
        raise ValueError("sin must be 9 digits")
    digest = hmac.new(secret, sin.encode(), hashlib.sha256).digest()
    n = int.from_bytes(digest[:8], "big") % (10**8)
    body = f"{n:08d}"
    return body + str(luhn_check_digit(body))


def write_vault(token_to_original: dict[str, str]) -> int:
    """Insert (token, original) pairs into token_vault.sin_tokens. Idempotent."""
    if not token_to_original:
        return 0
    engine = get_engine()
    inserted = 0
    rows = [{"token": t, "original": o} for t, o in token_to_original.items()]
    with engine.begin() as conn:
        stmt = text(
            "INSERT INTO token_vault.sin_tokens (token, original) "
            "VALUES (:token, :original) "
            "ON CONFLICT (token) DO NOTHING"
        )
        result = conn.execute(stmt, rows)
        inserted = result.rowcount or 0
    return inserted
