"""Unified CLI: `synthbank generate | mask | subset | status`."""
from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

app = typer.Typer(no_args_is_help=True, add_completion=False, help="synthbank — synthetic banking data CLI")
console = Console()


@app.command()
def generate(
    customers: int = typer.Option(1000, "--customers", "-c", help="Number of customers"),
    merchants: int = typer.Option(200, "--merchants", "-m", help="Number of merchants"),
    months: int = typer.Option(6, "--months", help="Months of transaction history"),
    seed: int = typer.Option(42, "--seed", "-s", help="RNG seed (deterministic dataset)"),
    reset: bool = typer.Option(True, "--reset/--no-reset", help="TRUNCATE source.* first"),
) -> None:
    """Generate synthetic banking data into the source schema."""
    from synthbank.generator.runner import run

    counts = run(
        n_customers=customers,
        n_merchants=merchants,
        months=months,
        seed=seed,
        reset=reset,
    )
    _print_counts("generated", counts)


@app.command()
def mask(
    spark_master: str = typer.Option("local[*]", "--master", help="Spark master URL"),
) -> None:
    """Run the PySpark masking pipeline: source.* → masked.*"""
    from synthbank.masking.pipeline import run_masking

    counts = run_masking(spark_master=spark_master)
    _print_counts("masked", counts)


@app.command()
def subset(
    pct: float = typer.Option(1.0, "--pct", help="Percent of customers to include"),
    seed: int = typer.Option(42, "--seed", "-s", help="Sampling seed"),
    out: Path = typer.Option(Path("output/subset"), "--out", "-o", help="Output dir (Parquet)"),
    source_schema: str = typer.Option("masked", "--from", help="Schema to subset from"),
) -> None:
    """Pull a referentially-intact subset of customers and write to Parquet."""
    from synthbank.subsetting.sampler import subset_to_parquet

    counts = subset_to_parquet(pct=pct, seed=seed, out_dir=out, source_schema=source_schema)
    _print_counts(f"subset ({pct}% from {source_schema})", counts)


@app.command()
def status() -> None:
    """Show row counts for source.* and masked.* tables."""
    from sqlalchemy import text

    from synthbank.db import get_engine

    tables = ["customers", "merchants", "accounts", "cards", "transactions"]
    with get_engine().connect() as conn:
        table = Table(title="synthbank — row counts")
        table.add_column("table", style="cyan")
        table.add_column("source", justify="right", style="yellow")
        table.add_column("masked", justify="right", style="green")
        for t in tables:
            src = conn.execute(text(f"SELECT count(*) FROM source.{t}")).scalar() or 0
            msk = conn.execute(text(f"SELECT count(*) FROM masked.{t}")).scalar() or 0
            table.add_row(t, f"{src:,}", f"{msk:,}")
    console.print(table)


def _print_counts(label: str, counts: dict[str, int]) -> None:
    table = Table(title=label)
    table.add_column("table", style="cyan")
    table.add_column("rows", justify="right", style="green")
    for k, v in counts.items():
        table.add_row(k, f"{v:,}")
    console.print(table)


if __name__ == "__main__":
    app()
