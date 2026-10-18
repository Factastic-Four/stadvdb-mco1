import csv
import json
from pathlib import Path

import bench
import psycopg
import pytest

from mco1.api.queries import cardtip
from mco1.etl.fact import SYNTHETIC_LABEL

# The app has no reports yet, so these tests time the query template, registered
# as report "example" by the example_report fixture. It has 2 levels, each timed
# with 2 filter sets. Row counts come from the hand-worked results in
# tests/fixtures/sample_trips.sql.
pytestmark = pytest.mark.usefixtures("example_report")

EXPECTED_ROWS_NO_FILTER = {
    ("example", "borough"): 4,
    ("example", "payment_type"): 5,
}


def run_bench(
    sample_database_url: str, tmp_path: Path, *extra: str
) -> tuple[list, dict]:
    args = [
        "--database-url", sample_database_url,
        "--out-dir", str(tmp_path),
        "--label", "test-label",
        *extra,
    ]  # fmt: skip
    assert bench.main(args) == 0
    csv_file = next(tmp_path.glob("*.csv"))
    meta_file = next(tmp_path.glob("*.json"))
    assert csv_file.stem == meta_file.stem
    assert csv_file.name.startswith("test-label-")
    with open(csv_file, newline="") as file:
        rows = list(csv.DictReader(file))
    return rows, json.loads(meta_file.read_text())


def test_given_one_run_when_benchmarking_sample_then_one_row_per_query(
    sample_database_url: str, tmp_path: Path
) -> None:
    rows, _ = run_bench(sample_database_url, tmp_path, "--runs", "1")

    assert list(rows[0]) == bench.CSV_COLUMNS
    assert len(rows) == 2 * 2
    assert {row["run"] for row in rows} == {"1"}
    assert all(float(row["milliseconds"]) >= 0 for row in rows)
    assert {row["report"] for row in rows} == {"example"}
    assert {row["filters"] for row in rows} == {
        "none",
        "borough=Manhattan;payment_type=1",
    }
    for row in rows:
        key = (row["report"], row["level"])
        if row["filters"] == "none" and key in EXPECTED_ROWS_NO_FILTER:
            assert int(row["row_count"]) == EXPECTED_ROWS_NO_FILTER[key], key


def test_given_all_reports_written_when_benchmarking_then_none_are_skipped(
    sample_database_url: str, tmp_path: Path
) -> None:
    rows, metadata = run_bench(sample_database_url, tmp_path, "--runs", "1")

    assert metadata["skipped_reports"] == []
    assert metadata["failures"] == []
    assert "example" in {row["report"] for row in rows}


def test_given_metadata_file_then_it_records_machine_postgres_and_data(
    sample_database_url: str, tmp_path: Path
) -> None:
    _, metadata = run_bench(sample_database_url, tmp_path, "--runs", "1")

    assert metadata["label"] == "test-label"
    assert metadata["runs_per_query"] == 1
    assert metadata["data"]["fact_trip_rows"] == 38
    assert metadata["data"]["first_pickup_date_key"] == 20250115
    assert metadata["data"]["last_pickup_date_key"] == 20251231
    assert metadata["postgres"]["version"].startswith("PostgreSQL 16")
    assert set(metadata["postgres"]["settings"]) == set(bench.POSTGRES_SETTINGS)
    assert metadata["machine"]["cpu_count"] >= 1
    assert "started_at" in metadata
    assert "git" in metadata


def test_given_three_runs_when_benchmarking_then_runs_are_numbered_without_warm_up(
    sample_database_url: str, tmp_path: Path
) -> None:
    rows, _ = run_bench(
        sample_database_url, tmp_path, "--runs", "3", "--filter", "borough=Queens"
    )

    assert len(rows) == 2 * 3
    assert sorted({row["run"] for row in rows}) == ["1", "2", "3"]
    assert {row["filters"] for row in rows} == {"borough=Queens"}


def test_given_cardtip_when_choosing_filter_sets_then_payment_is_dropped() -> None:
    cardtip_like = {"filters": cardtip.FILTERS}

    sets = bench.accepted_filter_sets(cardtip_like, bench.DEFAULT_FILTER_SETS)

    assert sets == [{}, {"borough": "Manhattan"}]


def test_given_report_taking_all_filters_when_choosing_sets_then_unchanged() -> None:
    every_filter = {"filters": ("borough", "payment_type")}

    sets = bench.accepted_filter_sets(every_filter, bench.DEFAULT_FILTER_SETS)

    assert sets == bench.DEFAULT_FILTER_SETS


def test_given_sets_that_end_up_equal_when_choosing_then_each_is_timed_once() -> None:
    no_filters = {"filters": ()}

    sets = bench.accepted_filter_sets(no_filters, bench.DEFAULT_FILTER_SETS)

    assert sets == [{}]


def test_given_bad_runs_or_filter_when_parsing_then_error() -> None:
    with pytest.raises(SystemExit):
        bench.parse_args(["--runs", "0"])
    with pytest.raises(ValueError, match="whole number"):
        bench.filter_sets_from_args(["zone=Astoria"])


def test_given_synthetic_fact_table_when_benchmarking_then_refuses_and_writes_nothing(
    sample_database_url: str, tmp_path: Path
) -> None:
    label_table = f"COMMENT ON TABLE warehouse.fact_trip IS '{SYNTHETIC_LABEL}'"
    with psycopg.connect(sample_database_url, autocommit=True) as conn:
        conn.execute(label_table)
        try:
            with pytest.raises(SystemExit, match="SYNTHETIC"):
                run_bench(sample_database_url, tmp_path, "--runs", "1")
        finally:
            conn.execute("COMMENT ON TABLE warehouse.fact_trip IS NULL")

    assert list(tmp_path.iterdir()) == []


def test_given_quick_when_benchmarking_then_three_runs_and_two_filter_sets(
    sample_database_url: str, tmp_path: Path
) -> None:
    rows, metadata = run_bench(sample_database_url, tmp_path, "--quick")

    assert metadata["quick"] is True
    assert metadata["runs_per_query"] == bench.QUICK_RUNS == 3
    assert metadata["warm_up_runs"] == 1
    assert {row["filters"] for row in rows} == {
        "none",
        "borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31",
    }
    assert len(rows) == 2 * 2 * 3
    assert {row["run"] for row in rows} == {"1", "2", "3"}


def test_given_interleave_when_benchmarking_then_one_csv_per_version(
    sample_database_url: str, tmp_path: Path
) -> None:
    code = bench.main(
        [
            "--database-url", sample_database_url,
            "--out-dir", str(tmp_path),
            "--label", "turns",
            "--interleave",
            "--versions", "original,rewrite",
            "--runs", "2",
        ]
    )  # fmt: skip

    assert code == 0
    for version in ("original", "rewrite"):
        csv_file = next(tmp_path.glob(f"turns-*-{version}.csv"))
        with open(csv_file, newline="") as file:
            rows = list(csv.DictReader(file))
        assert {row["version"] for row in rows} == {version}
        assert len(rows) == 2 * 2 * 2
    metadata = json.loads(next(tmp_path.glob("turns-*.json")).read_text())
    assert metadata["interleaved_versions"] == ["original", "rewrite"]
    assert "running_containers" in (metadata["docker"] or {"running_containers": []})
