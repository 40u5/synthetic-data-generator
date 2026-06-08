"""k-anonymity-style generalization helpers.

These reduce the granularity of identifying attributes so that masked rows
fall into larger equivalence classes (harder to re-identify by linkage).
"""
from __future__ import annotations

from datetime import date


def truncate_postal_to_fsa(postal: str) -> str:
    """Keep the Forward Sortation Area (first 3 chars), mask the LDU.

    Canadian postal codes are A1A 1A1. The FSA is the first 3 chars and is
    much coarser than the full code (one FSA covers thousands of addresses).
    """
    if postal is None:
        return None
    p = postal.replace(" ", "").upper()
    if len(p) < 3:
        return "ZZZ***"
    return p[:3] + "***"


def dob_to_year_only(dob: date) -> date:
    """Generalize a date of birth to January 1 of the birth year."""
    if dob is None:
        return None
    return date(dob.year, 1, 1)
