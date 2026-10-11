"""Yellow files load next to green ones, in the same warehouse."""

import psycopg
from tiny_csv import AIRPORT_FEE, tiny_rows, write_csv, write_yellow

from mco1.etl import load

TINY_ROWS = 20
YELLOW_KEY, GREEN_KEY = 1, 2


def query(url, sql):
    with psycopg.connect(url) as conn:
        return conn.execute(sql).fetchall()


def csv_folder(tmp_path):
    """A folder just for CSVs (the zone lookup also lives in tmp_path)."""
    folder = tmp_path / "csv"
    folder.mkdir()
    return folder


def run_load(url, folder):
    return load.main(["--csv", str(folder), "--database-url", url])


def test_given_yellow_csv_when_loading_then_rows_are_yellow_with_airport_fee(
    etl_database, tmp_path
):
    folder = csv_folder(tmp_path)
    write_yellow(folder / "yellow_taxi.csv", tiny_rows())

    assert run_load(etl_database, folder) == 0

    rows = query(
        etl_database,
        "SELECT DISTINCT taxi_type_key, trip_type_key, airport_fee "
        "FROM warehouse.fact_trip",
    )
    assert rows == [(YELLOW_KEY, -1, AIRPORT_FEE)]


def test_given_green_and_yellow_when_loading_then_both_land_and_stay_apart(
    etl_database, tmp_path
):
    folder = csv_folder(tmp_path)
    write_csv(folder / "green_taxi.csv", tiny_rows())
    write_yellow(folder / "yellow_taxi.csv", tiny_rows())

    assert run_load(etl_database, folder) == 0

    counts = query(
        etl_database,
        "SELECT taxi_type_key, count(*), count(airport_fee) "
        "FROM warehouse.fact_trip GROUP BY 1 ORDER BY 1",
    )
    assert counts == [(YELLOW_KEY, TINY_ROWS, TINY_ROWS), (GREEN_KEY, TINY_ROWS, 0)]


def test_given_file_with_neither_timestamp_name_when_loading_then_it_says_so(
    etl_database, tmp_path, capsys
):
    folder = csv_folder(tmp_path)
    (folder / "other.csv").write_text("a,b\n1,2\n")

    assert run_load(etl_database, folder) == 1

    assert "neither lpep_pickup_datetime" in capsys.readouterr().err
