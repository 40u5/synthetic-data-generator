from datetime import date

from synthbank.masking.anonymization import dob_to_year_only, truncate_postal_to_fsa


def test_postal_keeps_first_three_chars():
    assert truncate_postal_to_fsa("M5V3A8") == "M5V***"
    assert truncate_postal_to_fsa("M5V 3A8") == "M5V***"
    assert truncate_postal_to_fsa("k1a0b1") == "K1A***"


def test_postal_handles_short_input():
    assert truncate_postal_to_fsa("AB") == "ZZZ***"


def test_dob_collapses_to_jan_1():
    assert dob_to_year_only(date(1987, 6, 4)) == date(1987, 1, 1)


def test_dob_passes_through_none():
    assert dob_to_year_only(None) is None
