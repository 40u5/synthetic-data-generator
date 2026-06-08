-- =============================================================================
-- synthbank schema bootstrap
-- Runs once on first container start (mounted into /docker-entrypoint-initdb.d).
-- Three schemas:
--   source       — raw synthetic "production-like" data with realistic PII
--   masked       — output of the masking pipeline (safe for test environments)
--   token_vault  — irreversible-without-key lookup for re-identification under
--                  privileged access. In real life this would live in a
--                  separately-controlled DB.
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS source;
CREATE SCHEMA IF NOT EXISTS masked;
CREATE SCHEMA IF NOT EXISTS token_vault;

-- -----------------------------------------------------------------------------
-- SOURCE TABLES
-- -----------------------------------------------------------------------------

CREATE TABLE source.customers (
    customer_id     BIGINT PRIMARY KEY,
    first_name      TEXT        NOT NULL,
    last_name       TEXT        NOT NULL,
    email           TEXT        NOT NULL,
    phone           TEXT        NOT NULL,
    sin             CHAR(9)     NOT NULL,
    dob             DATE        NOT NULL,
    address_line    TEXT        NOT NULL,
    city            TEXT        NOT NULL,
    province        CHAR(2)     NOT NULL,
    postal_code     CHAR(6)     NOT NULL,
    country         CHAR(2)     NOT NULL DEFAULT 'CA',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE source.accounts (
    account_id      BIGINT PRIMARY KEY,
    customer_id     BIGINT      NOT NULL REFERENCES source.customers(customer_id) ON DELETE CASCADE,
    account_type    TEXT        NOT NULL CHECK (account_type IN ('chequing','savings','credit','tfsa','rrsp')),
    balance_cents   BIGINT      NOT NULL DEFAULT 0,
    opened_at       TIMESTAMPTZ NOT NULL,
    status          TEXT        NOT NULL DEFAULT 'active' CHECK (status IN ('active','dormant','closed'))
);

CREATE INDEX idx_source_accounts_customer ON source.accounts(customer_id);

CREATE TABLE source.cards (
    card_id         BIGINT PRIMARY KEY,
    account_id      BIGINT      NOT NULL REFERENCES source.accounts(account_id) ON DELETE CASCADE,
    card_number     CHAR(16)    NOT NULL,
    cvv             CHAR(3)     NOT NULL,
    exp_month       SMALLINT    NOT NULL CHECK (exp_month BETWEEN 1 AND 12),
    exp_year        SMALLINT    NOT NULL,
    holder_name     TEXT        NOT NULL,
    network         TEXT        NOT NULL CHECK (network IN ('visa','mastercard','amex')),
    issued_at       TIMESTAMPTZ NOT NULL,
    status          TEXT        NOT NULL DEFAULT 'active' CHECK (status IN ('active','locked','expired'))
);

CREATE INDEX idx_source_cards_account ON source.cards(account_id);

CREATE TABLE source.merchants (
    merchant_id     BIGINT PRIMARY KEY,
    name            TEXT        NOT NULL,
    mcc             CHAR(4)     NOT NULL,
    city            TEXT        NOT NULL,
    country         CHAR(2)     NOT NULL DEFAULT 'CA'
);

CREATE TABLE source.transactions (
    transaction_id  BIGINT PRIMARY KEY,
    account_id      BIGINT      NOT NULL REFERENCES source.accounts(account_id) ON DELETE CASCADE,
    card_id         BIGINT          NULL REFERENCES source.cards(card_id) ON DELETE SET NULL,
    merchant_id     BIGINT          NULL REFERENCES source.merchants(merchant_id) ON DELETE SET NULL,
    amount_cents    BIGINT      NOT NULL,
    currency        CHAR(3)     NOT NULL DEFAULT 'CAD',
    txn_type        TEXT        NOT NULL CHECK (txn_type IN ('purchase','refund','transfer','withdrawal','deposit','fee')),
    status          TEXT        NOT NULL DEFAULT 'settled' CHECK (status IN ('pending','settled','reversed','declined')),
    txn_at          TIMESTAMPTZ NOT NULL,
    description     TEXT
);

CREATE INDEX idx_source_txn_account ON source.transactions(account_id);
CREATE INDEX idx_source_txn_at      ON source.transactions(txn_at);
CREATE INDEX idx_source_txn_merchant ON source.transactions(merchant_id);

-- -----------------------------------------------------------------------------
-- MASKED TABLES  (mirror DDL — the masking pipeline TRUNCATEs + INSERTs)
-- -----------------------------------------------------------------------------

CREATE TABLE masked.customers (LIKE source.customers INCLUDING ALL);
CREATE TABLE masked.accounts (LIKE source.accounts INCLUDING ALL);
CREATE TABLE masked.cards (LIKE source.cards INCLUDING ALL);
CREATE TABLE masked.merchants (LIKE source.merchants INCLUDING ALL);
CREATE TABLE masked.transactions (LIKE source.transactions INCLUDING ALL);

-- -----------------------------------------------------------------------------
-- TOKEN VAULT
-- -----------------------------------------------------------------------------
-- Lookup from token → original SIN. The token itself is deterministic so the
-- masked dataset preserves equality joins on SIN without ever exposing the raw
-- value. In production this table would be in a hardened, separately-encrypted
-- store with strict break-glass access.

CREATE TABLE token_vault.sin_tokens (
    token       CHAR(9)      PRIMARY KEY,
    original    CHAR(9)      NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
