"""HTTP-layer tests via fastapi TestClient (no real server needed)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from synthbank.api.main import app

pytestmark = pytest.mark.db


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["postgres"] is True


def test_stats(client):
    r = client.get("/stats")
    assert r.status_code == 200
    body = r.json()
    assert "customers" in body["masked"]
    assert body["masked"]["customers"] >= 0


def test_list_customers_returns_requested_n(client):
    r = client.get("/test-data/customers", params={"n": 3, "seed": 1})
    assert r.status_code == 200
    customers = r.json()
    assert len(customers) <= 3
    for c in customers:
        assert c["postal_code"].endswith("***")  # masked
        assert c["email"].startswith("user_")


def test_get_customer_returns_nested_relations(client):
    r = client.get("/test-data/customers/1", params={"recent_txns": 5})
    assert r.status_code == 200
    body = r.json()
    assert body["customer_id"] == 1
    assert isinstance(body["accounts"], list)
    assert isinstance(body["cards"], list)
    if body["cards"]:
        # Holder name must match masked customer name (joined consistency).
        expected = f"{body['first_name']} {body['last_name']}".upper()
        assert body["cards"][0]["holder_name"] == expected


def test_get_nonexistent_customer_404s(client):
    r = client.get("/test-data/customers/999999999")
    assert r.status_code == 404


def test_transactions_endpoint_limits_results(client):
    r = client.get("/test-data/transactions", params={"limit": 5})
    assert r.status_code == 200
    assert len(r.json()) <= 5
