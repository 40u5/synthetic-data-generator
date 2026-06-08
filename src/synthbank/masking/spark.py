"""SparkSession factory + JDBC helpers.

Spark 3.5 on Java 17/21 needs JPMS open-module flags. We set them via
``spark.driver.extraJavaOptions`` AND via the ``JAVA_TOOL_OPTIONS`` env var
as a belt-and-suspenders measure (some flag-passing paths differ by OS).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from urllib.request import urlretrieve

from pyspark.sql import SparkSession

from synthbank.config import get_settings

# Spark 3.5 ships with Hadoop 3.3.6 client libs.
_HADOOP_VERSION = "3.3.6"
_WINUTILS_BASE = f"https://github.com/cdarlint/winutils/raw/master/hadoop-{_HADOOP_VERSION}/bin"


def _ensure_hadoop_winutils() -> None:
    """On Windows, Spark requires winutils.exe + hadoop.dll on disk + HADOOP_HOME set.

    We cache them under ``~/.synthbank/hadoop`` on first run and wire the env
    vars. This makes the project portable to a fresh Windows machine with no
    manual PATH surgery.
    """
    if os.name != "nt":
        return
    existing = os.environ.get("HADOOP_HOME")
    if existing and (Path(existing) / "bin" / "winutils.exe").exists():
        return
    cache_home = Path.home() / ".synthbank" / "hadoop"
    bin_dir = cache_home / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    winutils = bin_dir / "winutils.exe"
    hadoop_dll = bin_dir / "hadoop.dll"
    if not winutils.exists():
        print(f"[spark] downloading winutils.exe → {winutils}", file=sys.stderr)
        urlretrieve(f"{_WINUTILS_BASE}/winutils.exe", winutils)
    if not hadoop_dll.exists():
        print(f"[spark] downloading hadoop.dll → {hadoop_dll}", file=sys.stderr)
        urlretrieve(f"{_WINUTILS_BASE}/hadoop.dll", hadoop_dll)
    os.environ["HADOOP_HOME"] = str(cache_home)
    os.environ["PATH"] = f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"

_OPEN_MODULES = [
    "java.base/java.lang",
    "java.base/java.lang.invoke",
    "java.base/java.lang.reflect",
    "java.base/java.io",
    "java.base/java.net",
    "java.base/java.nio",
    "java.base/java.util",
    "java.base/java.util.concurrent",
    "java.base/java.util.concurrent.atomic",
    "java.base/sun.nio.ch",
    "java.base/sun.nio.cs",
    "java.base/sun.security.action",
    "java.base/sun.util.calendar",
    "java.base/sun.security.util",
    "java.security.jgss/sun.security.krb5",
]


def _java_opts() -> str:
    return " ".join(f"--add-opens={m}=ALL-UNNAMED" for m in _OPEN_MODULES)


def _ensure_java_tool_options() -> None:
    """Prepend our --add-opens flags to JAVA_TOOL_OPTIONS if not already present."""
    cur = os.environ.get("JAVA_TOOL_OPTIONS", "")
    want = _java_opts()
    if "java.base/sun.nio.ch" in cur:
        return
    os.environ["JAVA_TOOL_OPTIONS"] = (want + " " + cur).strip()


def _ensure_python_env() -> None:
    """Pin PYSPARK_PYTHON / PYSPARK_DRIVER_PYTHON to the current interpreter.

    Without this, Spark workers default to whatever ``python`` resolves to on
    PATH, which may be a different minor version than the driver and raises
    ``PYTHON_VERSION_MISMATCH``.
    """
    os.environ.setdefault("PYSPARK_PYTHON", sys.executable)
    os.environ.setdefault("PYSPARK_DRIVER_PYTHON", sys.executable)


def build_spark(app_name: str = "synthbank-masker", master: str = "local[*]") -> SparkSession:
    _ensure_hadoop_winutils()
    _ensure_python_env()
    _ensure_java_tool_options()
    opts = _java_opts()
    builder = (
        SparkSession.builder.appName(app_name)
        .master(master)
        # PostgreSQL JDBC driver (downloaded by Ivy on first run)
        .config("spark.jars.packages", "org.postgresql:postgresql:42.7.4")
        .config("spark.driver.extraJavaOptions", opts)
        .config("spark.executor.extraJavaOptions", opts)
        .config("spark.sql.session.timeZone", "UTC")
        # Surface Python worker tracebacks on crash instead of "EOFException".
        .config("spark.python.worker.faulthandler.enabled", "true")
        # Keep the noise down for a portfolio demo.
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.log.level", "WARN")
    )
    spark = builder.getOrCreate()
    spark.sparkContext.setLogLevel("WARN")
    return spark


# ----- JDBC convenience helpers ---------------------------------------------

def _jdbc_opts() -> dict[str, str]:
    s = get_settings()
    return {
        "url": s.jdbc_url,
        "user": s.postgres_user,
        "password": s.postgres_password,
        "driver": "org.postgresql.Driver",
    }


def read_table(spark: SparkSession, table: str):
    """Read a fully-qualified table (e.g. 'source.customers') into a DataFrame."""
    reader = spark.read.format("jdbc").option("dbtable", table)
    for k, v in _jdbc_opts().items():
        reader = reader.option(k, v)
    return reader.load()


def write_table(df, table: str) -> None:
    """Truncate + insert a Spark DataFrame to a fully-qualified table."""
    writer = df.write.format("jdbc").option("dbtable", table).option("truncate", "true")
    for k, v in _jdbc_opts().items():
        writer = writer.option(k, v)
    writer.mode("overwrite").save()
