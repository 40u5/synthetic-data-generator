"""Post-mask data-quality assertions, run against the masked.* tables.

These are the kind of checks a banking data-engineering team would gate every
mask run on. They fail loudly if a masker change accidentally leaks PII.
"""
from __future__ import annotations

import re

import pytest
from sqlalchemy import text

from synthbank.db import get_engine
from synthbank.generator.distributions import is_valid_luhn

pytestmark = pytest.mark.db


def _scalar(sql: str) -> int:
    with get_engine().connect() as conn:
        return conn.execute(text(sql)).scalar() or 0


def test_masked_tables_have_rows():
    assert _scalar("SELECT count(*) FROM masked.customers") > 0, "run `synthbank generate` + `synthbank mask` first"
    assert _scalar("SELECT count(*) FROM masked.cards") > 0


def test_no_raw_postal_codes_in_masked():
    """Every masked postal code must end in ***."""
    bad = _scalar("SELECT count(*) FROM masked.customers WHERE postal_code NOT LIKE '___***'")
    assert bad == 0, f"{bad} customers still have full postal codes"


def test_dob_is_jan_1():
    bad = _scalar(
        "SELECT count(*) FROM masked.customers "
        "WHERE EXTRACT(MONTH FROM dob) != 1 OR EXTRACT(DAY FROM dob) != 1"
    )
    assert bad == 0, f"{bad} customers have a DOB month/day other than Jan 1"


def test_masked_emails_have_no_original_local_part():
    """All masked emails should follow user_<hex>@<domain>."""
    pat = re.compile(r"^user_[0-9a-f]{12}@")
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT email FROM masked.customers")).scalars().all()
    bad = [e for e in rows if not pat.match(e)]
    assert not bad, f"unmasked emails: {bad[:5]}"


def test_every_card_passes_luhn():
    with get_engine().connect() as conn:
        rows = conn.execute(text("SELECT card_number FROM masked.cards")).scalars().all()
    bad = [c for c in rows if not is_valid_luhn(c)]
    assert not bad, f"{len(bad)} masked cards failed Luhn"


def test_card_bins_match_source():
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT s.card_id, substr(s.card_number, 1, 6) AS src_bin, "
                "substr(m.card_number, 1, 6) AS mask_bin "
                "FROM source.cards s JOIN masked.cards m USING (card_id)"
            )
        ).all()
    bad = [r for r in rows if r.src_bin != r.mask_bin]
    assert not bad, f"{len(bad)} cards have BIN mismatch"


def test_card_holder_matches_masked_customer():
    """Each masked card's holder_name = masked customer first+last (uppercased)."""
    with get_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT c.card_id, c.holder_name, upper(cu.first_name||' '||cu.last_name) AS expected "
                "FROM masked.cards c JOIN masked.accounts a USING (account_id) "
                "JOIN masked.customers cu USING (customer_id)"
            )
        ).all()
    bad = [r for r in rows if r.holder_name != r.expected]
    assert not bad, f"{len(bad)} cards have inconsistent holder_name"


def test_descriptions_are_redacted():
    bad = _scalar(
        "SELECT count(*) FROM masked.transactions WHERE description != '[redacted]'"
    )
    assert bad == 0, f"{bad} transactions kept their original description"


def test_sins_tokenized_no_overlap_with_source():
    """No masked SIN equals its source SIN — would mean tokenization noop."""
    leaks = _scalar(
        "SELECT count(*) FROM source.customers s JOIN masked.customers m USING (customer_id) "
        "WHERE s.sin = m.sin"
    )
    # The HMAC collision space for 8-decimal output is ~1e-8 per row; for typical
    # demo datasets this should always be exactly 0.
    assert leaks == 0, f"{leaks} customers had identical source vs masked SIN"


def test_vault_covers_every_masked_sin():
    missing = _scalar(
        "SELECT count(*) FROM masked.customers m "
        "WHERE NOT EXISTS (SELECT 1 FROM token_vault.sin_tokens v WHERE v.token = m.sin)"
    )
    assert missing == 0, f"{missing} tokens missing from the vault"
