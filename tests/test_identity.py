from synthbank.masking.identity import (
    deterministic_address,
    deterministic_email,
    deterministic_name,
    deterministic_phone,
)

SECRET = b"x" * 32


def test_name_is_deterministic_per_customer():
    a = deterministic_name(1, SECRET)
    b = deterministic_name(1, SECRET)
    c = deterministic_name(2, SECRET)
    assert a == b
    assert a != c


def test_email_preserves_domain():
    masked = deterministic_email(7, "alice@gmail.com", SECRET)
    assert masked.endswith("@gmail.com")
    assert "alice" not in masked


def test_email_is_deterministic():
    a = deterministic_email(7, "alice@gmail.com", SECRET)
    b = deterministic_email(7, "alice@gmail.com", SECRET)
    assert a == b


def test_phone_and_address_are_deterministic():
    assert deterministic_phone(42, SECRET) == deterministic_phone(42, SECRET)
    assert deterministic_address(42, SECRET) == deterministic_address(42, SECRET)
