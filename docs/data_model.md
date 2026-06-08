# Data model

DDL is in [`infra/postgres/init.sql`](../infra/postgres/init.sql). Schemas:

- `source.*` — generated synthetic banking data (realistic PII)
- `masked.*` — same shape, after masking
- `token_vault.sin_tokens` — SIN tokenization mapping

## ER diagram

```
   ┌───────────────┐
   │   customers   │  PK customer_id
   └───────┬───────┘
           │ 1
           │ N
   ┌───────▼───────┐                ┌───────────────┐
   │   accounts    │ ←──── FK ──── ─│     cards     │  PK card_id
   │ FK customer_id│ N          1   │ FK account_id │
   └───────┬───────┘                └───────────────┘
           │ 1
           │ N
   ┌───────▼───────┐                ┌───────────────┐
   │ transactions  │ ─── FK (nullable) ──▶│  merchants  │
   │ FK account_id │                ┌───────────────┘
   │ FK card_id    │
   │ FK merchant_id│
   └───────────────┘
```

## Tables

### `customers`
Primary identity. One row per banking customer.

| column | type | notes |
|---|---|---|
| `customer_id` | `BIGINT PK` | Stable integer ID |
| `first_name`, `last_name` | `TEXT` | masked → Faker name |
| `email` | `TEXT` | masked → `user_<12-hex>@<domain>` |
| `phone` | `TEXT` | masked → Faker phone |
| `sin` | `CHAR(9)` | masked → vault-issued token |
| `dob` | `DATE` | masked → Jan 1 of birth year |
| `address_line` | `TEXT` | masked → Faker street |
| `city`, `province`, `country` | text | unchanged |
| `postal_code` | `CHAR(6)` | masked → `A1A***` (FSA) |
| `created_at` | `TIMESTAMPTZ` | unchanged |

### `accounts`
One customer has many accounts. No PII directly.

| column | type | notes |
|---|---|---|
| `account_id` | `BIGINT PK` | |
| `customer_id` | `BIGINT FK` | → `customers` |
| `account_type` | check-constrained text | chequing / savings / credit / tfsa / rrsp |
| `balance_cents` | `BIGINT` | signed; negative for credit |
| `opened_at` | `TIMESTAMPTZ` | unchanged across mask |
| `status` | text | active / dormant / closed |

### `cards`
Chequing and credit accounts may have 0–2 cards. Cards carry PII.

| column | type | notes |
|---|---|---|
| `card_id` | `BIGINT PK` | |
| `account_id` | `BIGINT FK` | → `accounts` |
| `card_number` | `CHAR(16)` | masked → FPE on middle 9, BIN preserved |
| `cvv` | `CHAR(3)` | masked → random 3 digits |
| `exp_month`, `exp_year` | smallint | unchanged |
| `holder_name` | text | masked → matches masked customer name |
| `network` | text | visa / mastercard / amex |
| `issued_at` | `TIMESTAMPTZ` | unchanged |
| `status` | text | active / locked / expired |

### `merchants`
Static-ish lookup. No PII.

| column | type | notes |
|---|---|---|
| `merchant_id` | `BIGINT PK` | |
| `name` | text | unchanged |
| `mcc` | `CHAR(4)` | ISO 18245 merchant category code |
| `city`, `country` | text | unchanged |

### `transactions`
Fact table. Largest by row count.

| column | type | notes |
|---|---|---|
| `transaction_id` | `BIGINT PK` | |
| `account_id` | `BIGINT FK` | → `accounts` |
| `card_id` | `BIGINT FK NULL` | → `cards` (nullable for transfers/deposits) |
| `merchant_id` | `BIGINT FK NULL` | → `merchants` |
| `amount_cents` | `BIGINT` | signed; negative = debit |
| `currency` | `CHAR(3)` | default `CAD` |
| `txn_type` | check-constrained text | purchase / refund / transfer / withdrawal / deposit / fee |
| `status` | text | settled / pending / reversed / declined |
| `txn_at` | `TIMESTAMPTZ` | unchanged |
| `description` | text | masked → `[redacted]` |

### `token_vault.sin_tokens`
The privileged lookup table.

| column | type | notes |
|---|---|---|
| `token` | `CHAR(9) PK` | masked SIN |
| `original` | `CHAR(9) UNIQUE` | source SIN |
| `created_at` | `TIMESTAMPTZ` | insert time |
