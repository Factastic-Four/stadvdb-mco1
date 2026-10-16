"""One-command setup: a fresh clone to a loaded warehouse.

    uv run python -m mco1.setup          # quick: green taxis only (a few minutes)
    uv run python -m mco1.setup --full   # green and yellow, 20+ million rows

It creates .env, starts the database, builds the cleaned CSVs if data/clean has none
(download and clean, via scripts/etl), loads them, and prints the row count. It is
safe to run again: the load replaces the rows, it never adds to them. It uses only
Python, `docker` and `uv`, so it works the same on Windows, Mac and Linux.
"""

import argparse
import gzip
import shutil
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv

from mco1.etl import load
from mco1.etl.database import database_url

ROOT = Path(__file__).resolve().parents[2]
CLEAN_DIR = ROOT / "data" / "clean"
PIPELINE_DIR = ROOT / "scripts" / "etl"
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
OPTIMIZATION_FILES = (
    ROOT / "schema" / "optimizations.sql",
    ROOT / "schema" / "summary_tables.sql",
)

# .env.example holds your_* placeholders. A local development database needs no
# secret, so setup fills them with these defaults (the database is only reachable
# from this computer).
ENV_DEFAULTS = {
    "your_database_user": "mco1",
    "your_database_password": "mco1",
    "your_database_name": "mco1",
}
GREEN_FILE = "green_taxi.csv"
DOCKER_DOWN_MESSAGE = (
    "Docker is not running. Start Docker Desktop (macOS, Windows) or run "
    "`sudo systemctl start docker` (Linux), then run this again."
)
UV_MISSING_MESSAGE = (
    "uv is not installed. See https://docs.astral.sh/uv/ and run this again."
)
DOCKER_CHECK_SECONDS = 30


def step(text: str) -> None:
    print(text, flush=True)


def run_command(command: list[str], timeout: int | None = None, cwd: Path = ROOT):
    try:
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=timeout
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def ensure_env_file() -> None:
    if ENV_FILE.exists():
        return
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    for placeholder, value in ENV_DEFAULTS.items():
        text = text.replace(placeholder, value)
    ENV_FILE.write_text(text, encoding="utf-8")
    step("0. Created .env with local defaults.")
    load_dotenv(ENV_FILE)  # config.py ran load_dotenv() before this file existed


def check_docker() -> None:
    result = run_command(["docker", "info"], DOCKER_CHECK_SECONDS)
    if result is None or result.returncode != 0:
        raise ValueError(DOCKER_DOWN_MESSAGE)
    step("1. Docker is running.")


def start_database() -> None:
    result = run_command(["docker", "compose", "up", "-d", "--wait"])
    if result is None or result.returncode != 0:
        detail = result.stderr.strip() if result else "docker compose not found."
        raise ValueError(f"Could not start the database.\n{detail}")
    step("2. Database is up and healthy.")


def gunzip(source: Path) -> Path:
    target = source.with_suffix("")  # green_taxi.csv.gz -> green_taxi.csv
    with gzip.open(source, "rb") as compressed, target.open("wb") as out:
        shutil.copyfileobj(compressed, out)
    return target


def unzip_archives(folder: Path) -> int:
    """Unzip .csv.gz files that have no .csv yet. Returns how many it unzipped."""
    archives = [
        a for a in sorted(folder.glob("*.csv.gz")) if not a.with_suffix("").exists()
    ]
    for archive in archives:
        gunzip(archive)
    return len(archives)


def build_csvs(full: bool) -> None:
    """Download and clean the TLC files with the team's pipeline (scripts/etl)."""
    if shutil.which("uv") is None:
        raise ValueError(UV_MISSING_MESSAGE)
    command = ["uv", "run", "python", "build_clean.py"] + (
        [] if full else ["--green-only"]
    )
    step(
        "3. Building the cleaned CSVs (downloads the TLC files, this takes a while)..."
    )
    if subprocess.run(command, cwd=PIPELINE_DIR).returncode != 0:
        raise ValueError("Building the CSVs failed. Fix the error above and run again.")


def find_data(folder: Path = CLEAN_DIR, full: bool = False) -> Path:
    """The folder holding the CSVs; builds them first when there are none."""
    folder.mkdir(parents=True, exist_ok=True)
    unzipped = unzip_archives(folder)
    if list(folder.glob("*.csv")):
        step(
            f"3. Found the cleaned CSV{f' (unzipped {unzipped})' if unzipped else ''}."
        )
        return folder
    build_csvs(full)
    return folder


def csv_to_load(folder: Path, full: bool) -> Path:
    """Everything in the folder for --full; only the green file for a quick setup."""
    green = folder / GREEN_FILE
    return folder if full or not green.exists() else green


def count_facts(url: str) -> int:
    with psycopg.connect(url) as conn:
        return conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()[0]


def load_data(path: Path, url: str) -> None:
    step("4. Loading the warehouse...")
    load.run(path, url)


def prepare_and_load(folder: Path, url: str, full: bool = True) -> int:
    """Steps 3 to 5. The loader empties fact_trip first, so repeats never duplicate."""
    data_folder = find_data(folder, full)
    load_data(csv_to_load(data_folder, full), url)
    rows = count_facts(url)
    step(f"5. fact_trip has {rows:,} rows.")
    return rows


def sql_statements(text: str) -> list[str]:
    """One statement per item. VACUUM cannot run inside a multi-statement string."""
    return [part.strip() for part in text.split(";") if part.strip()]


def apply_optimizations(url: str) -> None:
    step("6. Building indexes and summary tables...")
    with psycopg.connect(url, autocommit=True) as conn:
        for path in OPTIMIZATION_FILES:
            for statement in sql_statements(path.read_text()):
                conn.execute(statement)


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument(
        "--skip-optimizations",
        action="store_true",
        help="do not build the indexes and summary tables after loading",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="green and yellow (20+ million rows). Default: green only, much faster",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    started = time.perf_counter()
    try:
        ensure_env_file()
        check_docker()
        start_database()
        prepare_and_load(CLEAN_DIR, database_url(), arguments.full)
        if not arguments.skip_optimizations:
            apply_optimizations(database_url())
    except ValueError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    minutes = (time.perf_counter() - started) / 60
    step(f"Setup OK ({minutes:.1f} min)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
