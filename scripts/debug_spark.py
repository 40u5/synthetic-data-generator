"""Isolate which UDF crashes the Spark worker."""
from __future__ import annotations

import sys

from pyspark.sql import functions as F
from pyspark.sql.types import StringType

from synthbank.masking.spark import build_spark, read_table


def step(label: str, fn) -> None:
    print(f"\n=== {label} ===", flush=True)
    try:
        fn()
        print(f"  OK", flush=True)
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL: {type(e).__name__}: {e}", flush=True)
        sys.exit(1)


spark = build_spark()
try:
    df = read_table(spark, "source.customers")
    step("count", lambda: print("  rows =", df.count()))
    step("show", lambda: df.select("customer_id", "first_name", "sin").show(3, truncate=False))

    upper_udf = F.udf(lambda s: s.upper() if s else s, StringType())
    step(
        "trivial_udf",
        lambda: df.withColumn("fu", upper_udf(F.col("first_name"))).select("fu").show(3),
    )

    # Test FPE-style UDF (no Faker)
    from synthbank.masking.fpe import DigitFPE
    fpe = DigitFPE(b"A" * 32, rounds=10)
    fpe_udf = F.udf(lambda s: fpe.encrypt(s) if s and s.isdigit() else s, StringType())
    step(
        "fpe_udf_on_sin",
        lambda: df.withColumn("sin_fpe", fpe_udf(F.col("sin"))).select("sin", "sin_fpe").show(3),
    )

    # Test tokenization (HMAC only)
    from synthbank.masking.tokenization import sin_token
    tok_udf = F.udf(lambda s: sin_token(s, b"secret" * 8), StringType())
    step(
        "sin_token_udf",
        lambda: df.withColumn("sin_tok", tok_udf(F.col("sin"))).select("sin", "sin_tok").show(3),
    )

    # Test identity (Faker) UDF
    from synthbank.masking.identity import deterministic_name
    name_udf = F.udf(lambda cid: deterministic_name(int(cid), b"secret" * 8)[0], StringType())
    step(
        "faker_name_udf",
        lambda: df.withColumn("fn", name_udf(F.col("customer_id"))).select("first_name", "fn").show(3),
    )

    print("\n=== ALL UDF SMOKE TESTS PASSED ===", flush=True)
finally:
    spark.stop()
