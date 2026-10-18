"""The sanity script passes on clean data and names what is wrong otherwise."""

import psycopg
import pytest
import sanity_real_data
from tiny_csv import clean_extra_rows, soft_violation_rows, trip, write_csv, write_yellow

from mco1.etl import load


MONTHS = 12
FIRST_EXTRA = MONTHS  # index of the first row after the 12 monthly trips


def base_rows() -> list[dict]:
    """Clean green trips as the E and T cleaning leaves them: 12 months, no NULLs."""
    return [trip(m, 1) for m in range(1, MONTHS + 1)] + clean_extra_rows()


def load_rows(url, path, rows) -> None:
    write_csv(path, rows)
    assert load.main(["--csv", str(path), "--database-url", url]) == 0


def result_line(output: str, check_name: str) -> str:
    return next(line for line in output.splitlines() if check_name in line)


def run_sanity(url: str, capsys) -> tuple[int, str]:
    code = sanity_real_data.main(["--database-url", url])
    return code, capsys.readouterr().out


def test_given_clean_data_when_running_sanity_then_all_pass(
    etl_database, tmp_path, capsys
):
    load_rows(etl_database, tmp_path / "g.csv", base_rows())
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 0
    assert "FAIL" not in output
    assert "ALL PASSED" in output


SOFT_RULES = {
    "negative fare_amount": {"fare_amount": -3.0},
    "trip_distance over 100 miles": {"trip_distance": 150},
    "dropoff before pickup": {"lpep_dropoff_datetime": "2025-06-15 09:00:00"},
    "zero-duration trip": {"lpep_dropoff_datetime": "2025-06-15 10:00:00"},
    "negative extras or fees": {"extra": -0.5},
    "zero fare_amount": {"fare_amount": 0},
    "zero trip_distance": {"trip_distance": 0},
}


@pytest.mark.parametrize("rule, change", SOFT_RULES.items(), ids=SOFT_RULES)
def test_given_soft_violation_when_running_sanity_then_it_warns_but_exits_zero(
    etl_database, tmp_path, capsys, rule, change
):
    rows = base_rows()
    rows[FIRST_EXTRA + 1] = trip(6, 15, **change)
    load_rows(etl_database, tmp_path / "g.csv", rows)
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 0
    assert "FAIL" not in output
    line = result_line(output, rule)
    assert line.strip().startswith("WARN (1 rows)")
    example = output.splitlines()[output.splitlines().index(line) + 1]
    assert example.strip().startswith("e.g. {")  # one example row is shown
    assert "ALL PASSED: 0 check(s) failed, 1 warning(s)." in output


def test_given_all_soft_violations_when_running_sanity_then_many_warnings_exit_zero(
    etl_database, tmp_path, capsys
):
    rows = base_rows()
    rows[FIRST_EXTRA : FIRST_EXTRA + 3] = soft_violation_rows()
    load_rows(etl_database, tmp_path / "g.csv", rows)
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 0
    for name in ["dropoff before pickup", "zero-duration trip", "negative fare_amount"]:
        assert "WARN (1 rows)" in result_line(output, name)
    assert "0 check(s) failed, 3 warning(s)" in output


def test_given_empty_fact_table_when_running_sanity_then_it_fails(
    etl_database, tmp_path, capsys
):
    load_rows(etl_database, tmp_path / "g.csv", base_rows())
    with psycopg.connect(etl_database, autocommit=True) as conn:
        conn.execute("TRUNCATE warehouse.fact_trip")
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert "FAIL (1 rows)" in result_line(output, "fact_trip has rows")


def test_given_synthetic_data_when_running_sanity_then_it_fails(
    etl_database, tmp_path, capsys
):
    path = tmp_path / "g.csv"
    write_csv(path, base_rows())
    (tmp_path / "g.csv.synthetic").write_text("fake")
    assert load.main(["--csv", str(path), "--database-url", etl_database]) == 0
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert "FAIL (1 rows)" in result_line(output, "not loaded from synthetic data")


def test_given_sanity_run_then_it_writes_nothing(etl_database, tmp_path, capsys):
    load_rows(etl_database, tmp_path / "g.csv", base_rows())
    before = query_count(etl_database)

    run_sanity(etl_database, capsys)

    assert query_count(etl_database) == before


def query_count(url: str) -> int:
    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()
        assert row is not None
        return row[0]


def test_given_warnings_and_a_failure_when_running_sanity_then_exit_is_one(
    etl_database, tmp_path, capsys
):
    rows = base_rows()
    rows[FIRST_EXTRA : FIRST_EXTRA + 3] = soft_violation_rows()
    load_rows(etl_database, tmp_path / "g.csv", rows)
    with psycopg.connect(etl_database, autocommit=True) as conn:
        conn.execute(
            "UPDATE warehouse.dim_location SET zone = NULL WHERE location_key = 74"
        )
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert "FAIL" in result_line(output, "every used location has a zone name")
    assert "1 check(s) failed, 3 warning(s)" in output


# What the E and T cleaning guarantees. A row that breaks it is a FAIL.
GREEN_BREAKS = {
    "no NULL passenger_count": {"passenger_count": None},
    "green: passenger_count above 0": {"passenger_count": 0},
    "no NULL congestion_surcharge": {"congestion_surcharge": None},
    "no NULL cbd_congestion_fee": {"cbd_congestion_fee": None},
    "no missing rate code": {"RatecodeID": -1},
    "total_amount above 0": {"total_amount": 0},
}
YELLOW_BREAKS = {
    "yellow: fare_amount above 0": {"fare_amount": 0},
    "yellow: extra above 0": {"extra": 0},
    "yellow: dropoff after pickup": {"tpep_dropoff_datetime": "2025-06-15 09:00:00"},
}


@pytest.mark.parametrize("rule, change", GREEN_BREAKS.items(), ids=GREEN_BREAKS)
def test_given_green_row_breaking_the_cleaning_when_running_sanity_then_it_fails(
    etl_database, tmp_path, capsys, rule, change
):
    rows = base_rows()
    rows[FIRST_EXTRA + 1] = trip(6, 15, **change)
    load_rows(etl_database, tmp_path / "g.csv", rows)
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert result_line(output, rule).strip().startswith("FAIL (1 rows)")


@pytest.mark.parametrize("rule, change", YELLOW_BREAKS.items(), ids=YELLOW_BREAKS)
def test_given_yellow_row_breaking_the_cleaning_when_running_sanity_then_it_fails(
    etl_database, tmp_path, capsys, rule, change
):
    folder = tmp_path / "csv"
    folder.mkdir()
    write_csv(folder / "green.csv", base_rows())
    yellow = base_rows()
    yellow[FIRST_EXTRA + 1] = trip(6, 15, **change)
    write_yellow(folder / "yellow.csv", yellow)
    assert load.main(["--csv", str(folder), "--database-url", etl_database]) == 0
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert result_line(output, rule).strip().startswith("FAIL (1 rows)")
