# Threat model

This document explains *what* we are masking, *how* the masking works, and
*why* each choice is safe — the kind of writeup an internal-audit or OSFI
reviewer would expect before approving a non-prod data flow at a bank.

## What we are protecting against

| Threat | Example | Our mitigation |
|---|---|---|
| Direct PII exposure to non-prod consumers | A QA engineer screen-shares a customer SIN | Tokenize SIN, replace name/email/phone/address |
| Re-identification via linkage | Someone joins our test data to a public voter file by (DOB, postal code) | Generalize DOB to year only; truncate postal to FSA |
| Secret leakage | Test card numbers used to attempt real authorization | FPE the middle of the card; new Luhn check digit |
| Downstream-app validation failure | App rejects masked card because checksum invalid | Preserve length, network BIN, and recompute Luhn |
| Audit trail loss | "Which masking version produced this dataset?" | Logged by the masker; vault writes deterministic |
| Re-identification when needed | Investigator must trace a SIN-token back | Token vault, deterministic, requires DB access |

## Per-field mask map

| Field | Mask | Length preserved | Type preserved | Deterministic | Vault required to reverse |
|---|---|:---:|:---:|:---:|:---:|
| `first_name`, `last_name` | Faker (seeded by HMAC of `customer_id`) | ❌ | ✅ | ✅ | — (irreversible) |
| `email` | `user_<12-hex>@<original-domain>` | ❌ | ✅ | ✅ | — |
| `phone` | Faker phone (seeded per customer) | ❌ | ✅ | ✅ | — |
| `sin` | HMAC-SHA256 → 8 digits + Luhn check | ✅ | ✅ | ✅ | ✅ (via `token_vault.sin_tokens`) |
| `dob` | Year only (Jan 1 of birth year) | ✅ | ✅ | ✅ | — |
| `address_line` | Faker street address | ❌ | ✅ | ✅ | — |
| `city`, `province`, `country` | unchanged | ✅ | ✅ | n/a | — |
| `postal_code` | FSA only (`A1A***`) | ✅ | ✅ | ✅ | — |
| `card_number` | FPE on middle 9 digits, recompute Luhn | ✅ | ✅ | ✅ | (key) |
| `cvv` | Random 3 digits per call | ✅ | ✅ | ❌ | — |
| `holder_name` | masked customer's first+last (uppercase) | ❌ | ✅ | ✅ | — |
| `txn description` | replaced with `[redacted]` | ❌ | ✅ | ✅ | — |
| All other columns | unchanged | ✅ | ✅ | n/a | — |

## Why these choices

### `card_number` — Format-Preserving Encryption

Card numbers are 16 digits with a Luhn checksum and a structured **BIN**
(Bank Identification Number, digits 1–6). We keep the BIN, FPE-encrypt the
middle 9 digits, and recompute the Luhn check digit.

Why this matters:

- Downstream applications often Luhn-validate card input. If we hashed the
  card number we would break those code paths and force the test team to
  disable validation — which is exactly the kind of "test-only flag" that
  ends up leaking into production.
- Preserving the BIN means analytics-style tests (e.g. "what fraction of
  transactions are on Visa?") still produce the right answer in the
  masked dataset.
- The Feistel construction is **deterministic and reversible with the
  key**, so a privileged investigator can re-link a masked card to source
  if a fraud case requires it.

### `sin` — Tokenization + vault

A SIN is exactly the kind of identifier that an attacker would try to
*lookup* against an external list. Hashing produces a value of a different
shape (loses test-data utility), and FPE leaves a recoverable mapping
under the FPE key. We use a separate **tokenization vault** so:

- the masked dataset never carries any inverse information about the SIN;
- re-identification is gated by access to the vault DB, which in
  production lives behind a stricter access boundary than the masked
  dataset itself.

### `postal_code` and `dob` — k-anonymity flavour

The classic re-identification attack against masked health data is the
Sweeney result: ~87% of Americans are uniquely identifiable by (5-digit
ZIP, gender, DOB). For our Canadian data:

- Truncating postal code to the 3-character **FSA** generalizes to
  thousands of addresses.
- Compressing DOB to year-only generalizes from ~365 buckets to 1.

Together they push records into much larger equivalence classes — a
k-anonymity style mitigation appropriate for test data.

### Why determinism matters

For non-production use, the masked dataset must still support **joins and
analytics**. If we replaced names randomly per-row, the same customer
appearing in two test runs would get two different masked names and break
test idempotency. Every mask in this project is keyed off the
record's primary key (`customer_id`, `card_number`, `sin`) and a secret,
so identical inputs always yield identical outputs.

## What is intentionally not protected

- **Aggregate statistics** are preserved (txn amount distribution, merchant
  mix, weekday/weekend skew). This is by design — those are what tests
  exercise. They do not re-identify an individual.
- **Account `balance_cents`, `txn_at` timestamp, and `amount_cents`** are
  preserved. A bank's test data typically needs realistic monetary
  signals for downstream fraud-rule tests to behave like prod.

## Limitations / production-readiness gaps

| Gap | What it would take to close |
|---|---|
| FPE is a teaching Feistel, not NIST FF1/FF3-1 | Swap `DigitFPE` for a certified library (e.g. `pyfpe-ff3`) |
| Token vault lives in the same DB as masked data | Move to a separately-encrypted store; revoke read on `token_vault.*` to non-investigator roles |
| No audit log of mask runs | Add an `audit.mask_runs` table written by the pipeline |
| No KMS / HSM | Pull the FPE key from a KMS (Azure Key Vault, AWS KMS) at startup |
| Faker locale not enforced | Hard-code `en_CA` and validate output against a regex per field |
