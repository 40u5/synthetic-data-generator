"""Generate the histograms used in docs/distributions.md.

Usage:
    python scripts/plot_distributions.py
Outputs:
    docs/images/amount_distribution.png
    docs/images/weekday_vs_weekend.png
    docs/images/hour_of_day_by_mcc.png
    docs/images/accounts_per_customer.png
    docs/images/account_types.png
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from sqlalchemy import text

from synthbank.db import get_engine
from synthbank.generator.merchants import MCC_PROFILES

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "images"
OUT.mkdir(parents=True, exist_ok=True)

MCC_LABELS = {row[0]: row[1] for row in MCC_PROFILES}

plt.rcParams.update(
    {
        "figure.dpi": 110,
        "figure.facecolor": "white",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 10,
    }
)


def _fetch(sql: str) -> pl.DataFrame:
    with get_engine().connect() as conn:
        rows = conn.execute(text(sql)).mappings().all()
    if not rows:
        return pl.DataFrame()
    return pl.DataFrame([dict(r) for r in rows])


# ---------------------------------------------------------------------------

def plot_amount_distribution() -> Path:
    df = _fetch(
        """
        SELECT abs(amount_cents) / 100.0 AS dollars
        FROM source.transactions
        WHERE txn_type IN ('purchase','refund','withdrawal','deposit')
          AND amount_cents != 0
        """
    )
    values = np.asarray(df["dollars"].to_list(), dtype=float)
    values = values[(values > 0) & (values < 10_000)]  # clip extreme outliers for shape
    bins = np.logspace(np.log10(max(values.min(), 0.1)), np.log10(values.max()), 60)
    fig, ax = plt.subplots(figsize=(9, 4.5))
    ax.hist(values, bins=bins, color="#3b82f6", edgecolor="white")
    ax.set_xscale("log")
    ax.set_xlabel("transaction amount ($, log scale)")
    ax.set_ylabel("count")
    ax.set_title(
        f"Transaction amount distribution  —  n={len(values):,}  (log-x; log-normal shape)",
        loc="left",
    )
    fig.tight_layout()
    p = OUT / "amount_distribution.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def plot_weekday_vs_weekend() -> Path:
    df = _fetch(
        """
        SELECT m.mcc,
               CASE WHEN EXTRACT(ISODOW FROM t.txn_at) IN (6,7) THEN 'weekend' ELSE 'weekday' END AS day_type,
               count(*) AS n
        FROM source.transactions t
        JOIN source.merchants m USING (merchant_id)
        GROUP BY m.mcc, day_type
        """
    )
    # Normalize: weekend rate / weekday rate, weighted per day.
    # Five weekdays, two weekend days, so per-day rate = count / N_days.
    df = df.with_columns(
        per_day=pl.when(pl.col("day_type") == "weekend").then(pl.col("n") / 2.0).otherwise(pl.col("n") / 5.0)
    )
    pivot = df.pivot(values="per_day", index="mcc", on="day_type", aggregate_function="first").fill_null(0)
    pivot = pivot.with_columns(label=pl.col("mcc").map_elements(lambda m: MCC_LABELS.get(m, m), return_dtype=pl.Utf8))
    pivot = pivot.with_columns(ratio=pl.col("weekend") / pl.col("weekday")).sort("ratio", descending=True)

    fig, ax = plt.subplots(figsize=(9, 5.5))
    y = list(range(pivot.height))
    ax.barh(y, pivot["ratio"].to_list(), color="#10b981", edgecolor="white")
    ax.axvline(1.0, color="#6b7280", linestyle="--", linewidth=1)
    ax.set_yticks(y, pivot["label"].to_list())
    ax.invert_yaxis()
    ax.set_xlabel("weekend / weekday rate (1.0 = even)")
    ax.set_title("Transactions per category — weekend vs weekday bias", loc="left")
    fig.tight_layout()
    p = OUT / "weekday_vs_weekend.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def plot_hour_of_day_by_mcc() -> Path:
    df = _fetch(
        """
        SELECT m.mcc,
               EXTRACT(HOUR FROM t.txn_at)::int AS hour,
               count(*) AS n
        FROM source.transactions t
        JOIN source.merchants m USING (merchant_id)
        WHERE m.mcc IN ('5812','5814','5541','4111','5813','5732')
        GROUP BY m.mcc, hour
        """
    )
    fig, ax = plt.subplots(figsize=(9, 5))
    for mcc, sub in df.group_by("mcc"):
        sub = sub.sort("hour")
        ax.plot(
            sub["hour"].to_list(),
            sub["n"].to_list(),
            marker="o",
            markersize=3,
            label=MCC_LABELS.get(mcc[0] if isinstance(mcc, tuple) else mcc,
                                  mcc[0] if isinstance(mcc, tuple) else mcc),
        )
    ax.set_xticks(range(0, 24, 2))
    ax.set_xlabel("hour of day (UTC)")
    ax.set_ylabel("transaction count")
    ax.set_title("Transactions by hour — category-shaped time-of-day skew", loc="left")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    fig.tight_layout()
    p = OUT / "hour_of_day_by_mcc.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def plot_accounts_per_customer() -> Path:
    df = _fetch(
        """
        SELECT n_accounts, count(*) AS n_customers FROM (
            SELECT customer_id, count(*) AS n_accounts
            FROM source.accounts GROUP BY customer_id
        ) sub
        GROUP BY n_accounts ORDER BY n_accounts
        """
    )
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(df["n_accounts"].to_list(), df["n_customers"].to_list(),
           color="#f59e0b", edgecolor="white")
    ax.set_xlabel("number of accounts held by a customer")
    ax.set_ylabel("number of customers")
    ax.set_title("Accounts per customer — modal at 2", loc="left")
    fig.tight_layout()
    p = OUT / "accounts_per_customer.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def plot_account_types() -> Path:
    df = _fetch(
        """
        SELECT account_type, count(*) AS n
        FROM source.accounts GROUP BY account_type ORDER BY n DESC
        """
    )
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.bar(df["account_type"].to_list(), df["n"].to_list(),
           color="#8b5cf6", edgecolor="white")
    ax.set_xlabel("account type")
    ax.set_ylabel("count")
    ax.set_title("Account type mix", loc="left")
    fig.tight_layout()
    p = OUT / "account_types.png"
    fig.savefig(p)
    plt.close(fig)
    return p


if __name__ == "__main__":
    for fn in (
        plot_amount_distribution,
        plot_weekday_vs_weekend,
        plot_hour_of_day_by_mcc,
        plot_accounts_per_customer,
        plot_account_types,
    ):
        p = fn()
        print(f"wrote {p.relative_to(ROOT)}")
