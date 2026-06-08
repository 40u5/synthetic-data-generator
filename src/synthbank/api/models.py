"""Pydantic response schemas for the API."""
from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Row(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Customer(_Row):
    customer_id: int
    first_name: str
    last_name: str
    email: str
    phone: str
    sin: str = Field(description="Vault-issued token (NOT a real SIN)")
    dob: date
    address_line: str
    city: str
    province: str
    postal_code: str
    country: str
    created_at: datetime


class Account(_Row):
    account_id: int
    customer_id: int
    account_type: Literal["chequing", "savings", "credit", "tfsa", "rrsp"]
    balance_cents: int
    opened_at: datetime
    status: Literal["active", "dormant", "closed"]


class Card(_Row):
    card_id: int
    account_id: int
    card_number: str = Field(description="Format-preserving masked; BIN preserved, valid Luhn")
    cvv: str
    exp_month: int
    exp_year: int
    holder_name: str
    network: Literal["visa", "mastercard", "amex"]
    issued_at: datetime
    status: Literal["active", "locked", "expired"]


class Transaction(_Row):
    transaction_id: int
    account_id: int
    card_id: int | None
    merchant_id: int | None
    amount_cents: int
    currency: str
    txn_type: Literal["purchase", "refund", "transfer", "withdrawal", "deposit", "fee"]
    status: Literal["pending", "settled", "reversed", "declined"]
    txn_at: datetime
    description: str | None


class CustomerWithRelations(Customer):
    accounts: list[Account] = []
    cards: list[Card] = []
    recent_transactions: list[Transaction] = []


class SubsetResponse(BaseModel):
    pct: float
    seed: int
    out_dir: str
    counts: dict[str, int]


class StatsResponse(BaseModel):
    source: dict[str, int]
    masked: dict[str, int]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    postgres: bool
    version: str
