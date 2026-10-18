"""The one-command load: tiny CSVs in, warehouse rows out, bad data rejected."""

from typing import LiteralString, cast

import make_synthetic_csv
import psycopg
import pytest
from psycopg.rows import DictRow, dict_row
from tiny_csv import tiny_rows, trip, write_csv

from mco1.etl import load
from mco1.etl.fact import SYNTHETIC_LABEL

TINY_ROWS = 20


def run_load(url, path) -> int:
    return load.main(["--csv", str(path), "--database-url", url])


def query(url: str, sql: str) -> list[tuple]:
    with psycopg.connect(url) as conn:
        return conn.execute(cast(LiteralString, sql)).fetchall()


def fact_count(url: str) -> int:
    return query(url, "SELECT count(*) FROM warehouse.fact_trip")[0][0]


def trip_at(url: str, row_number: int) -> dict:
    """The fact row for CSV data row N (trip_key follows file order)."""
    sql = f"SELECT * FROM warehouse.fact_trip WHERE trip_key = {row_number}"
    with psycopg.Connection[DictRow].connect(url, row_factory=dict_row) as conn:
        row = conn.execute(cast(LiteralString, sql)).fetchone()
        assert row is not None
        return row


# ---------------------------------------------------------------- good loads


def test_given_tiny_csv_when_loading_then_every_row_lands(etl_database, tmp_path):
    path = write_csv(tmp_path / "green_taxi.csv", tiny_rows())

    assert run_load(etl_database, path) == 0

    assert fact_count(etl_database) == TINY_ROWS


def test_given_normal_trip_when_loading_then_derived_keys_are_right(
    etl_database, tmp_path
):
    path = write_csv(tmp_path / "green_taxi.csv", [trip(m, 1) for m in range(1, 13)])
    run_load(etl_database, path)

    first = trip_at(etl_database, 3)  # March 1st, 10:00 to 10:15

    assert first["pickup_date_key"] == 20250301
    assert first["pickup_hour_key"] == 10
    assert first["dropoff_date_key"] == 20250301
    assert first["dropoff_hour_key"] == 10
    assert first["trip_duration_seconds"] == 900


def test_given_trip_past_midnight_when_loading_then_dropoff_is_next_year(
    etl_database, tmp_path
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    crossing = trip_at(etl_database, 13)

    assert (crossing["pickup_date_key"], crossing["pickup_hour_key"]) == (20251231, 23)
    assert (crossing["dropoff_date_key"], crossing["dropoff_hour_key"]) == (20260101, 0)
    assert crossing["trip_duration_seconds"] == 1800


def test_given_empty_fields_when_loading_then_they_stay_null(etl_database, tmp_path):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    no_passengers = trip_at(etl_database, 14)
    flex = trip_at(etl_database, 15)

    assert no_passengers["passenger_count"] is None
    assert flex["fare_amount"] is None
    assert flex["trip_distance"] is None
    assert flex["congestion_surcharge"] is None
    assert float(flex["total_amount"]) == 21.0  # Flex keeps its real total


def test_given_unknown_zone_codes_when_loading_then_they_load_as_given(
    etl_database, tmp_path
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    row = trip_at(etl_database, 16)

    assert (row["pickup_location_key"], row["dropoff_location_key"]) == (-1, 264)


def test_given_dropoff_before_pickup_when_loading_then_duration_is_null(
    etl_database, tmp_path
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    row = trip_at(etl_database, 18)  # pickup 10:00, dropoff 09:00

    assert row["trip_duration_seconds"] is None
    assert (row["pickup_hour_key"], row["dropoff_hour_key"]) == (10, 9)  # untouched


def test_given_zero_duration_when_loading_then_duration_is_zero(etl_database, tmp_path):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    assert trip_at(etl_database, 19)["trip_duration_seconds"] == 0


def test_given_soft_violations_when_loading_then_it_warns_and_still_loads(
    etl_database, tmp_path, capsys
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    output = capsys.readouterr().out

    for rule in ["fare_amount < 0", "dropoff before pickup", "zero duration"]:
        assert f"! {rule}" in output
    assert fact_count(etl_database) == TINY_ROWS


def test_given_extra_column_when_loading_then_it_is_ignored(etl_database, tmp_path):
    path = write_csv(tmp_path / "g.csv", tiny_rows())
    assert "store_and_fwd_flag" in path.read_text().splitlines()[0]

    assert run_load(etl_database, path) == 0


def test_given_loaded_twice_when_rerunning_then_count_and_keys_are_the_same(
    etl_database, tmp_path
):
    path = write_csv(tmp_path / "g.csv", tiny_rows())

    run_load(etl_database, path)
    first = fact_count(etl_database)
    run_load(etl_database, path)

    assert fact_count(etl_database) == first == TINY_ROWS
    keys = query(
        etl_database, "SELECT min(trip_key), max(trip_key) FROM warehouse.fact_trip"
    )
    assert keys == [(1, TINY_ROWS)]  # RESTART IDENTITY


def test_given_folder_of_csvs_when_loading_then_all_files_load(etl_database, tmp_path):
    folder = tmp_path / "clean"
    folder.mkdir()
    rows = tiny_rows()
    write_csv(folder / "a.csv", rows[:10])
    write_csv(folder / "b.csv", rows[10:])

    assert run_load(etl_database, folder) == 0

    assert fact_count(etl_database) == TINY_ROWS


def test_given_whole_numbers_with_decimals_when_loading_then_they_pass(
    etl_database, tmp_path
):
    rows = [trip(m, 1, passenger_count="1.0") for m in range(1, 13)]
    rows.append(trip(1, 2, passenger_count="2.00"))
    run_load(etl_database, write_csv(tmp_path / "g.csv", rows))

    counts = query(
        etl_database,
        "SELECT passenger_count FROM warehouse.fact_trip ORDER BY trip_key",
    )

    assert [c[0] for c in counts] == [1] * 12 + [2]


def test_given_second_load_then_dimensions_are_not_duplicated(etl_database, tmp_path):
    path = write_csv(tmp_path / "g.csv", tiny_rows())
    run_load(etl_database, path)
    run_load(etl_database, path)

    sizes = query(
        etl_database,
        "SELECT (SELECT count(*) FROM warehouse.dim_date),"
        " (SELECT count(*) FROM warehouse.dim_hour),"
        " (SELECT count(*) FROM warehouse.dim_location)",
    )

    assert sizes == [(396, 24, 6)]  # 5 test zones plus the -1 row


# -------------------------------------------------------- HARD rules reject

CLEAN = [trip(m, 1) for m in range(1, 13)]


def with_row(index: int, **changes) -> list[dict]:
    rows = [dict(r) for r in CLEAN]
    rows[index] = trip(index + 1, 1, **changes)
    return rows


HARD_VIOLATIONS = {
    "unknown VendorID": (with_row(0, VendorID=7), "VendorID exists in dim_vendor", "7"),
    "empty RatecodeID": (
        with_row(0, RatecodeID=None),
        "RatecodeID exists in dim_rate_code",
        "(empty)",
    ),
    "unknown payment_type": (
        with_row(0, payment_type=9),
        "payment_type exists in dim_payment_type",
        "9",
    ),
    "empty trip_type": (
        with_row(0, trip_type=None),
        "trip_type exists in dim_trip_type",
        "(empty)",
    ),
    "unknown PULocationID": (
        with_row(0, PULocationID=999),
        "PULocationID exists in dim_location",
        "999",
    ),
    "empty DOLocationID": (
        with_row(0, DOLocationID=None),
        "DOLocationID exists in dim_location",
        "(empty)",
    ),
    "pickup before 2025": (
        with_row(
            0,
            lpep_pickup_datetime="2024-12-31 23:00:00",
            lpep_dropoff_datetime="2025-01-01 00:10:00",
        ),
        "pickup_datetime date exists in dim_date",
        "2024-12-31",
    ),
    "a month is missing": (
        [r for i, r in enumerate(CLEAN) if i != 2],
        "all 12 pickup months present",
        "month 3",
    ),
    "passenger_count 1.5": (
        with_row(0, passenger_count="1.5"),
        "passenger_count is a whole number",
        "1.5",
    ),
}


@pytest.mark.parametrize(
    "rows, rule, value", HARD_VIOLATIONS.values(), ids=HARD_VIOLATIONS
)
def test_given_hard_violation_when_loading_then_rejected_and_nothing_loaded(
    etl_database, tmp_path, capsys, rows, rule, value
):
    path = write_csv(tmp_path / "g.csv", rows)

    assert run_load(etl_database, path) == 1

    output = capsys.readouterr()
    assert f"{rule}" in output.out
    assert f"value={value}" in output.out
    assert "Nothing was loaded" in output.err
    assert fact_count(etl_database) == 0


def test_given_dropoff_after_dim_date_when_loading_then_row_is_dropped_and_counted(
    etl_database, tmp_path, capsys
):
    rows = CLEAN + [trip(12, 30, lpep_dropoff_datetime="2026-02-02 12:00:00")]
    path = write_csv(tmp_path / "g.csv", rows)

    assert run_load(etl_database, path) == 0

    assert fact_count(etl_database) == len(CLEAN)
    output = capsys.readouterr().out
    assert "dropped 1 rows with a dropoff outside dim_date" in output


def test_given_normal_trips_when_loading_then_none_are_dropped(
    etl_database, tmp_path, capsys
):
    assert run_load(etl_database, write_csv(tmp_path / "g.csv", CLEAN)) == 0

    assert fact_count(etl_database) == len(CLEAN)
    assert "dropoff outside dim_date" not in capsys.readouterr().out


def test_given_late_dropoff_and_unknown_zone_when_loading_then_zone_still_fails(
    etl_database, tmp_path, capsys
):
    rows = with_row(0, PULocationID=999)
    rows.append(trip(12, 30, lpep_dropoff_datetime="2026-01-02 12:00:00"))

    assert run_load(etl_database, write_csv(tmp_path / "g.csv", rows)) == 1

    assert "PULocationID exists in dim_location" in capsys.readouterr().out
    assert fact_count(etl_database) == 0


def test_given_missing_column_when_loading_then_rejected_with_its_name(
    etl_database, tmp_path, capsys
):
    path = write_csv(tmp_path / "g.csv", CLEAN, drop_columns=["trip_type"])

    assert run_load(etl_database, path) == 1

    error = capsys.readouterr().err
    assert "missing required columns: trip_type" in error
    assert fact_count(etl_database) == 0


def test_given_good_load_then_bad_load_when_rejected_then_old_rows_stay(
    etl_database, tmp_path
):
    run_load(etl_database, write_csv(tmp_path / "good.csv", tiny_rows()))
    bad = write_csv(tmp_path / "bad.csv", with_row(0, VendorID=7))

    assert run_load(etl_database, bad) == 1

    assert fact_count(etl_database) == TINY_ROWS


def test_given_text_in_number_column_when_loading_then_error_has_file_line(
    etl_database, tmp_path, capsys
):
    rows = [dict(r) for r in CLEAN]
    rows[3]["passenger_count"] = "two"  # data row 4 = file line 5 (header is line 1)
    path = write_csv(tmp_path / "g.csv", rows)

    assert run_load(etl_database, path) == 1

    error = capsys.readouterr().err
    assert "g.csv:5 column passenger_count" in error
    assert fact_count(etl_database) == 0


def test_given_row_with_wrong_field_count_when_loading_then_error_has_file_line(
    etl_database, tmp_path, capsys
):
    path = write_csv(tmp_path / "g.csv", CLEAN)
    path.write_text(path.read_text() + "2,2025-01-01\n")

    assert run_load(etl_database, path) == 1

    assert "g.csv:14 has 2 fields" in capsys.readouterr().err


def test_given_missing_csv_path_when_loading_then_clear_error(
    etl_database, tmp_path, capsys
):
    assert run_load(etl_database, tmp_path / "nope") == 1

    assert "does not exist" in capsys.readouterr().err


# ------------------------------------------------------- synthetic safeguard


def test_given_synthetic_csv_when_loading_then_summary_and_table_say_so(
    etl_database, tmp_path, capsys, monkeypatch
):
    monkeypatch.setattr(make_synthetic_csv, "LOCATIONS", [-1, 1, 74, 75, 264, 265])
    make_synthetic_csv.make_csv(3000, tmp_path, seed=7)

    assert run_load(etl_database, tmp_path / "green_taxi.csv") == 0

    assert "SYNTHETIC DATA" in capsys.readouterr().out
    label = query(
        etl_database,
        "SELECT obj_description('warehouse.fact_trip'::regclass, 'pg_class')",
    )
    assert label == [(SYNTHETIC_LABEL,)]


def test_given_real_csv_when_loading_then_it_is_not_labelled_synthetic(
    etl_database, tmp_path, capsys
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", CLEAN))

    assert "SYNTHETIC" not in capsys.readouterr().out
    label = query(
        etl_database,
        "SELECT obj_description('warehouse.fact_trip'::regclass, 'pg_class')",
    )
    assert label == [("source: real data",)]


def test_given_loaded_warehouse_then_foreign_keys_are_back_and_checked(
    etl_database, tmp_path
):
    run_load(etl_database, write_csv(tmp_path / "g.csv", tiny_rows()))

    keys = query(
        etl_database,
        "SELECT count(*), bool_and(convalidated) FROM pg_constraint "
        "WHERE conrelid = 'warehouse.fact_trip'::regclass AND contype = 'f'",
    )

    assert keys == [(11, True)]


def test_given_new_total_amount_column_when_loading_then_both_totals_are_stored(
    etl_database, tmp_path
):
    rows = [trip(m, 1, new_total_amount=20.5) for m in range(1, 13)]
    path = tmp_path / "g.csv"
    write_csv(path, rows, extra_columns=["new_total_amount"])

    assert run_load(etl_database, path) == 0

    totals = query(
        etl_database,
        "SELECT DISTINCT total_amount, new_total_amount FROM warehouse.fact_trip",
    )
    assert totals == [(19.75, 20.5)]


def test_given_no_new_total_amount_column_when_loading_then_it_stays_null(
    etl_database, tmp_path
):
    path = write_csv(tmp_path / "g.csv", [trip(m, 1) for m in range(1, 13)])

    assert run_load(etl_database, path) == 0

    assert query(
        etl_database,
        "SELECT count(new_total_amount), count(total_amount) FROM warehouse.fact_trip",
    ) == [(0, 12)]
