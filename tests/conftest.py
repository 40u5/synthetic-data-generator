"""Shared fixtures + DB availability detection."""
from __future__ import annotations

import pytest
from sqlalchemy import text

from synthbank.db import get_engine


def _db_reachable() -> bool:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


_HAS_DB = _db_reachable()


def pytest_collection_modifyitems(config, items):
    skip_db = pytest.mark.skip(reason="No Postgres available (start docker compose up postgres)")
    for item in items:
        if "db" in item.keywords and not _HAS_DB:
            item.add_marker(skip_db)
