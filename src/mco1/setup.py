import argparse
import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import LiteralString, cast

import psycopg
from dotenv import load_dotenv

from mco1 import console
from mco1.etl import load
from mco1.etl.database import database_url

ROOT = Path(__file__).resolve().parents[2]
CLEAN_DIR = ROOT / "data" / "clean"
PIPELINE_DIR = ROOT / "scripts" / "etl"
ENV_FILE = ROOT / ".env"
ENV_EXAMPLE = ROOT / ".env.example"
OPTIMIZATION_STEPS = (
    (ROOT / "schema" / "optimizations.sql", "Building indexes"),
    (ROOT / "schema" / "summary_tables.sql", "Building summary tables"),
)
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
DESCRIPTION = "Fresh clone to a loaded warehouse."


def run_command(command: list[str], timeout: int | None = None, cwd: Path = ROOT):
    try:
        return subprocess.run(
            command, cwd=cwd, capture_output=True, text=True, timeout=timeout
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None


def stream_command(command: list[str], cwd: Path) -> int:
    environment = {**os.environ, "PYTHONUNBUFFERED": "1"}
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    ) as process:
        for output in process.stdout or ():
            if output.strip():
                console.detail(output.rstrip())
    return process.returncode


def ensure_env_file() -> None:
    if ENV_FILE.exists():
        return
    text = ENV_EXAMPLE.read_text(encoding="utf-8")
    for placeholder, value in ENV_DEFAULTS.items():
        text = text.replace(placeholder, value)
    ENV_FILE.write_text(text, encoding="utf-8")
    load_dotenv(ENV_FILE)
    console.success("Created .env with local defaults")


def check_docker() -> None:
    with console.task("Docker is running"):
        result = run_command(["docker", "info"], DOCKER_CHECK_SECONDS)
        if result is None or result.returncode != 0:
            raise ValueError(DOCKER_DOWN_MESSAGE)


def start_database() -> None:
    with console.task("Database is healthy"):
        result = run_command(["docker", "compose", "up", "-d", "--wait"])
        if result is None or result.returncode != 0:
            detail = result.stderr.strip() if result else "docker compose not found."
            raise ValueError(f"Could not start the database.\n{detail}")


def gunzip(source: Path) -> Path:
    target = source.with_suffix("")
    with gzip.open(source, "rb") as compressed, target.open("wb") as out:
        shutil.copyfileobj(compressed, out)
    return target


def unzip_archives(folder: Path) -> int:
    archives = [
        a for a in sorted(folder.glob("*.csv.gz")) if not a.with_suffix("").exists()
    ]
    for archive in archives:
        gunzip(archive)
    return len(archives)


def build_csvs(full: bool) -> None:
    if shutil.which("uv") is None:
        raise ValueError(UV_MISSING_MESSAGE)
    command = ["uv", "run", "python", "build_clean.py"] + (
        [] if full else ["--green-only"]
    )
    with console.task("Building the cleaned CSVs (downloads the TLC files)"):
        if stream_command(command, PIPELINE_DIR) != 0:
            raise ValueError("Building the CSVs failed. Fix the error above.")


def find_data(folder: Path = CLEAN_DIR, full: bool = False) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    unzipped = unzip_archives(folder)
    if list(folder.glob("*.csv")):
        suffix = f" (unzipped {unzipped})" if unzipped else ""
        console.success(f"Found the cleaned CSVs{suffix}")
        return folder
    build_csvs(full)
    return folder


def csv_to_load(folder: Path, full: bool) -> Path:
    green = folder / GREEN_FILE
    return folder if full or not green.exists() else green


def count_facts(url: str) -> int:
    with psycopg.connect(url) as conn:
        row = conn.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()
    return row[0] if row else 0


def prepare_and_load(folder: Path, url: str, full: bool = True) -> int:
    data_folder = find_data(folder, full)
    load.run(csv_to_load(data_folder, full), url)
    rows = count_facts(url)
    console.success(f"fact_trip has {rows:,} rows")
    return rows


def sql_statements(text: str) -> list[str]:
    return [part.strip() for part in text.split(";") if part.strip()]


def apply_optimizations(url: str) -> None:
    with psycopg.connect(url, autocommit=True) as conn:
        for path, label in OPTIMIZATION_STEPS:
            with console.task(label):
                for statement in sql_statements(path.read_text()):
                    conn.execute(cast(LiteralString, statement))


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=DESCRIPTION)
    parser.add_argument(
        "--skip-optimizations",
        action="store_true",
        help="do not build the indexes and summary tables after loading",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="green and yellow (44.7 million rows). Default: green only, much faster",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)

    def work() -> None:
        ensure_env_file()
        check_docker()
        start_database()
        prepare_and_load(CLEAN_DIR, database_url(), arguments.full)
        if not arguments.skip_optimizations:
            apply_optimizations(database_url())

    return console.run_cli(
        "MCO1 setup",
        "full: green and yellow" if arguments.full else "quick: green only",
        work,
        "Setup complete",
    )


def optimize() -> int:
    return console.run_cli(
        "MCO1 optimize",
        "indexes and summary tables",
        lambda: apply_optimizations(database_url()),
        "Optimizations ready",
    )


if __name__ == "__main__":
    sys.exit(main())
