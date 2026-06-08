from synthbank.generator.distributions import (
    is_valid_luhn,
    luhn_check_digit,
    make_valid_luhn,
)


def test_known_visa_card_passes():
    # 4111111111111111 is a well-known test card with a valid Luhn checksum.
    assert is_valid_luhn("4111111111111111")


def test_invalid_card_fails():
    assert not is_valid_luhn("4111111111111112")


def test_make_valid_luhn_round_trips():
    body = "4111111111111111"[:-1]
    assert make_valid_luhn(body) == "4111111111111111"


def test_check_digit_is_single_digit():
    for body in ["1", "12", "999999999", "12345678901234"]:
        d = luhn_check_digit(body)
        assert 0 <= d <= 9
