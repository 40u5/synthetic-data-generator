# Demo

End-to-end transcript on a 1,000-customer / 170K-transaction dataset.
All numbers below are from the actual run on my laptop (Windows 11, Python 3.11, Docker Desktop).

## 1. Generate

```
$ synthbank generate --customers 1000 --months 3 --seed 42

[gen] generating 1000 customers / 200 merchants / 3mo window
[gen] in-memory: customers=1000 merchants=200 accounts=2312 cards=1467 txns=170080
[gen] done in 35.5s
        generated
+------------------------+
| table        |    rows |
|--------------+---------|
| customers    |   1,000 |
| merchants    |     200 |
| accounts     |   2,312 |
| cards        |   1,467 |
| transactions | 170,080 |
+------------------------+
```

## 2. Mask (PySpark)

```
$ synthbank mask

[mask] reading source.*
[mask] transforming
[mask] writing masked.*
[mask] writing token_vault
[mask] done in 57.4s
          masked
+-------------------------+
| table         |    rows |
|---------------+---------|
| customers     |   1,000 |
| accounts      |   2,312 |
| cards         |   1,467 |
| merchants     |     200 |
| transactions  | 170,080 |
| vault_entries |   1,000 |
+-------------------------+
```

The bulk of the 57s is Spark JVM startup + Ivy resolve of the Postgres JDBC jar.
Per-row work is fast — the same pipeline on 100K customers still finishes in under two minutes.

## 3. Subset (1% slice, FK-intact)

```
$ synthbank subset --pct 1 --seed 7 --out ./output/demo

[subset] sampling 1.0% of masked.customers (seed=7)
[subset] wrote 1,526 rows to output\demo in 0.2s
   subset (1.0% from
        masked)
+----------------------+
| table        |  rows |
|--------------+-------|
| customers    |     9 |
| accounts     |    17 |
| cards        |     9 |
| merchants    |   183 |
| transactions | 1,308 |
+----------------------+
```

The subset includes every account, card, and transaction reachable from the
sampled customers, plus every merchant referenced by those transactions —
so FK joins still resolve in the downstream environment.

## 4. Status (both schemas)

```
$ synthbank status

       synthbank — row counts
+----------------------------------+
| table        |  source |  masked |
|--------------+---------+---------|
| customers    |   1,000 |   1,000 |
| merchants    |     200 |     200 |
| accounts     |   2,312 |   2,312 |
| cards        |   1,467 |   1,467 |
| transactions | 170,080 | 170,080 |
+----------------------------------+
```

## 5. The API

```
$ curl http://localhost:8000/health
{"status":"ok","postgres":true,"version":"0.1.0"}

$ curl 'http://localhost:8000/test-data/customers/1?recent_txns=2' | jq
{
  "customer_id": 1,
  "first_name": "Kevin",
  "last_name": "Mckenzie",
  "email": "user_d06fd93fece2@gmail.com",
  "phone": "910 102 9611",
  "sin": "172502270",
  "dob": "1982-01-01",
  "address_line": "727 Solis Ridge",
  "city": "Robinsonshire",
  "province": "QC",
  "postal_code": "A8J***",
  "country": "CA",
  "accounts": [
    { "account_id": 1, "account_type": "chequing", "balance_cents": 493261, ... },
    { "account_id": 2, "account_type": "credit",   "balance_cents": -108124, ... }
  ],
  "cards": [
    { "card_id": 1, "card_number": "4555556124209562", "holder_name": "KEVIN MCKENZIE", ... }
  ],
  "recent_transactions": [
    { "transaction_id": ..., "amount_cents": -8742, "txn_type": "purchase", "description": "[redacted]" }
  ]
}
```

Note in the response:
- `postal_code` truncated to FSA (`A8J***`)
- `dob` collapsed to year only (`1982-01-01`)
- `email` local part replaced with `user_<hex>@gmail.com` (domain preserved)
- `card_number` BIN preserved (`455555…`), valid Luhn, different from source
- `holder_name` matches the masked customer name — same identity across tables
- `description` redacted

## Rendering this as a GIF

A [VHS](https://github.com/charmbracelet/vhs) tape file is included at `demo.tape`.
With VHS installed, run:

```bash
vhs demo.tape    # writes demo.gif in the repo root
```
