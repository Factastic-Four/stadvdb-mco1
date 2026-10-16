"""Load the cleaned Green CSV into the warehouse.

uv run python -m mco1.etl.load --csv data/clean
"""

import argparse
import sys
import time
from pathlib import Path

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


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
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
    conn = connect_when_ready(url or database_url())
    print(ensure_schema(conn))
    print(f"Dimensions ready ({load_dimensions(conn)} zones).")
    rows_per_file = stage_csv(conn, csv_path)
    staged_rows = sum(rows_per_file.values())
    print(f"Staged {staged_rows:,} rows from {len(rows_per_file)} file(s).")
    dropped = drop_dropoff_outside_dim_date(conn)
    csv_rows = staged_rows - dropped
    enforce_contract(conn)
    synthetic = is_synthetic(find_csv_files(csv_path))
    loaded = replace_facts(conn, csv_rows, synthetic)
    print_summary(conn, csv_rows, loaded, synthetic, dropped)
    seconds = time.perf_counter() - started
    conn.close()
    print(f"Done in {seconds:.1f}s ({loaded / seconds:,.0f} rows/s).")


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        run(arguments.csv, arguments.database_url)
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
