"""End-to-end card-masking properties — what a tester at TD would verify."""
from synthbank.generator.distributions import is_valid_luhn, luhn_check_digit
from synthbank.masking.fpe import DigitFPE

KEY = b"K" * 32


def _mask_card(card: str, fpe: DigitFPE) -> str:
    bin6, mid9 = card[:6], card[6:15]
    masked_mid = fpe.encrypt(mid9, tweak=bin6.encode())
    body = bin6 + masked_mid
    return body + str(luhn_check_digit(body))


VALID_CARDS = [
    "4111111111111111",   # well-known Visa test number
    "4761732676586174",   # generated Visa
    "5500000000000004",   # known MC test number
    "5555555555554444",
]


def test_masked_card_is_16_digits_and_valid_luhn():
    fpe = DigitFPE(KEY)
    for c in VALID_CARDS:
        m = _mask_card(c, fpe)
        assert len(m) == 16, f"length wrong for {c} -> {m}"
        assert m.isdigit()
        assert is_valid_luhn(m), f"luhn failed for {c} -> {m}"


def test_bin_is_preserved():
    fpe = DigitFPE(KEY)
    for c in VALID_CARDS:
        assert _mask_card(c, fpe)[:6] == c[:6]


def test_card_masking_is_deterministic():
    fpe = DigitFPE(KEY)
    for c in VALID_CARDS:
        assert _mask_card(c, fpe) == _mask_card(c, fpe)


def test_masking_changes_at_least_one_middle_digit():
    """Avoids accidental identity-mapping under unlucky inputs.

    With 10 Feistel rounds + tweak, the masked middle should differ from
    the input middle for every realistic card.
    """
    fpe = DigitFPE(KEY)
    for c in VALID_CARDS:
        assert _mask_card(c, fpe)[6:15] != c[6:15], f"masked middle equals original for {c}"
