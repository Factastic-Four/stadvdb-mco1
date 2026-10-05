import csv
import re
from pathlib import Path

import psycopg

STAGING_TABLE = "trips_csv"

# CSV column -> staging type. Numbers are NUMERIC so "1" and "1.0" both load and
# the loader never rounds anything; the warehouse insert casts them.
COLUMN_TYPES = {
    "VendorID": "NUMERIC",
    "lpep_pickup_datetime": "TIMESTAMP",
    "lpep_dropoff_datetime": "TIMESTAMP",
    "RatecodeID": "NUMERIC",
    "PULocationID": "NUMERIC",
    "DOLocationID": "NUMERIC",
    "passenger_count": "NUMERIC",
    "trip_distance": "NUMERIC",
    "fare_amount": "NUMERIC",
    "extra": "NUMERIC",
    "mta_tax": "NUMERIC",
    "tip_amount": "NUMERIC",
    "tolls_amount": "NUMERIC",
    "improvement_surcharge": "NUMERIC",
    "congestion_surcharge": "NUMERIC",
    "cbd_congestion_fee": "NUMERIC",
    "total_amount": "NUMERIC",
    "payment_type": "NUMERIC",
    "trip_type": "NUMERIC",
}
REQUIRED_COLUMNS = list(COLUMN_TYPES)
CSV_NAME = {column.lower(): column for column in REQUIRED_COLUMNS}
COPY_ERROR_AT = re.compile(r"line (\d+), column (\w+)")
STAGING_COLUMNS = ["src_file", "src_line"] + [c.lower() for c in REQUIRED_COLUMNS]


def find_csv_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise ValueError(f"--csv {path} does not exist. Give a CSV file or a folder.")
    files = sorted(path.glob("*.csv"))
    if not files:
        raise ValueError(f"No .csv files found in {path}.")
    return files


def read_header(path: Path) -> list[str]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        header = next(csv.reader(file), None)
    if header is None:
        raise ValueError(f"{path} is empty.")
    missing = [c for c in REQUIRED_COLUMNS if c not in header]
    if missing:
        raise ValueError(f"{path} is missing required columns: {', '.join(missing)}.")
    return header


def create_staging_table(conn: psycopg.Connection) -> None:
    columns = ["src_file TEXT", "src_line INTEGER"]
    columns += [f"{c.lower()} {t}" for c, t in COLUMN_TYPES.items()]
    conn.execute(f"DROP TABLE IF EXISTS pg_temp.{STAGING_TABLE}")
    conn.execute(f"CREATE TEMP TABLE {STAGING_TABLE} ({', '.join(columns)})")


def rows_for_copy(path: Path, header: list[str]):
    """Yield (src_file, src_line, *wanted columns); an empty field becomes None."""
    positions = [header.index(c) for c in REQUIRED_COLUMNS]
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        next(reader)
        for row in reader:
            if len(row) != len(header):
                raise ValueError(
                    f"{path.name}:{reader.line_num} has {len(row)} fields, "
                    f"the header has {len(header)}."
                )
            yield [path.name, reader.line_num] + [row[i] or None for i in positions]


def describe_copy_error(path: Path, error: psycopg.DataError) -> str:
    """Say which file line and CSV column Postgres could not read."""
    found = COPY_ERROR_AT.search(error.diag.context or "")
    if not found:
        return f"{path.name}: {error.diag.message_primary}."
    data_row, column = found.groups()
    file_line = int(data_row) + 1  # the header is line 1
    return (
        f"{path.name}:{file_line} column {CSV_NAME[column]}: "
        f"{error.diag.message_primary}."
    )


def copy_file(conn: psycopg.Connection, path: Path) -> int:
    header = read_header(path)
    columns = ", ".join(STAGING_COLUMNS)
    count = 0
    try:
        with conn.cursor().copy(f"COPY {STAGING_TABLE} ({columns}) FROM STDIN") as copy:
            for values in rows_for_copy(path, header):
                copy.write_row(values)
                count += 1
    except psycopg.DataError as error:
        raise ValueError(describe_copy_error(path, error)) from error
    return count


def stage_csv(conn: psycopg.Connection, csv_path: Path) -> dict[str, int]:
    """Copy every file into a temporary staging table. Returns rows per file."""
    files = find_csv_files(csv_path)
    for file in files:
        read_header(file)  # fail on a bad header before copying anything
    create_staging_table(conn)
    return {file.name: copy_file(conn, file) for file in files}
