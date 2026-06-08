"""End-to-end masking pipeline: source.* → masked.* (+ token_vault writeback)."""
from __future__ import annotations

import time

from pyspark.sql import DataFrame, SparkSession
from pyspark.sql import functions as F
from pyspark.sql.types import StringType, StructField, StructType

from synthbank.config import get_settings
from synthbank.generator.distributions import luhn_check_digit
from synthbank.masking.anonymization import dob_to_year_only, truncate_postal_to_fsa
from synthbank.masking.fpe import DigitFPE
from synthbank.masking.identity import (
    deterministic_address,
    deterministic_email,
    deterministic_name,
    deterministic_phone,
)
from synthbank.masking.spark import build_spark, read_table, write_table
from synthbank.masking.tokenization import sin_token, write_vault


# ----- UDF factories --------------------------------------------------------
# We build the secrets once and close over them so each Python worker can run
# the same logic without re-reading settings on every row.

def _udfs(fpe_key: bytes, token_secret: bytes):
    fpe = DigitFPE(fpe_key, rounds=10)

    def mask_card_number(card: str) -> str:
        if card is None or len(card) != 16 or not card.isdigit():
            return card
        bin6, middle9 = card[:6], card[6:15]
        masked_middle = fpe.encrypt(middle9, tweak=bin6.encode())
        body15 = bin6 + masked_middle
        return body15 + str(luhn_check_digit(body15))

    def mask_cvv(_cvv: str) -> str:
        # Don't preserve secrets in test data — random per call.
        import random
        return f"{random.randrange(1000):03d}"

    def mask_first_name(cid: int) -> str:
        return deterministic_name(int(cid), token_secret)[0]

    def mask_last_name(cid: int) -> str:
        return deterministic_name(int(cid), token_secret)[1]

    def mask_email(cid: int, original: str) -> str:
        return deterministic_email(int(cid), original or "x@example.com", token_secret)

    def mask_phone(cid: int) -> str:
        return deterministic_phone(int(cid), token_secret)

    def mask_address(cid: int) -> str:
        return deterministic_address(int(cid), token_secret)

    def mask_sin(s: str) -> str:
        return sin_token(s, token_secret)

    def mask_postal(p: str) -> str:
        return truncate_postal_to_fsa(p)

    def mask_dob(d):
        return dob_to_year_only(d)

    def mask_description(_desc: str) -> str:
        # Free-text descriptions can leak PII (names, account hints). Replace
        # with a stable opaque label.
        return "[redacted]"

    return {
        "card_number":  F.udf(mask_card_number, StringType()),
        "cvv":          F.udf(mask_cvv, StringType()),
        "first_name":   F.udf(mask_first_name, StringType()),
        "last_name":    F.udf(mask_last_name, StringType()),
        "email":        F.udf(mask_email, StringType()),
        "phone":        F.udf(mask_phone, StringType()),
        "address":      F.udf(mask_address, StringType()),
        "sin":          F.udf(mask_sin, StringType()),
        "postal":       F.udf(mask_postal, StringType()),
        "dob":          F.udf(mask_dob, "date"),
        "description":  F.udf(mask_description, StringType()),
    }


# ----- pipeline -------------------------------------------------------------

def _mask_customers(df: DataFrame, udfs) -> DataFrame:
    return (
        df.withColumn("first_name",   udfs["first_name"](F.col("customer_id")))
          .withColumn("last_name",    udfs["last_name"](F.col("customer_id")))
          .withColumn("email",        udfs["email"](F.col("customer_id"), F.col("email")))
          .withColumn("phone",        udfs["phone"](F.col("customer_id")))
          .withColumn("sin",          udfs["sin"](F.col("sin")))
          .withColumn("dob",          udfs["dob"](F.col("dob")))
          .withColumn("address_line", udfs["address"](F.col("customer_id")))
          .withColumn("postal_code",  udfs["postal"](F.col("postal_code")))
    )


def _mask_cards(df_cards: DataFrame, df_accounts: DataFrame, df_masked_customers: DataFrame, udfs) -> DataFrame:
    masked_name = (
        df_masked_customers.select(
            F.col("customer_id"),
            F.upper(F.concat_ws(" ", F.col("first_name"), F.col("last_name"))).alias("masked_holder_name"),
        )
    )
    joined = (
        df_cards
        .join(df_accounts.select("account_id", "customer_id"), on="account_id", how="left")
        .join(masked_name, on="customer_id", how="left")
    )
    return (
        joined
        .withColumn("card_number", udfs["card_number"](F.col("card_number")))
        .withColumn("cvv",         udfs["cvv"](F.col("cvv")))
        .withColumn("holder_name", F.coalesce(F.col("masked_holder_name"), F.col("holder_name")))
        .drop("customer_id", "masked_holder_name")
    )


def _mask_transactions(df: DataFrame, udfs) -> DataFrame:
    return df.withColumn("description", udfs["description"](F.col("description")))


def _collect_vault(spark: SparkSession, df_src_cust: DataFrame, df_masked_cust: DataFrame) -> dict[str, str]:
    pairs = (
        df_src_cust.select(F.col("customer_id"), F.col("sin").alias("original_sin"))
        .join(
            df_masked_cust.select(F.col("customer_id"), F.col("sin").alias("token")),
            on="customer_id",
        )
        .select("token", "original_sin")
        .distinct()
        .collect()
    )
    return {row["token"]: row["original_sin"] for row in pairs}


def run_masking(spark_master: str = "local[*]") -> dict[str, int]:
    settings = get_settings()
    fpe_key = bytes.fromhex(settings.fpe_key)
    token_secret = settings.token_secret.encode()

    started = time.time()
    spark = build_spark(master=spark_master)
    try:
        udfs = _udfs(fpe_key, token_secret)

        print("[mask] reading source.*")
        src_customers    = read_table(spark, "source.customers")
        src_accounts     = read_table(spark, "source.accounts")
        src_cards        = read_table(spark, "source.cards")
        src_merchants    = read_table(spark, "source.merchants")
        src_transactions = read_table(spark, "source.transactions")

        print("[mask] transforming")
        masked_customers = _mask_customers(src_customers, udfs).cache()
        masked_customers.count()  # materialize cache
        masked_cards     = _mask_cards(src_cards, src_accounts, masked_customers, udfs)
        masked_txns      = _mask_transactions(src_transactions, udfs)

        print("[mask] writing masked.*")
        # Order: independent writes — schema has no FKs on masked.*
        write_table(masked_customers, "masked.customers")
        write_table(src_accounts,     "masked.accounts")
        write_table(masked_cards,     "masked.cards")
        write_table(src_merchants,    "masked.merchants")
        write_table(masked_txns,      "masked.transactions")

        print("[mask] writing token_vault")
        vault = _collect_vault(spark, src_customers, masked_customers)
        n_vault = write_vault(vault)

        counts = {
            "customers":    masked_customers.count(),
            "accounts":     src_accounts.count(),
            "cards":        masked_cards.count(),
            "merchants":    src_merchants.count(),
            "transactions": masked_txns.count(),
            "vault_entries": n_vault,
        }
    finally:
        spark.stop()

    print(f"[mask] done in {time.time() - started:.1f}s")
    return counts
