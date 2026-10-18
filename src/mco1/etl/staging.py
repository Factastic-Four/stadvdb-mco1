import csv
import re
from pathlib import Path
from typing import LiteralString, cast

import psycopg

STAGING_TABLE = "trips_csv"

# CSV column -> staging type. Numbers are NUMERIC so "1" and "1.0" both load and
# the loader never rounds anything; the warehouse insert casts them.
VALUE_TYPES = {
    "VendorID": "NUMERIC",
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
    "new_total_amount": "NUMERIC",
    "payment_type": "NUMERIC",
    "trip_type": "NUMERIC",
    "airport_fee": "NUMERIC",
}

# Green and yellow files differ in three ways: the timestamp column names, a
# column only one of them has, and the taxi_type_key (see seed.sql). The column a
# kind lacks is filled with its default (None = NULL, "-1" = "Not recorded").
KINDS = {
    "green": {
        "taxi_type": 2,
        "pickup": "lpep_pickup_datetime",
        "dropoff": "lpep_dropoff_datetime",
        "needs": "trip_type",
        "defaults": {"airport_fee": None},
    },
    "yellow": {
        "taxi_type": 1,
        "pickup": "tpep_pickup_datetime",
        "dropoff": "tpep_dropoff_datetime",
        "needs": "airport_fee",
        "defaults": {"trip_type": "-1"},
    },
}
ONE_KIND_ONLY = {"trip_type", "airport_fee"}
OPTIONAL = {"new_total_amount"}  # NULL when a file has no such column

STAGING_VALUES = list(VALUE_TYPES)
STAGING_COLUMNS = ["src_file", "src_line", "taxi_type", "pickup_datetime"] + [
    "dropoff_datetime"
]
STAGING_COLUMNS += [c.lower() for c in STAGING_VALUES]
EXAMPLE_COLUMNS = STAGING_COLUMNS[2:]  # what the contract prints for a bad row
CSV_NAME = {c.lower(): c for c in STAGING_VALUES}
COPY_ERROR_AT = re.compile(r"line (\d+), column (\w+)")

# Some files carry the dimension's name ("Credit card") instead of its code (1).
# These columns are translated back to codes on the way in, using the dimension
# tables themselves: column -> (table, key column, name column).
LABEL_DIMENSIONS = {
    "VendorID": ("dim_vendor", "vendor_key", "vendor_name"),
    "RatecodeID": ("dim_rate_code", "rate_code_key", "rate_code_name"),
    "payment_type": ("dim_payment_type", "payment_type_key", "payment_type_name"),
    "trip_type": ("dim_trip_type", "trip_type_key", "trip_type_name"),
}


def find_csv_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise ValueError(f"--csv {path} does not exist. Give a CSV file or a folder.")
    files = sorted(path.glob("*.csv"))
    if not files:
        raise ValueError(f"No .csv files found in {path}.")
    return files


def detect_kind(header: list[str], path: Path) -> str:
    kinds = [k for k, rule in KINDS.items() if rule["pickup"] in header]
    if len(kinds) != 1:
        raise ValueError(
            f"{path} has neither lpep_pickup_datetime (green) "
            "nor tpep_pickup_datetime (yellow)."
        )
    return kinds[0]


def required_columns(kind: str) -> list[str]:
    rule = KINDS[kind]
    shared = [c for c in VALUE_TYPES if c not in ONE_KIND_ONLY | OPTIONAL]
    return [rule["pickup"], rule["dropoff"], rule["needs"]] + shared


def read_header(path: Path) -> tuple[list[str], str]:
    """The header and the file's kind ("green" or "yellow")."""
    with path.open(newline="", encoding="utf-8-sig") as file:
        header = next(csv.reader(file), None)
    if header is None:
        raise ValueError(f"{path} is empty.")
    kind = detect_kind(header, path)
    missing = [c for c in required_columns(kind) if c not in header]
    if missing:
        raise ValueError(f"{path} is missing required columns: {', '.join(missing)}.")
    return header, kind


def create_staging_table(conn: psycopg.Connection) -> None:
    columns = ["src_file TEXT", "src_line INTEGER", "taxi_type SMALLINT"]
    columns += ["pickup_datetime TIMESTAMP", "dropoff_datetime TIMESTAMP"]
    columns += [f"{c.lower()} {t}" for c, t in VALUE_TYPES.items()]
    conn.execute(cast(LiteralString, f"DROP TABLE IF EXISTS pg_temp.{STAGING_TABLE}"))
    conn.execute(
        cast(
            LiteralString,
            f"CREATE TEMP TABLE {STAGING_TABLE} ({', '.join(columns)})",
        )
    )


def load_label_codes(conn: psycopg.Connection) -> dict[str, dict[str, str]]:
    """For each label column: dimension name -> code, read from the database."""
    codes = {}
    for column, (table, key, name) in LABEL_DIMENSIONS.items():
        rows = conn.execute(
            cast(LiteralString, f"SELECT {name}, {key} FROM warehouse.{table}")
        ).fetchall()
        codes[column] = {label: str(code) for label, code in rows}
    return codes


def cell_value(column: str, text: str, label_codes: dict[str, dict[str, str]]):
    """Empty becomes None; a known dimension name becomes its code."""
    return label_codes.get(column, {}).get(text, text) or None


def column_getter(header: list[str], kind: str, label_codes: dict):
    """A function row -> the staged cells (after src_file and src_line)."""
    rule = KINDS[kind]
    where = {c: header.index(c) for c in header}
    sources = [rule["pickup"], rule["dropoff"]] + STAGING_VALUES

    def cell(row: list[str], column: str):
        if column not in where:
            return rule["defaults"].get(column)
        return cell_value(column, row[where[column]], label_codes)

    return lambda row: [rule["taxi_type"]] + [cell(row, c) for c in sources]


def rows_for_copy(path: Path, header: list[str], kind: str, label_codes=None):
    """Yield (src_file, src_line, taxi_type, *columns); an empty field becomes None."""
    get_cells = column_getter(header, kind, label_codes or {})
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file)
        next(reader)
        for row in reader:
            if len(row) != len(header):
                raise ValueError(
                    f"{path.name}:{reader.line_num} has {len(row)} fields, "
                    f"the header has {len(header)}."
                )
            yield [path.name, reader.line_num] + get_cells(row)


def describe_copy_error(path: Path, error: psycopg.DataError) -> str:
    """Say which file line and CSV column Postgres could not read."""
    found = COPY_ERROR_AT.search(error.diag.context or "")
    if not found:
        return f"{path.name}: {error.diag.message_primary}."
    data_row, column = found.groups()
    file_line = int(data_row) + 1  # the header is line 1
    return (
        f"{path.name}:{file_line} column {CSV_NAME.get(column, column)}: "
        f"{error.diag.message_primary}."
    )


def copy_file(conn: psycopg.Connection, path: Path, label_codes) -> int:
    header, kind = read_header(path)
    columns = ", ".join(STAGING_COLUMNS)
    count = 0
    try:
        with conn.cursor().copy(
            cast(LiteralString, f"COPY {STAGING_TABLE} ({columns}) FROM STDIN")
        ) as copy:
            for values in rows_for_copy(path, header, kind, label_codes):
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
    label_codes = load_label_codes(conn)
    return {file.name: copy_file(conn, file, label_codes) for file in files}


# Trips dropped off after the last day of dim_date (a pickup on 2025-12-30 that ends
# on 2026-01-02) have no dim_date row to point at. The loader drops them before the
# contract runs and reports the count; every other bad dropoff still fails the load.
DELETE_DROPOFF_OUTSIDE_DIM_DATE = f"""
    DELETE FROM {STAGING_TABLE} t
    WHERE t.dropoff_datetime::date NOT BETWEEN
        (SELECT min(full_date) FROM warehouse.dim_date)
        AND (SELECT max(full_date) FROM warehouse.dim_date)
"""


def drop_dropoff_outside_dim_date(conn: psycopg.Connection) -> int:
    """Delete staged rows whose dropoff date is outside dim_date. Returns the count."""
    return conn.execute(DELETE_DROPOFF_OUTSIDE_DIM_DATE).rowcount
