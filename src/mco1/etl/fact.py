"""Move the staged rows into warehouse.fact_trip and report what landed."""

from pathlib import Path

import psycopg

from mco1.etl.staging import STAGING_TABLE

# Where the fact rows came from is kept as a comment on the table, so tests/bench.py
# can refuse to time fake data. The generator marks its file with a sidecar file.
SYNTHETIC_SUFFIX = ".synthetic"
SYNTHETIC_LABEL = "source: SYNTHETIC DATA"
REAL_LABEL = "source: real data"

# Source values are copied as they are. Only the derived columns are computed.
# A dropoff before the pickup gets a NULL duration; the dates stay untouched.
INSERT_FACTS = f"""
    INSERT INTO warehouse.fact_trip (
        pickup_date_key, pickup_hour_key, dropoff_date_key, dropoff_hour_key,
        pickup_location_key, dropoff_location_key, vendor_key, rate_code_key,
        payment_type_key, trip_type_key, taxi_type_key, passenger_count, trip_distance,
        trip_duration_seconds, fare_amount, extra, mta_tax, tip_amount,
        tolls_amount, improvement_surcharge, congestion_surcharge,
        cbd_congestion_fee, airport_fee, total_amount, new_total_amount)
    SELECT
        to_char(pickup_datetime, 'YYYYMMDD')::INTEGER,
        EXTRACT(HOUR FROM pickup_datetime)::SMALLINT,
        to_char(dropoff_datetime, 'YYYYMMDD')::INTEGER,
        EXTRACT(HOUR FROM dropoff_datetime)::SMALLINT,
        pulocationid, dolocationid, vendorid, ratecodeid,
        payment_type, trip_type, taxi_type, passenger_count, trip_distance,
        CASE WHEN dropoff_datetime >= pickup_datetime
             THEN EXTRACT(EPOCH FROM dropoff_datetime - pickup_datetime)
        END::INTEGER,
        fare_amount, extra, mta_tax, tip_amount, tolls_amount,
        improvement_surcharge, congestion_surcharge, cbd_congestion_fee,
        airport_fee, total_amount, new_total_amount
    FROM {STAGING_TABLE}
    ORDER BY src_file, src_line
"""

# Checking 11 foreign keys on every inserted row is what made a 20 million row load
# slow (and, queued in memory, got the database killed in a 2 GB Docker VM). So the
# keys are dropped inside the load's transaction and added back after the insert,
# where Postgres checks each one with a single join. The data contract already
# proved every key exists, and a failed load still rolls everything back.
FOREIGN_KEYS = """
    SELECT conname, pg_get_constraintdef(oid)
    FROM pg_constraint
    WHERE conrelid = 'warehouse.fact_trip'::regclass AND contype = 'f'
    ORDER BY conname
"""
BULK_SETTINGS = ["SET LOCAL synchronous_commit = off", "SET LOCAL work_mem = '256MB'"]

MONTH_COUNTS = """
    SELECT d.month, count(*)
    FROM warehouse.fact_trip f
    JOIN warehouse.dim_date d ON d.date_key = f.pickup_date_key
    GROUP BY d.month ORDER BY d.month
"""
PICKUP_RANGE = """
    SELECT min(d.full_date), max(d.full_date)
    FROM warehouse.fact_trip f
    JOIN warehouse.dim_date d ON d.date_key = f.pickup_date_key
"""


def is_synthetic(files: list[Path]) -> bool:
    return any(Path(f"{file}{SYNTHETIC_SUFFIX}").exists() for file in files)


def drop_foreign_keys(conn: psycopg.Connection) -> list[tuple[str, str]]:
    keys = conn.execute(FOREIGN_KEYS).fetchall()
    for name, _ in keys:
        conn.execute(f"ALTER TABLE warehouse.fact_trip DROP CONSTRAINT {name}")
    return keys


def restore_foreign_keys(conn: psycopg.Connection, keys: list[tuple[str, str]]) -> None:
    """Re-adding validates every row, so a bad key still fails the load."""
    for name, definition in keys:
        conn.execute(
            f"ALTER TABLE warehouse.fact_trip ADD CONSTRAINT {name} {definition}"
        )


def replace_facts(conn: psycopg.Connection, csv_rows: int, synthetic: bool) -> int:
    """Empty fact_trip and reload it in one transaction. Returns the new row count."""
    for setting in BULK_SETTINGS:
        conn.execute(setting)
    conn.execute("TRUNCATE warehouse.fact_trip RESTART IDENTITY")
    keys = drop_foreign_keys(conn)
    conn.execute(INSERT_FACTS)
    loaded = conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()[0]
    if loaded != csv_rows:
        conn.rollback()
        raise ValueError(
            f"fact_trip got {loaded:,} rows but the CSV has {csv_rows:,}. Rolled back."
        )
    restore_foreign_keys(conn, keys)
    label = SYNTHETIC_LABEL if synthetic else REAL_LABEL
    conn.execute(f"COMMENT ON TABLE warehouse.fact_trip IS '{label}'")
    conn.commit()
    conn.execute("ANALYZE warehouse.fact_trip")  # fresh stats for the benchmarks
    conn.commit()
    return loaded


def print_summary(
    conn: psycopg.Connection,
    csv_rows: int,
    loaded: int,
    synthetic: bool,
    dropped: int = 0,
) -> None:
    if synthetic:
        print("*** SYNTHETIC DATA: do not benchmark or report numbers from this. ***")
    print(f"dropped at load: {dropped:,} rows, dropoff outside dim_date")
    print(f"Rows in CSV = rows in fact_trip: {csv_rows:,} = {loaded:,}")
    print("No foreign key errors (all foreign keys were re-checked after the insert).")
    print("Pickups per month:")
    for month, count in conn.execute(MONTH_COUNTS).fetchall():
        print(f"  {month:>2}  {count:>9,}")
    first, last = conn.execute(PICKUP_RANGE).fetchone()
    print(f"Pickup dates: {first} to {last}")
