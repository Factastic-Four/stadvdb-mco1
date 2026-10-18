from pathlib import Path
from typing import LiteralString, cast

import psycopg

from mco1 import console
from mco1.etl.staging import STAGING_TABLE

SYNTHETIC_SUFFIX = ".synthetic"
SYNTHETIC_LABEL = "source: SYNTHETIC DATA"
REAL_LABEL = "source: real data"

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

FOREIGN_KEYS = """
    SELECT conname, pg_get_constraintdef(oid)
    FROM pg_constraint
    WHERE conrelid = 'warehouse.fact_trip'::regclass AND contype = 'f'
    ORDER BY conname
"""
BULK_SETTINGS = ["SET LOCAL synchronous_commit = off", "SET LOCAL work_mem = '256MB'"]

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
        conn.execute(
            cast(
                LiteralString,
                f"ALTER TABLE warehouse.fact_trip DROP CONSTRAINT {name}",
            )
        )
    return keys


def restore_foreign_keys(conn: psycopg.Connection, keys: list[tuple[str, str]]) -> None:
    for name, definition in keys:
        conn.execute(
            cast(
                LiteralString,
                f"ALTER TABLE warehouse.fact_trip ADD CONSTRAINT {name} {definition}",
            )
        )


def replace_facts(conn: psycopg.Connection, csv_rows: int, synthetic: bool) -> int:
    for setting in BULK_SETTINGS:
        conn.execute(cast(LiteralString, setting))
    conn.execute("TRUNCATE warehouse.fact_trip RESTART IDENTITY")
    keys = drop_foreign_keys(conn)
    conn.execute(cast(LiteralString, INSERT_FACTS))
    row = conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()
    loaded = row[0] if row else 0
    if loaded != csv_rows:
        conn.rollback()
        raise ValueError(
            f"fact_trip got {loaded:,} rows but the CSV has {csv_rows:,}. Rolled back."
        )
    restore_foreign_keys(conn, keys)
    label = SYNTHETIC_LABEL if synthetic else REAL_LABEL
    conn.execute(f"COMMENT ON TABLE warehouse.fact_trip IS '{label}'")
    conn.commit()
    conn.execute("ANALYZE warehouse.fact_trip")
    conn.commit()
    return loaded


def print_summary(
    conn: psycopg.Connection, loaded: int, synthetic: bool, dropped: int
) -> None:
    if synthetic:
        console.warning("SYNTHETIC DATA: do not benchmark or report numbers from this")
    if dropped:
        console.detail(f"dropped {dropped:,} rows with a dropoff outside dim_date")
    first, last = conn.execute(PICKUP_RANGE).fetchone() or (None, None)
    console.detail(f"{loaded:,} rows loaded, pickups {first} to {last}")
