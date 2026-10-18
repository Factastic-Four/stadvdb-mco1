"""Read-only PASS/FAIL checks on the loaded warehouse (the real data, not a sample).

    uv run python tests/sanity_real_data.py

Every check is a query that counts offending rows, so PASS means 0. It writes
nothing.

FAIL checks are structural (orphan keys, empty table, ...) and things the E and T
cleaning in scripts/etl/transform_data.py guarantees (for example: no NULL
passenger_count, yellow fares above 0). They make the exit code 1: a FAIL means the
warehouse no longer matches what that cleaning produces. WARN checks are data
oddities the cleaning lets through (for example zero distances): they print a
count and one example row but never change the exit code.
"""

import argparse
import os
import sys
from typing import Any, LiteralString, cast

import psycopg
from dotenv import load_dotenv

from mco1.etl.fact import SYNTHETIC_LABEL

FACT = "warehouse.fact_trip"
DIMENSION_JOINS = [  # (fact column, dimension table, dimension key)
    ("pickup_date_key", "dim_date", "date_key"),
    ("dropoff_date_key", "dim_date", "date_key"),
    ("pickup_hour_key", "dim_hour", "hour_key"),
    ("dropoff_hour_key", "dim_hour", "hour_key"),
    ("pickup_location_key", "dim_location", "location_key"),
    ("dropoff_location_key", "dim_location", "location_key"),
    ("vendor_key", "dim_vendor", "vendor_key"),
    ("rate_code_key", "dim_rate_code", "rate_code_key"),
    ("payment_type_key", "dim_payment_type", "payment_type_key"),
    ("trip_type_key", "dim_trip_type", "trip_type_key"),
]
EXTRAS = [
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "congestion_surcharge",
    "cbd_congestion_fee",
]
YELLOW = "taxi_type_key = 1"
GREEN = "taxi_type_key = 2"
FAIL = "FAIL"
WARN = "WARN"


def count_where(condition: str) -> str:
    return f"SELECT count(*) FROM {FACT} WHERE {condition}"


def example_where(condition: str) -> str:
    row = "jsonb_strip_nulls(to_jsonb(f))::text"
    return f"SELECT {row} FROM {FACT} f WHERE {condition} ORDER BY trip_key LIMIT 1"


def must_be_zero(name: str, query: str) -> tuple:
    return (name, FAIL, query, None)


def warn_when(name: str, condition: str) -> tuple:
    return (name, WARN, count_where(condition), example_where(condition))


def orphans(column: str, table: str, key: str) -> str:
    in_dimension = f"SELECT 1 FROM warehouse.{table} d WHERE d.{key} = f.{column}"
    return f"SELECT count(*) FROM {FACT} f WHERE NOT EXISTS ({in_dimension})"


# (name, level, query returning the number of offending rows, example query).
# PASS when the count is 0.
CHECKS = [
    must_be_zero("fact_trip has rows", f"SELECT (count(*) = 0)::int FROM {FACT}"),
    must_be_zero(
        "not loaded from synthetic data",
        f"SELECT coalesce(obj_description('{FACT}'::regclass, 'pg_class')"
        f" = '{SYNTHETIC_LABEL}', false)::int",
    ),
    *[
        must_be_zero(f"no orphan {column}", orphans(column, table, key))
        for column, table, key in DIMENSION_JOINS
    ],
    must_be_zero(
        "all 12 pickup months present",
        f"SELECT 12 - count(DISTINCT d.month) FROM {FACT} f "
        "JOIN warehouse.dim_date d ON d.date_key = f.pickup_date_key",
    ),
    must_be_zero(
        "pickups all inside 2025",
        count_where("pickup_date_key NOT BETWEEN 20250101 AND 20251231"),
    ),
    must_be_zero(
        "every used location has a zone name",
        f"SELECT count(*) FROM {FACT} f JOIN warehouse.dim_location l "
        "ON l.location_key IN (f.pickup_location_key, f.dropoff_location_key) "
        "WHERE l.location_key <> -1 AND coalesce(l.zone, '') = ''",
    ),
    must_be_zero("no trip with total_amount NULL", count_where("total_amount IS NULL")),
    # What the E and T cleaning guarantees (see clean_green / clean_yellow).
    must_be_zero("no NULL passenger_count", count_where("passenger_count IS NULL")),
    must_be_zero("green: passenger_count above 0", count_where(f"{GREEN} AND passenger_count <= 0")),
    must_be_zero("total_amount above 0", count_where("total_amount <= 0")),
    must_be_zero(
        "no NULL congestion_surcharge", count_where("congestion_surcharge IS NULL")
    ),
    must_be_zero(
        "no NULL cbd_congestion_fee", count_where("cbd_congestion_fee IS NULL")
    ),
    must_be_zero("no missing rate code (-1)", count_where("rate_code_key = -1")),
    must_be_zero(
        "yellow: fare_amount above 0",
        count_where(f"{YELLOW} AND (fare_amount IS NULL OR fare_amount <= 0)"),
    ),
    must_be_zero("yellow: extra above 0", count_where(f"{YELLOW} AND extra <= 0")),
    must_be_zero(
        "yellow: dropoff after pickup",
        count_where(
            f"{YELLOW} AND (trip_duration_seconds IS NULL OR trip_duration_seconds <= 0)"
        ),
    ),
    must_be_zero(
        "yellow: airport_fee filled", count_where(f"{YELLOW} AND airport_fee IS NULL")
    ),
    # The soft data rules: the loader only warns about them, so we only warn too.
    warn_when("negative fare_amount", "fare_amount < 0"),
    warn_when("zero fare_amount", "fare_amount = 0"),
    warn_when("zero trip_distance (reports must filter these)", "trip_distance = 0"),
    warn_when("trip_distance over 100 miles", "trip_distance > 100"),
    warn_when("dropoff before pickup (duration NULL)", "trip_duration_seconds IS NULL"),
    warn_when("zero-duration trip", "trip_duration_seconds = 0"),
    warn_when("negative extras or fees", " OR ".join(f"{c} < 0" for c in EXTRAS)),
]

INFO_QUERIES = [
    ("rows", f"SELECT count(*) FROM {FACT}"),
    ("NULL passenger_count", count_where("passenger_count IS NULL")),
    ("NULL fare_amount", count_where("fare_amount IS NULL")),
    ("NULL trip_distance", count_where("trip_distance IS NULL")),
    ("pickup in 'Not recorded' zone", count_where("pickup_location_key = -1")),
]
TOP_ZONES = (
    f"SELECT l.zone, count(*) FROM {FACT} f JOIN warehouse.dim_location l "
    "ON l.location_key = f.pickup_location_key GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT 5"
)


def scalar(conn: psycopg.Connection, query: str) -> Any:
    row = conn.execute(cast(LiteralString, query)).fetchone()
    assert row is not None
    return row[0]


def run_checks(conn: psycopg.Connection) -> tuple[int, int]:
    """Print PASS/FAIL/WARN per check. Returns (failures, warnings)."""
    failures = 0
    warnings = 0
    for name, level, query, example_query in CHECKS:
        offenders = scalar(conn, query)
        if offenders == 0:
            print(f"  {'PASS':<18} {name}")
            continue
        print(f"  {f'{level} ({offenders:,} rows)':<18} {name}")
        failures += level == FAIL
        warnings += level == WARN
        if example_query:
            print(f"      e.g. {scalar(conn, example_query)}")
    return failures, warnings


def print_overview(conn: psycopg.Connection) -> None:
    print("For your eyes:")
    for name, query in INFO_QUERIES:
        print(f"  {name}: {scalar(conn, query):,}")
    print("  top pickup zones:")
    for zone, trips in conn.execute(TOP_ZONES).fetchall():
        print(f"    {zone}: {trips:,}")


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = argparse.ArgumentParser(description=(__doc__ or "").strip().splitlines()[0])
    parser.add_argument("--database-url", default=os.getenv("DATABASE_URL"))
    arguments = parser.parse_args(argv)
    if not arguments.database_url:
        print("ERROR: DATABASE_URL is not set.", file=sys.stderr)
        return 1
    with psycopg.connect(arguments.database_url) as conn:
        conn.read_only = True
        failures, warnings = run_checks(conn)
        print_overview(conn)
    verdict = "FAILED" if failures else "ALL PASSED"
    print(f"{verdict}: {failures} check(s) failed, {warnings} warning(s).")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
