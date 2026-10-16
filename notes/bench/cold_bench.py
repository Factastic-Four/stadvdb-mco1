import argparse
import asyncio
import csv
import os
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import DictRow, dict_row

from mco1.api import reports

ROOT = Path(__file__).resolve().parents[2]

CONTAINER = "mco1-db"
HEALTH_TIMEOUT_SECONDS = 120
FILTER_SETS = [
    {},
    {
        "date_from": date(2025, 3, 1),
        "date_to": date(2025, 3, 31),
        "borough": "Manhattan",
    },
]
CSV_COLUMNS = [
    "report",
    "level",
    "filters",
    "run",
    "milliseconds",
    "row_count",
    "cache_state",
    "vm_cache_dropped",
]
DROP_CACHES = ["sync;", "echo", "3", ">", "/proc/sys/vm/drop_caches"]


def format_filters(filters: dict) -> str:
    if not filters:
        return "none"
    parts = []
    for name in sorted(filters):
        value = filters[name]
        parts.append(
            f"{name}={value.isoformat() if hasattr(value, 'isoformat') else value}"
        )
    return ";".join(parts)


def run_command(command: list[str]) -> bool:
    result = subprocess.run(command, capture_output=True, text=True)
    return result.returncode == 0


CACHE_DROP_WARNED = False


def drop_vm_cache() -> bool:
    global CACHE_DROP_WARNED
    command = [
        "docker", "run", "--rm", "--privileged", "postgres:16",
        "sh", "-c", " ".join(DROP_CACHES),
    ]  # fmt: skip
    dropped = run_command(command)
    if not dropped and not CACHE_DROP_WARNED:
        CACHE_DROP_WARNED = True
        print(
            "WARNING: could not drop the page cache. It needs a Docker daemon that "
            "allows --privileged containers (Docker Desktop and Docker Engine do; "
            "rootless Docker and some hosts do not). The runs are recorded with "
            "vm_cache_dropped=False and are not truly cold.",
            file=sys.stderr,
        )
    return dropped


def wait_until_healthy() -> None:
    deadline = time.monotonic() + HEALTH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        result = subprocess.run(
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", CONTAINER],
            capture_output=True,
            text=True,
        )
        if result.stdout.strip() == "healthy":
            return
        time.sleep(1)
    raise SystemExit("The database did not become healthy in time.")


def restart_cold() -> bool:
    if not run_command(["docker", "restart", CONTAINER]):
        raise SystemExit("docker restart failed.")
    wait_until_healthy()
    return drop_vm_cache()


async def time_cold(database_url: str, report: dict, level: str, filters: dict):
    async with await psycopg.AsyncConnection[DictRow].connect(
        database_url, autocommit=True, row_factory=dict_row
    ) as connection:
        start = time.perf_counter()
        rows = await report["run"](connection, level, filters)
        return (time.perf_counter() - start) * 1000, len(rows)


def cases() -> list[tuple[str, str, dict]]:
    return [
        (report_id, level, filters)
        for report_id, report in reports.REPORTS.items()
        for level in report["levels"]
        for filters in FILTER_SETS
    ]


def main() -> int:
    load_dotenv(ROOT / ".env")
    parser = argparse.ArgumentParser(description="One cold run per report query.")
    parser.add_argument("--label", default="baseline-cold")
    parser.add_argument(
        "--out-dir", type=Path, default=ROOT / "notes" / "bench" / "raw"
    )
    arguments = parser.parse_args()

    database_url = os.environ["DATABASE_URL"]
    arguments.out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now()
    path = arguments.out_dir / f"{arguments.label}-{started:%Y%m%d-%H%M%S}.csv"

    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for report_id, level, filters in cases():
            label = f"{report_id}/{level} [{format_filters(filters)}]"
            cache_dropped = restart_cold()
            try:
                milliseconds, row_count = asyncio.run(
                    time_cold(database_url, reports.REPORTS[report_id], level, filters)
                )
            except (psycopg.Error, ValueError) as error:
                print(f"FAILED {label}: {error}", file=sys.stderr)
                continue
            writer.writerow(
                {
                    "report": report_id,
                    "level": level,
                    "filters": format_filters(filters),
                    "run": 1,
                    "milliseconds": round(milliseconds, 3),
                    "row_count": row_count,
                    "cache_state": "cold",
                    "vm_cache_dropped": cache_dropped,
                }
            )
            file.flush()
            print(f"{label}: {milliseconds:.0f} ms, {row_count} rows")
    print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
