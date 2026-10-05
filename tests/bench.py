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
import platform
import statistics
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

from mco1.api import reports
from mco1.etl.fact import SYNTHETIC_LABEL

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT_DIR = ROOT / "notes" / "bench"

CSV_COLUMNS = ["report", "level", "filters", "run", "milliseconds", "row_count"]

# With no --filter, each level is timed with no filter and with this typical one.
DEFAULT_FILTER_SETS = [{}, {"borough": "Manhattan", "payment_type": 1}]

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
        "--filter",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="use only this filter set, not the defaults; repeat for several filters",
    )
    return parser.parse_args(argv)


def filter_sets_from_args(filter_args: list[str]) -> list[dict]:
    """No --filter means the default sets. Otherwise one set, typed as the API does."""
    if not filter_args:
        return DEFAULT_FILTER_SETS
    raw = {}
    for item in filter_args:
        name, _, value = item.partition("=")
        raw[name] = value
    return [reports.parse_filters(raw)]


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
            for filters in filter_sets:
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


# ---------------------------------------------------------------- metadata


def read_first_match(path: str, prefix: str) -> str | None:
    try:
        with open(path) as file:
            for line in file:
                if line.startswith(prefix):
                    return line.split(":", 1)[1].strip()
    except OSError:
        return None
    return None


def machine_info() -> dict:
    memory_kb = read_first_match("/proc/meminfo", "MemTotal")
    return {
        "platform": platform.platform(),
        "cpu_model": read_first_match("/proc/cpuinfo", "model name")
        or platform.processor(),
        "cpu_count": os.cpu_count(),
        "memory_gb": round(int(memory_kb.split()[0]) / 1024 / 1024, 1)
        if memory_kb
        else None,
        "python": platform.python_version(),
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
            "Reload the real CSV first (uv run python -m mco1.etl.load --csv ...)."
        )


async def run_bench(args: argparse.Namespace) -> tuple[Path, Path]:
    database_url = args.database_url or os.environ["DATABASE_URL"]
    filter_sets = filter_sets_from_args(args.filter)
    started = datetime.now()
    async with await psycopg.AsyncConnection.connect(
        database_url, autocommit=True, row_factory=dict_row
    ) as connection:
        await refuse_synthetic_data(connection)
        rows, skipped, failures = await bench_all(connection, args.runs, filter_sets)
        extra = {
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
