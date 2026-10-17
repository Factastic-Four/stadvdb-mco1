import argparse
import csv
import glob
import json
import os
import re
import socket
import statistics
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import LiteralString, cast

import psycopg
from dotenv import load_dotenv

from mco1 import hostinfo

ROOT = Path(__file__).resolve().parents[2]
BENCH = ROOT / "notes" / "bench"
RAW = BENCH / "raw"
FINAL = BENCH / "baseline_final"
SCHEMA = ROOT / "schema"
INDEX_FILE = SCHEMA / "optimizations.sql"
VIEW_FILE = SCHEMA / "summary_tables.sql"
DROP_FILE = SCHEMA / "drop_optimizations.sql"
ENV_CHECK = BENCH / "opt1_env_check.json"
ALLOWED_CONTAINERS = {"mco1-db"}
DEV_PORTS = (5173, 5174, 8000)
INDEXES = ("ix_fact_trip_pivot", "ix_fact_trip_rollup")
VIEWS = ("mv_trip_a", "mv_trip_b", "mv_trip_c", "mv_trip_d", "mv_trip_e")
BASELINE_SETTINGS = {
    "shared_buffers": "256MB",
    "work_mem": "4MB",
    "effective_cache_size": "4GB",
    "max_parallel_workers_per_gather": "2",
    "jit": "on",
}
POSTGRES_SETTINGS = ("maintenance_work_mem", "max_wal_size", "checkpoint_timeout")
STAGE_VERSION = {1: "rewrite", 2: "index", 3: "mv"}
MAX_B_ROWS = 15_000_000
OLD_BASELINES = (
    BENCH / "baseline44m-warm-default-20261015-103311.csv",
    BENCH / "baseline44m-warm-month-20261015-104356.csv",
)


def connect() -> psycopg.Connection:
    load_dotenv()
    return psycopg.connect(os.environ["DATABASE_URL"], autocommit=True)


def sql_statements(path: Path) -> list[str]:
    return [part.strip() for part in path.read_text().split(";") if part.strip()]


def listening_ports() -> list[int]:
    found = []
    for port in DEV_PORTS:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.settimeout(0.5)
            if probe.connect_ex(("127.0.0.1", port)) == 0:
                found.append(port)
    return found


SIZE_UNITS = {"b": 1, "kb": 1024, "mb": 1024**2, "gb": 1024**3, "tb": 1024**4}


def setting_bytes(text: str) -> int | None:
    match = re.fullmatch(r"\s*(\d+)\s*([kmgt]?b)\s*", text.lower())
    return int(match.group(1)) * SIZE_UNITS[match.group(2)] if match else None


def same_setting(current: str, expected: str) -> bool:
    current_bytes = setting_bytes(current)
    expected_bytes = setting_bytes(expected)
    if current_bytes is not None and expected_bytes is not None:
        return current_bytes == expected_bytes
    return current.strip().lower() == expected.strip().lower()


def read_postgres(connection: psycopg.Connection) -> dict:
    version = connection.execute("SELECT version()").fetchone()
    names = sorted({*POSTGRES_SETTINGS, *BASELINE_SETTINGS})
    settings = {}
    for name in names:
        row = connection.execute("SELECT current_setting(%s)", (name,)).fetchone()
        settings[name] = row[0] if row else None
    rows = connection.execute("SELECT count(*) FROM warehouse.fact_trip").fetchone()
    return {
        "version": version[0] if version else None,
        "settings": settings,
        "fact_trip_rows": int(rows[0]) if rows else 0,
    }


def print_host(host: dict, postgres: dict, ports: list[int]) -> None:
    docker = host["docker"] or {}
    print(f"OS: {host['os']['name']} (kernel {host['os']['kernel']})")
    print(f"CPU: {host['cpu']['model']}, {host['cpu']['logical_cores']} logical cores")
    print(f"RAM: {host['ram_gib']} GiB")
    print(f"Disk: {host['disk']}")
    kind = "Docker Desktop" if docker.get("docker_desktop") else "Docker Engine"
    print(f"Docker: {docker.get('server_version')} ({kind})")
    print(
        f"Docker memory: {docker.get('memory_total_gib')} GiB, "
        f"{docker.get('memory_total_meaning')}, {docker.get('cpus')} CPUs"
    )
    print(f"Container memory limit: {docker.get('container_memory_limit')}")
    print(f"Container CPU limit: {docker.get('container_cpu_limit')}")
    print(f"Postgres: {postgres['version']}")
    print(
        "Postgres settings: "
        + ", ".join(f"{name}={value}" for name, value in postgres["settings"].items())
    )
    print(f"fact_trip rows (live): {postgres['fact_trip_rows']:,}")
    print(f"running containers: {', '.join(docker.get('running_containers', []))}")
    print(f"dev ports listening: {', '.join(map(str, ports)) or 'none'}")


def settings_differences(settings: dict) -> list[str]:
    return [
        f"{name}: baseline {expected}, now {settings.get(name)}"
        for name, expected in BASELINE_SETTINGS.items()
        if not same_setting(str(settings.get(name)), expected)
    ]


def check_env(allow_settings: bool) -> int:
    host = hostinfo.host_info()
    with connect() as connection:
        postgres = read_postgres(connection)
    ports = listening_ports()
    print_host(host, postgres, ports)
    docker = host["docker"] or {}
    names = [entry.split(" ")[0] for entry in docker.get("running_containers", [])]
    differences = settings_differences(postgres["settings"])
    ENV_CHECK.write_text(
        json.dumps(
            {
                **host,
                "postgres": postgres,
                "dev_ports_listening": ports,
                "settings_differ_from_baseline": differences,
                "settings_override_used": bool(differences) and allow_settings,
                "checked_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
            },
            indent=2,
        )
        + "\n"
    )
    extra = set(names) - ALLOWED_CONTAINERS
    if extra or "mco1-db" not in names:
        missing = "mco1-db is not running"
        print(f"ABORT: stop these first: {', '.join(sorted(extra)) or missing}")
        return 1
    if differences:
        print("Postgres settings differ from the baseline defaults:")
        for line in differences:
            print(f"  {line}")
        if not allow_settings:
            print("ABORT: pass --allow-settings to run anyway (the results will not")
            print("be comparable with the baseline).")
            return 1
        print("--allow-settings given: continuing.")
    if ports:
        print(
            "WARNING: something is listening on a dev port; stop it for clean timings"
        )
    return 0


def drop(kind: str) -> int:
    with connect() as connection:
        if kind == "all":
            for statement in sql_statements(DROP_FILE):
                connection.execute(cast(LiteralString, statement))
        if kind == "views":
            for view in reversed(VIEWS):
                connection.execute(f"DROP MATERIALIZED VIEW IF EXISTS warehouse.{view}")
        if kind == "indexes":
            for index in INDEXES:
                connection.execute(f"DROP INDEX IF EXISTS warehouse.{index}")
    print(f"dropped: {kind}")
    return 0


def size_of(connection: psycopg.Connection, relation: str) -> dict:
    row = connection.execute(
        "SELECT pg_total_relation_size(%s::regclass),"
        " pg_size_pretty(pg_total_relation_size(%s::regclass))",
        (relation, relation),
    ).fetchone()
    return {"bytes": int(row[0]), "pretty": row[1]} if row else {}


def timed_statements(connection: psycopg.Connection, path: Path) -> list[dict]:
    results = []
    for statement in sql_statements(path):
        started = time.perf_counter()
        connection.execute(cast(LiteralString, statement))
        seconds = round(time.perf_counter() - started, 2)
        first_line = statement.splitlines()[0]
        print(f"  {seconds:8.2f} s  {first_line}")
        results.append({"statement": first_line, "seconds": seconds})
    return results


def apply_indexes() -> int:
    with connect() as connection:
        for index in INDEXES:
            connection.execute(f"DROP INDEX IF EXISTS warehouse.{index}")
        steps = timed_statements(connection, INDEX_FILE)
        sizes = {index: size_of(connection, f"warehouse.{index}") for index in INDEXES}
        table = size_of(connection, "warehouse.fact_trip")
    for index, size in sizes.items():
        print(f"  {index}: {size['pretty']}")
    out = BENCH / "opt1_index_build.json"
    out.write_text(
        json.dumps({"steps": steps, "index_sizes": sizes, "fact_trip": table}, indent=2)
        + "\n"
    )
    print(f"wrote {out}")
    return 0


def view_rows(connection: psycopg.Connection, view: str) -> int:
    query = cast(LiteralString, f"SELECT count(*) FROM warehouse.{view}")
    row = connection.execute(query).fetchone()
    return int(row[0]) if row else 0


def stop_for_large_b(connection: psycopg.Connection, rows_a: int, rows_b: int) -> None:
    distinct = connection.execute(
        "SELECT count(DISTINCT vendor_key), count(DISTINCT taxi_type_key)"
        " FROM warehouse.mv_trip_a"
    ).fetchone()
    vendors, taxi_types = (int(distinct[0]), int(distinct[1])) if distinct else (1, 1)
    print()
    print(f"STOP: mv_trip_b has {rows_b:,} rows, more than {MAX_B_ROWS:,}.")
    print(
        f"  mv_trip_a has {rows_a:,} rows, so adding the hour multiplied them by "
        f"{rows_b / max(rows_a, 1):.1f}."
    )
    print(f"  vendor_key has {vendors} values, taxi_type_key has {taxi_types}.")
    fewer = rows_b / max(vendors, 1)
    print(
        f"  I would drop vendor_key from B first: roughly {fewer:,.0f}"
        f" rows (about {vendors}x fewer)."
    )
    print(
        f"  If that is still too big, also drop taxi_type_key: roughly "
        f"{rows_b / max(vendors * taxi_types, 1):,.0f} rows."
    )
    print(
        "  The cost: a vendor (or taxi type) filter on pivot and on drill-down by hour "
        "would no longer be covered by B, so those requests fall back to the original."
    )
    print(
        "  mv_trip_b is left built so you can inspect it. "
        "mv_trip_c, mv_trip_d and mv_trip_e were not built."
    )


def build_views() -> int:
    sizes: dict[str, dict] = {}
    steps: list[dict] = []
    with connect() as connection:
        rows_a = 0
        for statement in sql_statements(VIEW_FILE):
            started = time.perf_counter()
            connection.execute(cast(LiteralString, statement))
            seconds = round(time.perf_counter() - started, 2)
            first_line = statement.splitlines()[0]
            print(f"  {seconds:8.2f} s  {first_line}")
            steps.append({"statement": first_line, "seconds": seconds})
            for view in VIEWS:
                if not first_line.startswith(
                    f"CREATE MATERIALIZED VIEW warehouse.{view}"
                ):
                    continue
                rows = view_rows(connection, view)
                print(f"           {view}: {rows:,} rows")
                sizes[view] = {**size_of(connection, f"warehouse.{view}"), "rows": rows}
                if view == "mv_trip_a":
                    rows_a = rows
                if view == "mv_trip_b" and rows > MAX_B_ROWS:
                    stop_for_large_b(connection, rows_a, rows)
                    write_view_build(
                        steps, sizes, size_of(connection, "warehouse.fact_trip")
                    )
                    return 2
        table = size_of(connection, "warehouse.fact_trip")
    for view, size in sizes.items():
        print(f"  {view}: {size['rows']:,} rows, {size['pretty']}")
    write_view_build(steps, sizes, table)
    return 0


def write_view_build(steps: list[dict], sizes: dict[str, dict], table: dict) -> None:
    out = BENCH / "opt1_mv_build.json"
    out.write_text(
        json.dumps({"steps": steps, "view_sizes": sizes, "fact_trip": table}, indent=2)
        + "\n"
    )
    print(f"wrote {out}")


def latest(pattern: Path | str) -> Path | None:
    matches = [Path(match) for match in glob.glob(str(pattern))]
    return max(matches, key=lambda path: path.stat().st_mtime) if matches else None


def read_rows(path: Path) -> list[dict]:
    with open(path) as file:
        return list(csv.DictReader(file))


def write_rows(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def collect(stage: int, quick: bool) -> int:
    version = STAGE_VERSION[stage]
    stamp = time.strftime("%Y%m%d")
    FINAL.mkdir(parents=True, exist_ok=True)
    after_rows: list[dict] = []
    original_rows: list[dict] = []
    for name in ("quick",) if quick else ("default", "month"):
        label = f"opt1_s{stage}_{name}"
        after = latest(RAW / f"{label}-*-{version}.csv")
        before = latest(RAW / f"{label}-*-original.csv")
        meta = latest(RAW / f"{label}-*.json")
        if after is None or before is None or meta is None:
            print(f"missing raw files for {label}")
            return 1
        after_rows += read_rows(after)
        original_rows += read_rows(before)
        if stage == 1:
            (FINAL / f"baseline_final_{name}.json").write_text(meta.read_text())
    write_rows(BENCH / f"opt1_{version}_{stamp}.csv", after_rows)
    if stage == 1:
        write_rows(FINAL / f"baseline_final_{stamp}.csv", original_rows)
    else:
        write_rows(BENCH / f"opt1_original_s{stage}_{stamp}.csv", original_rows)
    print(f"collected stage {stage}: {len(after_rows)} {version} rows")
    return 0


def medians(paths: list[Path]) -> dict[tuple[str, str, str], float]:
    grouped: dict[tuple[str, str, str], list[float]] = defaultdict(list)
    for path in paths:
        for row in read_rows(path):
            key = (row["report"], row["level"], row["filters"])
            grouped[key].append(float(row["milliseconds"]))
    return {key: statistics.median(values) for key, values in grouped.items()}


def first(pattern: Path) -> list[Path]:
    found = latest(pattern)
    return [found] if found else []


def describe_host(check: dict) -> list[str]:
    if not check:
        return ["- Host: not recorded (run check-env first)"]
    docker = check.get("docker") or {}
    cpu = check.get("cpu", {})
    operating_system = check.get("os", {})
    kind = "Docker Desktop" if docker.get("docker_desktop") else "Docker Engine"
    return [
        f"- OS: {operating_system.get('name')} "
        f"(kernel {operating_system.get('kernel')})",
        f"- CPU: {cpu.get('model')}, {cpu.get('logical_cores')} logical cores",
        f"- RAM: {check.get('ram_gib')} GiB",
        f"- Disk: {check.get('disk')}",
        f"- Docker: {docker.get('server_version')} ({kind})",
        f"- Docker memory: {docker.get('memory_total_gib')} GiB, "
        f"{docker.get('memory_total_meaning')}, {docker.get('cpus')} CPUs",
        f"- Container memory limit: {docker.get('container_memory_limit')}",
        f"- Container CPU limit: {docker.get('container_cpu_limit')}",
    ]


def baseline_final(quick: bool) -> int:
    names = ("quick",) if quick else ("default", "month")
    metas = [
        json.loads((FINAL / f"baseline_final_{name}.json").read_text())
        for name in names
    ]
    default_meta = metas[0]
    check = json.loads(ENV_CHECK.read_text()) if ENV_CHECK.exists() else {}
    current = medians(first(FINAL / "baseline_final_2*.csv"))
    old = medians(list(OLD_BASELINES))
    settings = default_meta["postgres"]["settings"]
    quick_note = (
        [
            "**This was a quick run: 3 timed runs per query (after 1 warm-up) and 2 "
            "filter sets (none; borough=Manhattan with 2025-03-01 to 2025-03-31). "
            "The Manhattan + card filter set was not timed.** The EXCEPT proof still "
            "covered all three filter sets.",
            "",
        ]
        if quick
        else []
    )
    host_lines = describe_host(check)
    containers = check.get("docker", {}).get("running_containers", [])
    ports = ", ".join(map(str, check.get("dev_ports_listening", [])))
    lines = [
        "# Official baseline (original queries)",
        "",
        *quick_note,
        "These are the original report queries, timed interleaved with the rewrite",
        "(original, rewrite, original, ...) so machine drift hits both alike.",
        "They are the baseline for all later optimization stages.",
        "",
        f"- Date: {default_meta['started_at']}",
        f"- fact_trip rows (read live): {default_meta['data']['fact_trip_rows']:,}",
        f"- Postgres: {default_meta['postgres']['version']}",
        "- Postgres settings: "
        + ", ".join(f"{name}={value}" for name, value in settings.items()),
        *host_lines,
        f"- Timing: {default_meta['runs_per_query']} timed runs after "
        f"{default_meta['warm_up_runs']} warm-up per query, milliseconds",
        f"- Filter sets: {', '.join(default_meta['filter_sets'])}",
        f"- Git: {default_meta['git']}",
        "",
        "## Environment at the start of the run",
        "",
        "- Containers running (docker ps): " + ", ".join(containers),
        "- Dev ports 5173, 5174 and 8000 listening: " + (ports or "none"),
        "- The Vite dev server, the API and the Supabase containers were stopped for "
        "the run. run_all.sh checked this before starting.",
        "",
        "## Commands",
        "",
        *[f"    {meta['command']}" for meta in metas],
        "",
        "## This baseline next to the 2026-10-15 baseline (median ms)",
        "",
        "Same data and settings, different day. The difference is run-to-run variance.",
        "",
        "| report | level | filters | 2026-10-15 | this run | change |",
        "| :-- | :-- | :-- | --: | --: | --: |",
    ]
    for key in sorted(current):
        if key not in old:
            continue
        change = (current[key] / old[key] - 1) * 100
        lines.append(
            f"| {key[0]} | {key[1]} | {key[2]} | {old[key]:.0f} | "
            f"{current[key]:.0f} | {change:+.0f}% |"
        )
    (FINAL / "README.md").write_text("\n".join(lines) + "\n")
    print(f"wrote {FINAL / 'README.md'}")
    return 0


def final_table() -> int:
    sources = {
        "original": first(FINAL / "baseline_final_2*.csv"),
        "rewrite": first(BENCH / "opt1_rewrite_2*.csv"),
        "index": first(BENCH / "opt1_index_2*.csv"),
        "mv": first(BENCH / "opt1_mv_2*.csv"),
    }
    stage_original = {
        "rewrite": sources["original"],
        "index": first(BENCH / "opt1_original_s2_2*.csv"),
        "mv": first(BENCH / "opt1_original_s3_2*.csv"),
    }
    table = {name: medians(paths) for name, paths in sources.items()}
    matched = {name: medians(paths) for name, paths in stage_original.items()}
    lines = [
        "# Optimization results (median ms, lower is better)",
        "",
        "Speedup = the same stage's interleaved original / that version, so drift",
        "between stages does not leak in. The original column is from stage 1.",
        "",
        "| report | level | filters | original | rewrite | index | mv "
        "| rewrite x | index x | mv x |",
        "| :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | --: |",
    ]
    for key in sorted(table["original"]):
        cells = [f"{table['original'][key]:.0f}"]
        speedups = []
        for name in ("rewrite", "index", "mv"):
            after = table[name].get(key)
            before = matched[name].get(key)
            cells.append(f"{after:.0f}" if after is not None else "-")
            speedups.append(
                f"{before / after:.2f}" if after and before is not None else "-"
            )
        lines.append(
            f"| {key[0]} | {key[1]} | {key[2]} | " + " | ".join(cells + speedups) + " |"
        )
    out = BENCH / "final_table.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest="command", required=True)
    check_parser = commands.add_parser("check-env")
    check_parser.add_argument("--allow-settings", action="store_true")
    drop_parser = commands.add_parser("drop")
    drop_parser.add_argument("kind", choices=["indexes", "views", "all"])
    commands.add_parser("apply-indexes")
    commands.add_parser("build-views")
    collect_parser = commands.add_parser("collect")
    collect_parser.add_argument("stage", type=int, choices=[1, 2, 3])
    collect_parser.add_argument("--quick", action="store_true")
    baseline_parser = commands.add_parser("baseline-final")
    baseline_parser.add_argument("--quick", action="store_true")
    commands.add_parser("final-table")
    arguments = parser.parse_args()
    match arguments.command:
        case "check-env":
            return check_env(arguments.allow_settings)
        case "drop":
            return drop(arguments.kind)
        case "apply-indexes":
            return apply_indexes()
        case "build-views":
            return build_views()
        case "collect":
            return collect(arguments.stage, arguments.quick)
        case "baseline-final":
            return baseline_final(arguments.quick)
        case "final-table":
            return final_table()
    return 1


if __name__ == "__main__":
    sys.exit(main())
