"""The sanity script passes on clean data and names what is wrong otherwise."""

import psycopg
import pytest
import sanity_real_data
from tiny_csv import tiny_rows, trip, write_csv

from mco1.etl import load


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
    load_rows(etl_database, tmp_path / "g.csv", tiny_rows(soft_violations=False))
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 0
    assert "FAIL" not in output
    assert "ALL PASSED" in output


SOFT_RULES = {
    "negative fare_amount": {"fare_amount": -3.0},
    "total_amount <= 0": {"total_amount": 0},
    "trip_distance over 100 miles": {"trip_distance": 150},
    "dropoff before pickup": {"lpep_dropoff_datetime": "2025-06-15 09:00:00"},
    "zero-duration trip": {"lpep_dropoff_datetime": "2025-06-15 10:00:00"},
    "negative extras or fees": {"extra": -0.5},
}


@pytest.mark.parametrize("rule, change", SOFT_RULES.items(), ids=SOFT_RULES)
def test_given_soft_violation_when_running_sanity_then_it_warns_but_exits_zero(
    etl_database, tmp_path, capsys, rule, change
):
    rows = tiny_rows(soft_violations=False)
    rows[17] = trip(6, 15, **change)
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
    load_rows(etl_database, tmp_path / "g.csv", tiny_rows(soft_violations=True))
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 0
    for name in ["dropoff before pickup", "zero-duration trip", "negative fare_amount"]:
        assert "WARN (1 rows)" in result_line(output, name)
    assert "0 check(s) failed, 3 warning(s)" in output


def test_given_empty_fact_table_when_running_sanity_then_it_fails(
    etl_database, tmp_path, capsys
):
    load_rows(etl_database, tmp_path / "g.csv", tiny_rows(soft_violations=False))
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
    write_csv(path, tiny_rows(soft_violations=False))
    (tmp_path / "g.csv.synthetic").write_text("fake")
    assert load.main(["--csv", str(path), "--database-url", etl_database]) == 0
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert "FAIL (1 rows)" in result_line(output, "not loaded from synthetic data")


def test_given_sanity_run_then_it_writes_nothing(etl_database, tmp_path, capsys):
    load_rows(etl_database, tmp_path / "g.csv", tiny_rows(soft_violations=False))
    before = query_count(etl_database)

    run_sanity(etl_database, capsys)

    assert query_count(etl_database) == before


def query_count(url: str) -> int:
    with psycopg.connect(url) as conn:
        return conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()[0]


def test_given_warnings_and_a_failure_when_running_sanity_then_exit_is_one(
    etl_database, tmp_path, capsys
):
    load_rows(etl_database, tmp_path / "g.csv", tiny_rows(soft_violations=True))
    with psycopg.connect(etl_database, autocommit=True) as conn:
        conn.execute(
            "UPDATE warehouse.dim_location SET zone = NULL WHERE location_key = 74"
        )
    capsys.readouterr()

    code, output = run_sanity(etl_database, capsys)

    assert code == 1
    assert "FAIL" in result_line(output, "every used location has a zone name")
    assert "1 check(s) failed, 3 warning(s)" in output
