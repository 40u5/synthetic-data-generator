import pytest

from synthbank.masking.fpe import DigitFPE

KEY_A = b"A" * 32
KEY_B = b"B" * 32


@pytest.mark.parametrize("plaintext", ["12", "12345", "123456789", "9999999999", "0000000001"])
def test_round_trip(plaintext: str):
    fpe = DigitFPE(KEY_A)
    ct = fpe.encrypt(plaintext, tweak=b"tw")
    assert len(ct) == len(plaintext)
    assert ct.isdigit()
    assert fpe.decrypt(ct, tweak=b"tw") == plaintext


def test_deterministic():
    fpe = DigitFPE(KEY_A)
    assert fpe.encrypt("123456789", tweak=b"X") == fpe.encrypt("123456789", tweak=b"X")


def test_tweak_changes_output():
    fpe = DigitFPE(KEY_A)
    a = fpe.encrypt("123456789", tweak=b"X")
    b = fpe.encrypt("123456789", tweak=b"Y")
    assert a != b


def test_key_changes_output():
    a = DigitFPE(KEY_A).encrypt("123456789", tweak=b"X")
    b = DigitFPE(KEY_B).encrypt("123456789", tweak=b"X")
    assert a != b


def test_rejects_non_digit_input():
    with pytest.raises(ValueError):
        DigitFPE(KEY_A).encrypt("12abc")


def test_rejects_too_short_input():
    with pytest.raises(ValueError):
        DigitFPE(KEY_A).encrypt("1")


def test_rejects_short_key():
    with pytest.raises(ValueError):
        DigitFPE(b"short")


def test_rejects_odd_rounds():
    with pytest.raises(ValueError):
        DigitFPE(KEY_A, rounds=9)
