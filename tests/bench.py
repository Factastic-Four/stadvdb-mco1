"""Timing harness for the OLAP report queries.

Run it against the database in DATABASE_URL:

    uv run python tests/bench.py --label baseline
    uv run python tests/bench.py --label after-index --runs 10

It calls the same query functions the API uses (no HTTP), so the time is the
database work: the query plus fetching its rows. No statement timeout is set,
so slow queries on the full data still finish and get a real time.

Output, in --out-dir (default notes/bench/):
    <label>-<timestamp>.csv    one row per recorded run
    <label>-<timestamp>.json   machine, Postgres settings, data size, git commit

Every report/level/filter-set gets one warm-up run that is not recorded. Run the
baseline on the full data BEFORE any optimization.
"""

import argparse
import asyncio
import csv
import json
import os
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import DictRow, dict_row

from mco1 import hostinfo
from mco1.api import reports
from mco1.config import query_version
from mco1.etl.fact import SYNTHETIC_LABEL

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = ROOT / "notes" / "bench"

CSV_COLUMNS = [
    "report",
    "level",
    "filters",
    "run",
    "milliseconds",
    "row_count",
    "version",
]

INTERLEAVED_VERSIONS = ["original", "rewrite"]
VERSION_CHOICES = ["original", "rewrite", "index", "mv"]

# With no --filter, each level is timed with no filter and with this typical one.
DEFAULT_FILTER_SETS = [{}, {"borough": "Manhattan", "payment_type": 1}]

QUICK_RUNS = 3
QUICK_FILTER_SETS = [
    {},
    reports.parse_filters(
        {
            "borough": "Manhattan",
            "date_from": "2025-03-01",
            "date_to": "2025-03-31",
        }
    ),
]

# Fixed list of Postgres settings to record. Names are not user input.
POSTGRES_SETTINGS = [
    "shared_buffers",
    "work_mem",
    "effective_cache_size",
    "maintenance_work_mem",
    "max_parallel_workers_per_gather",
    "jit",
]


def positive_int(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Time the OLAP report queries.")
    parser.add_argument(
        "--label", default="baseline", help="e.g. baseline, after-index"
    )
    parser.add_argument(
        "--runs", type=positive_int, default=5, help="recorded runs each"
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument(
        "--database-url", help="default: DATABASE_URL from the environment"
    )
    parser.add_argument(
        "--quick",
        action="store_true",
        help=f"{QUICK_RUNS} timed runs and two filter sets: none, Manhattan + March",
    )
    parser.add_argument(
        "--interleave",
        action="store_true",
        help="time the original and rewrite queries alternately, in one process",
    )
    parser.add_argument(
        "--versions",
        default=",".join(INTERLEAVED_VERSIONS),
        help="with --interleave: versions to alternate, e.g. original,index",
    )
    parser.add_argument(
        "--filter",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="use only this filter set, not the defaults; repeat for several filters",
    )
    arguments = parser.parse_args(argv)
    if arguments.quick:
        arguments.runs = QUICK_RUNS
    arguments.version_list = arguments.versions.split(",")
    unknown = set(arguments.version_list) - set(VERSION_CHOICES)
    if unknown:
        parser.error(f"unknown versions: {', '.join(sorted(unknown))}")
    return arguments


def filter_sets_from_args(filter_args: list[str], quick: bool = False) -> list[dict]:
    """No --filter means the default sets. Otherwise one set, typed as the API does."""
    if not filter_args:
        return QUICK_FILTER_SETS if quick else DEFAULT_FILTER_SETS
    raw = {}
    for item in filter_args:
        name, _, value = item.partition("=")
        raw[name] = value
    return [reports.parse_filters(raw)]


def accepted_filter_sets(report: dict, filter_sets: list[dict]) -> list[dict]:
    """Drop the filters a report does not accept, as the API would refuse them.

    A set that ends up the same as an earlier one is timed only once.
    """
    accepted = []
    for filters in filter_sets:
        kept = {
            name: value for name, value in filters.items() if name in report["filters"]
        }
        if kept not in accepted:
            accepted.append(kept)
    return accepted


def format_filters(filters: dict) -> str:
    if not filters:
        return "none"
    return ";".join(f"{name}={_text(filters[name])}" for name in sorted(filters))


def _text(value) -> str:
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


async def time_one(run, connection, level: str, filters: dict) -> tuple[float, int]:
    """Run one report query. Return (milliseconds, number of rows returned)."""
    start = time.perf_counter()
    rows = await run(connection, level, filters)
    elapsed = time.perf_counter() - start
    return elapsed * 1000, len(rows)


async def bench_one(
    run, connection, report_id: str, level: str, filters: dict, runs: int
) -> list[dict]:
    await run(connection, level, filters)  # warm-up, not recorded
    results = []
    for number in range(1, runs + 1):
        milliseconds, row_count = await time_one(run, connection, level, filters)
        results.append(
            {
                "report": report_id,
                "level": level,
                "filters": format_filters(filters),
                "run": number,
                "milliseconds": round(milliseconds, 3),
                "row_count": row_count,
                "version": query_version(),
            }
        )
    return results


async def bench_all(
    connection, runs: int, filter_sets: list[dict]
) -> tuple[list[dict], list[str], list[str]]:
    """Time every implemented report and level. Returns (rows, skipped, failures)."""
    results, skipped, failures = [], [], []
    for report_id, report in reports.REPORTS.items():
        if report["run"] is None:
            skipped.append(report_id)
            print(f"skipping {report_id}: not implemented yet")
            continue
        for level in report["levels"]:
            for filters in accepted_filter_sets(report, filter_sets):
                label = f"{report_id}/{level} [{format_filters(filters)}]"
                try:
                    rows = await bench_one(
                        report["run"], connection, report_id, level, filters, runs
                    )
                except (psycopg.Error, ValueError) as error:
                    failures.append(f"{label}: {type(error).__name__}")
                    print(f"FAILED {label}: {error}", file=sys.stderr)
                    continue
                results.extend(rows)
                median = statistics.median(row["milliseconds"] for row in rows)
                print(f"{label}: median {median:.1f} ms, {rows[0]['row_count']} rows")
    return results, skipped, failures


async def bench_interleaved(
    connection, runs: int, filter_sets: list[dict], versions: list[str]
) -> tuple[dict[str, list[dict]], list[str], list[str]]:
    """Time every query with the versions taking turns: original, rewrite, original...

    One warm-up per version, then `runs` timed rounds. Any drift in the machine
    hits both versions alike.
    """
    results: dict[str, list[dict]] = {version: [] for version in versions}
    skipped, failures = [], []
    previous = os.environ.get("MCO1_QUERY_VERSION")
    try:
        for report_id, report in reports.REPORTS.items():
            if report["run"] is None:
                skipped.append(report_id)
                continue
            for level in report["levels"]:
                for filters in accepted_filter_sets(report, filter_sets):
                    label = f"{report_id}/{level} [{format_filters(filters)}]"
                    try:
                        await bench_round(
                            connection, report, report_id, level, filters,
                            runs, versions, results,
                        )  # fmt: skip
                    except (psycopg.Error, ValueError) as error:
                        failures.append(f"{label}: {type(error).__name__}")
                        print(f"FAILED {label}: {error}", file=sys.stderr)
                        continue
                    medians = ", ".join(
                        f"{version} {latest_median(results[version], runs):.0f}"
                        for version in versions
                    )
                    print(f"{label}: median ms {medians}", flush=True)
    finally:
        if previous is None:
            os.environ.pop("MCO1_QUERY_VERSION", None)
        else:
            os.environ["MCO1_QUERY_VERSION"] = previous
    return results, skipped, failures


def latest_median(rows: list[dict], runs: int) -> float:
    return statistics.median(row["milliseconds"] for row in rows[-runs:])


async def bench_round(
    connection, report, report_id, level, filters, runs, versions, results
) -> None:
    for version in versions:
        os.environ["MCO1_QUERY_VERSION"] = version
        await report["run"](connection, level, filters)
    timed: dict[str, list[dict]] = {version: [] for version in versions}
    for number in range(1, runs + 1):
        for version in versions:
            os.environ["MCO1_QUERY_VERSION"] = version
            milliseconds, row_count = await time_one(
                report["run"], connection, level, filters
            )
            timed[version].append(
                {
                    "report": report_id,
                    "level": level,
                    "filters": format_filters(filters),
                    "run": number,
                    "milliseconds": round(milliseconds, 3),
                    "row_count": row_count,
                    "version": version,
                }
            )
    for version in versions:
        results[version].extend(timed[version])


# ---------------------------------------------------------------- metadata


def machine_info() -> dict:
    host = hostinfo.host_info()
    return {
        "platform": host["os"]["name"],
        "os": host["os"],
        "cpu_model": host["cpu"]["model"],
        "cpu_count": host["cpu"]["logical_cores"],
        "ram_gib": host["ram_gib"],
        "memory_gb": host["ram_gib"],
        "disk": host["disk"],
        "python": host["python"],
    }


def git_info() -> dict | None:
    """The current commit, read only. None if git or the repo is not available."""
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        changes = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None
    return {"commit": commit, "uncommitted_changes": bool(changes)}


async def postgres_info(connection) -> dict:
    version = await (await connection.execute("SELECT version() AS v")).fetchone()
    cursor = await connection.execute(
        "SELECT name, current_setting(name) AS value FROM unnest(%s::text[]) AS name",
        (POSTGRES_SETTINGS,),
    )
    settings = {row["name"]: row["value"] for row in await cursor.fetchall()}
    return {"version": version["v"], "settings": settings}


async def data_info(connection) -> dict:
    cursor = await connection.execute(
        """
        SELECT COUNT(*) AS fact_trip_rows,
               MIN(pickup_date_key) AS first_pickup_date_key,
               MAX(pickup_date_key) AS last_pickup_date_key
        FROM warehouse.fact_trip
        """
    )
    return await cursor.fetchone()


async def collect_metadata(connection, args, started: datetime, extra: dict) -> dict:
    return {
        "label": args.label,
        "started_at": started.astimezone().isoformat(timespec="seconds"),
        "runs_per_query": args.runs,
        "warm_up_runs": 1,
        "machine": machine_info(),
        "postgres": await postgres_info(connection),
        "data": await data_info(connection),
        "docker": hostinfo.docker_info(),
        "git": git_info(),
        **extra,
    }


# ------------------------------------------------------------------- output


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def write_metadata(path: Path, metadata: dict) -> None:
    path.write_text(json.dumps(metadata, indent=2, default=str) + "\n")


async def refuse_synthetic_data(connection) -> None:
    """Timings from fake data must never reach notes/bench/."""
    cursor = await connection.execute(
        "SELECT obj_description('warehouse.fact_trip'::regclass, 'pg_class') AS label"
    )
    if (await cursor.fetchone())["label"] == SYNTHETIC_LABEL:
        raise SystemExit(
            "Refusing to benchmark: fact_trip was loaded from SYNTHETIC data. "
            "Reload the real CSV first (uv run load --csv ...)."
        )


async def run_bench(args: argparse.Namespace) -> tuple[Path, Path]:
    database_url = args.database_url or os.environ["DATABASE_URL"]
    filter_sets = filter_sets_from_args(args.filter, args.quick)
    started = datetime.now()
    async with await psycopg.AsyncConnection[DictRow].connect(
        database_url, autocommit=True, row_factory=dict_row
    ) as connection:
        await refuse_synthetic_data(connection)
        if args.interleave:
            by_version, skipped, failures = await bench_interleaved(
                connection, args.runs, filter_sets, args.version_list
            )
            rows = []
        else:
            rows, skipped, failures = await bench_all(
                connection, args.runs, filter_sets
            )
            by_version = {}
        extra = {
            "quick": args.quick,
            "interleaved_versions": args.version_list if args.interleave else None,
            "filter_sets": [format_filters(f) for f in filter_sets],
            "skipped_reports": skipped,
            "failures": failures,
            "command": " ".join(sys.argv),
        }
        metadata = await collect_metadata(connection, args, started, extra)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{args.label}-{started.strftime('%Y%m%d-%H%M%S')}"
    csv_path = args.out_dir / f"{stem}.csv"
    meta_path = args.out_dir / f"{stem}.json"
    if by_version:
        for version, version_rows in by_version.items():
            write_csv(args.out_dir / f"{stem}-{version}.csv", version_rows)
    else:
        write_csv(csv_path, rows)
    write_metadata(meta_path, metadata)
    return csv_path, meta_path


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    args = parse_args(argv)
    csv_path, meta_path = asyncio.run(run_bench(args))
    print(f"wrote {csv_path}\nwrote {meta_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
