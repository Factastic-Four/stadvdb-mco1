"""The data contract: what the cleaned CSV must look like before we load it.

HARD rules stop the load. SOFT rules only warn. Every rule is one line in
CHECKS, so changing a rule's level means changing HARD to SOFT (or back).
"""

import psycopg

from mco1.etl.staging import EXAMPLE_COLUMNS, STAGING_TABLE

HARD = "HARD"
SOFT = "SOFT"
SHOW_VALUES = 5

ROWS = f"{STAGING_TABLE} t"
ALL_ROWS = "'(all rows)'"
# One offending row, shown as file:line then the values in CSV column order.
ROW_VALUES = " || ' | ' || ".join(f"COALESCE(t.{c}::text, '')" for c in EXAMPLE_COLUMNS)
EXAMPLE_ROW = f"min(t.src_file || ':' || t.src_line || '  ' || {ROW_VALUES})"
EXTRA_COLUMNS = [
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "congestion_surcharge",
    "cbd_congestion_fee",
]


def check(name, level, value, bad, source=ROWS, count="count(*)", example=EXAMPLE_ROW):
    """One rule. `bad` is true for an offending row; `value` is what we show."""
    shown = f"COALESCE(({value})::text, '(empty)')"
    return {
        "name": name,
        "level": level,
        "query": (
            f"SELECT {shown}, {count}, {example} FROM {source} WHERE {bad} "
            f"GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {SHOW_VALUES}"
        ),
    }


def in_dimension(column, value, dim_table, dim_key):
    """Every value must exist in the dimension. An empty value counts as bad."""
    exists = f"SELECT 1 FROM warehouse.{dim_table} d WHERE d.{dim_key} = {value}"
    return check(
        f"{column} exists in {dim_table}", HARD, value, f"NOT EXISTS ({exists})"
    )


def pickup_dropoff_in_dim_date(column):
    value = f"t.{column}::date"
    exists = f"SELECT 1 FROM warehouse.dim_date d WHERE d.full_date = {value}"
    return check(
        f"{column} date exists in dim_date", HARD, value, f"NOT EXISTS ({exists})"
    )


def every_pickup_month_present():
    month = "extract(month FROM x.pickup_datetime)"
    seen = f"SELECT 1 FROM {STAGING_TABLE} x WHERE {month} = m.v"
    return check(
        "all 12 pickup months present",
        HARD,
        "'month ' || m.v",
        f"NOT EXISTS ({seen})",
        source="generate_series(1, 12) AS m(v)",
        count="0",
        example="NULL",
    )


def soft(name, bad):
    return check(name, SOFT, ALL_ROWS, bad)


CHECKS = [
    in_dimension("VendorID", "t.vendorid", "dim_vendor", "vendor_key"),
    in_dimension("RatecodeID", "t.ratecodeid", "dim_rate_code", "rate_code_key"),
    in_dimension(
        "payment_type", "t.payment_type", "dim_payment_type", "payment_type_key"
    ),
    in_dimension("trip_type", "t.trip_type", "dim_trip_type", "trip_type_key"),
    in_dimension("taxi_type", "t.taxi_type", "dim_taxi_type", "taxi_type_key"),
    in_dimension("PULocationID", "t.pulocationid", "dim_location", "location_key"),
    in_dimension("DOLocationID", "t.dolocationid", "dim_location", "location_key"),
    pickup_dropoff_in_dim_date("pickup_datetime"),
    pickup_dropoff_in_dim_date("dropoff_datetime"),
    every_pickup_month_present(),
    check(
        "passenger_count is a whole number",
        HARD,
        "t.passenger_count",
        "t.passenger_count <> trunc(t.passenger_count)",
    ),
    soft("fare_amount < 0", "t.fare_amount < 0"),
    soft("total_amount <= 0", "t.total_amount <= 0"),
    soft("trip_distance > 100", "t.trip_distance > 100"),
    soft("dropoff before pickup", "t.dropoff_datetime < t.pickup_datetime"),
    soft("zero duration", "t.dropoff_datetime = t.pickup_datetime"),
    soft("negative extras", " OR ".join(f"t.{c} < 0" for c in EXTRA_COLUMNS)),
]


def find_offenders(conn: psycopg.Connection, rule: dict) -> list[tuple]:
    return conn.execute(rule["query"]).fetchall()


def print_offenders(rule: dict, offenders: list[tuple]) -> None:
    tag = "FAIL" if rule["level"] == HARD else "WARN"
    print(f"  {tag}  {rule['name']}")
    for value, rows, example in offenders:
        example_text = f"  e.g. {example}" if example else ""
        print(f"        value={value}  rows={rows:,}{example_text}")
    if len(offenders) == SHOW_VALUES:
        print(f"        (showing the {SHOW_VALUES} most common values)")


def run_checks(conn: psycopg.Connection) -> tuple[int, int]:
    """Run every rule on the staged rows. Returns (hard failures, soft warnings)."""
    print(f"  (example rows show: {' | '.join(EXAMPLE_COLUMNS)})")
    hard_failures = 0
    soft_warnings = 0
    for rule in CHECKS:
        offenders = find_offenders(conn, rule)
        if not offenders:
            continue
        print_offenders(rule, offenders)
        if rule["level"] == HARD:
            hard_failures += 1
        else:
            soft_warnings += 1
    return hard_failures, soft_warnings


def enforce_contract(conn: psycopg.Connection) -> int:
    """Raise if any HARD rule fails. Returns the number of SOFT warnings."""
    print("Checking the data contract...")
    hard_failures, soft_warnings = run_checks(conn)
    if hard_failures:
        raise ValueError(
            f"{hard_failures} HARD contract rule(s) failed. Nothing was loaded."
        )
    print(f"Contract OK ({soft_warnings} warning(s)).")
    return soft_warnings
