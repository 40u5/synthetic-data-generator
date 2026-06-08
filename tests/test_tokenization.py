import pytest

from synthbank.generator.distributions import is_valid_luhn
from synthbank.masking.tokenization import sin_token

SECRET = b"a-pretty-long-secret-for-tests" + b"x" * 16


def test_token_is_nine_digits_with_valid_luhn():
    t = sin_token("123456782", SECRET)
    assert len(t) == 9
    assert t.isdigit()
    assert is_valid_luhn(t)


def test_tokenization_is_deterministic():
    assert sin_token("123456782", SECRET) == sin_token("123456782", SECRET)


def test_different_sins_map_to_different_tokens():
    a = sin_token("123456782", SECRET)
    b = sin_token("987654322", SECRET)
    assert a != b


def test_different_secrets_change_token():
    a = sin_token("123456782", SECRET)
    b = sin_token("123456782", b"different" + b"x" * 28)
    assert a != b


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        sin_token("12345", SECRET)
    with pytest.raises(ValueError):
        sin_token("ABCDEFGHI", SECRET)
