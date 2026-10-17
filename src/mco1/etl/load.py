import argparse
import sys
import time
from pathlib import Path

from mco1 import console
from mco1.etl.contract import enforce_contract
from mco1.etl.database import connect_when_ready, database_url
from mco1.etl.fact import is_synthetic, print_summary, replace_facts
from mco1.etl.schema import ensure_schema, load_dimensions
from mco1.etl.staging import (
    drop_dropoff_outside_dim_date,
    find_csv_files,
    stage_csv,
)

DEFAULT_CSV = "data/clean"
DESCRIPTION = "Load the cleaned CSVs into the warehouse."


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument(
        "--csv",
        default=DEFAULT_CSV,
        type=Path,
        help=f"one CSV file or a folder of CSVs (default: {DEFAULT_CSV})",
    )
    parser.add_argument(
        "--database-url", help="default: DATABASE_URL from the environment"
    )
    return parser.parse_args(argv)


def run(csv_path: Path, url: str | None = None) -> None:
    started = time.perf_counter()
    with console.task("Connecting to Postgres"):
        conn = connect_when_ready(url or database_url())
    with console.task("Preparing the schema and dimensions"):
        ensure_schema(conn)
        load_dimensions(conn)
    with console.task("Staging the CSV rows"):
        rows_per_file = stage_csv(conn, csv_path)
    for name, rows in rows_per_file.items():
        console.detail(f"{name}: {rows:,} rows")
    dropped = drop_dropoff_outside_dim_date(conn)
    csv_rows = sum(rows_per_file.values()) - dropped
    with console.task("Checking the data contract"):
        warnings = enforce_contract(conn)
    if warnings:
        console.warning(f"{warnings} soft contract warning(s)")
    synthetic = is_synthetic(find_csv_files(csv_path))
    with console.task("Loading fact_trip"):
        loaded = replace_facts(conn, csv_rows, synthetic)
    print_summary(conn, loaded, synthetic, dropped)
    seconds = time.perf_counter() - started
    conn.close()
    console.detail(f"{loaded / seconds:,.0f} rows/s")


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    return console.run_cli(
        "MCO1 load",
        str(arguments.csv),
        lambda: run(arguments.csv, arguments.database_url),
        "Warehouse loaded",
    )


if __name__ == "__main__":
    sys.exit(main())
