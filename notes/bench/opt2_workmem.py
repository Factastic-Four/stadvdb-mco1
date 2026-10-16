"""Optimization part 2: rollup index investigation and the work_mem experiment.

    uv run python notes/bench/opt2_workmem.py [index|workmem|proof|all]

Read-only. work_mem and enable_seqscan are changed with SET on this one
connection, so the server settings and the data stay as they are.
"""

import asyncio
import contextlib
import csv
import io
import os
import re
import statistics
import sys
import time
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import tuple_row

sys.path.insert(0, str(Path(__file__).resolve().parent))

import compare_versions  # noqa: E402
from mco1.api.queries import cardtip, rateshare, rollup  # noqa: E402

BENCH = Path(__file__).resolve().parent
PLANS = BENCH / "plans"
PROOFS = BENCH / "proofs"
CSV_FILE = BENCH / "opt2_workmem.csv"
WORK_MEM_SETTINGS = ["4MB", "64MB", "256MB"]
WARM_UP_RUNS = 1
TIMED_RUNS = 3
STATEMENT_TIMEOUT = "30min"
QUERIES = {
    "rate_share/month": ("rate_share", "month"),
    "rate_share/year": ("rate_share", "year"),
    "cardtip/borough_daytype": ("cardtip", "borough_daytype"),
}
BUILDERS = {
    "rate_share": (rateshare.build_rateshare, rateshare.build_rateshare_rewrite),
    "cardtip": (cardtip.build_cardtip, cardtip.build_cardtip_rewrite),
}
VERSIONS = ["original", "rewrite"]


def log(message: str) -> None:
    print(f"{time.strftime('%H:%M:%S')} {message}", flush=True)


def build(version: str, report: str, level: str) -> tuple[str, dict]:
    original, rewrite = BUILDERS[report]
    return (original if version == "original" else rewrite)(level, {})


async def explain(connection, sql: str, parameters: dict) -> list[str]:
    cursor = await connection.execute(f"EXPLAIN (ANALYZE, BUFFERS) {sql}", parameters)
    return [row[0] for row in await cursor.fetchall()]


async def set_setting(connection, name: str, value: str) -> None:
    await connection.execute(f"SET {name} = '{value}'")


def total_cost(plan: list[str]) -> str:
    match = re.search(r"cost=([\d.]+)\.\.([\d.]+)", plan[0])
    return match.group(2) if match else "?"


def execution_ms(plan: list[str]) -> str:
    for line in plan:
        if line.startswith("Execution Time"):
            return line.split(":")[1].strip()
    return "?"


def write_plan(path: Path, title: str, settings: str, sql: str, plan: list[str]) -> None:
    text = f"{title}\nsession settings: {settings}\n\n{sql.strip()}\n\n" + "\n".join(plan)
    path.write_text(text + "\n")


async def rollup_index_plans(connection) -> None:
    log("B: rollup/day, index version SQL, normal plan")
    sql, parameters = rollup.build_rollup_rewrite("day", {})
    normal = await explain(connection, sql, parameters)
    write_plan(
        PLANS / "opt2_rollup_index_normal.txt",
        "rollup/day, no filter, index version (rewrite SQL with the covering indexes present)",
        "defaults",
        sql,
        normal,
    )
    log(f"   normal: cost {total_cost(normal)}, {execution_ms(normal)}")
    await set_setting(connection, "enable_seqscan", "off")
    log("B: rollup/day with enable_seqscan = off")
    forced = await explain(connection, sql, parameters)
    await connection.execute("RESET enable_seqscan")
    write_plan(
        PLANS / "opt2_rollup_index_seqscan_off.txt",
        "rollup/day, no filter, index version, enable_seqscan = off",
        "enable_seqscan = off",
        sql,
        forced,
    )
    uses_index = any("ix_fact_trip_rollup" in line for line in forced)
    log(
        f"   forced: uses ix_fact_trip_rollup {uses_index}, cost {total_cost(forced)}, "
        f"{execution_ms(forced)}"
    )


async def time_query(connection, sql: str, parameters: dict) -> tuple[float, int]:
    start = time.perf_counter()
    cursor = await connection.execute(sql, parameters)
    rows = await cursor.fetchall()
    return (time.perf_counter() - start) * 1000, len(rows)


async def workmem_timings(connection) -> None:
    columns = ["query", "version", "work_mem", "run", "milliseconds", "row_count"]
    with open(CSV_FILE, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(columns)
        for work_mem in WORK_MEM_SETTINGS:
            await set_setting(connection, "work_mem", work_mem)
            for name, (report, level) in QUERIES.items():
                built = {v: build(v, report, level) for v in VERSIONS}
                for version in VERSIONS:
                    for _ in range(WARM_UP_RUNS):
                        await time_query(connection, *built[version])
                for run in range(1, TIMED_RUNS + 1):
                    for version in VERSIONS:
                        milliseconds, count = await time_query(connection, *built[version])
                        writer.writerow(
                            [name, version, work_mem, run, round(milliseconds, 3), count]
                        )
                        file.flush()
                medians = {
                    v: statistics.median(
                        float(r[4])
                        for r in csv.reader(open(CSV_FILE))
                        if r[0] == name and r[1] == v and r[2] == work_mem
                    )
                    for v in VERSIONS
                }
                log(
                    f"C: work_mem {work_mem} {name} "
                    + " ".join(f"{v} {ms:.0f}ms" for v, ms in medians.items())
                )
    await connection.execute("RESET work_mem")


async def spill_plans(connection) -> None:
    sql, parameters = build("rewrite", "rate_share", "month")
    for work_mem in ("4MB", "64MB"):
        await set_setting(connection, "work_mem", work_mem)
        log(f"C: EXPLAIN rate_share/month rewrite at {work_mem}")
        plan = await explain(connection, sql, parameters)
        write_plan(
            PLANS / f"opt2_workmem_rate_share_{work_mem.lower()}.txt",
            f"rate_share/month, no filter, rewrite, work_mem = {work_mem}",
            f"work_mem = {work_mem}",
            sql,
            plan,
        )
        spill = [
            line.strip()
            for line in plan
            if re.search(r"Batches|Disk|temp read|Sort Method", line)
        ]
        log(f"   {execution_ms(plan)}; " + " | ".join(spill))
    await connection.execute("RESET work_mem")


async def except_proof(connection) -> bool:
    await set_setting(connection, "work_mem", "64MB")
    buffer = io.StringIO()
    ok = True
    with contextlib.redirect_stdout(buffer):
        print("EXCEPT ALL proof, rate_share, session work_mem = 64MB")
        for level in rateshare.LEVELS:
            for set_name in compare_versions.FILTER_SETS:
                good = await compare_versions.compare(
                    connection, "rewrite", "rate_share", level, set_name
                )
                ok = ok and good
        print(f"\nresult: {'all identical' if ok else 'DIFFERENCES FOUND'}")
    await connection.execute("RESET work_mem")
    (PROOFS / "opt2_workmem_rate_share.txt").write_text(buffer.getvalue())
    log("proof: " + buffer.getvalue().strip().splitlines()[-1])
    return ok


async def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    load_dotenv()
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True, row_factory=tuple_row
    ) as connection:
        await connection.execute(f"SET statement_timeout = '{STATEMENT_TIMEOUT}'")
        if mode in ("index", "all"):
            await rollup_index_plans(connection)
        if mode in ("workmem", "all"):
            await workmem_timings(connection)
            await spill_plans(connection)
        if mode in ("proof", "all"):
            if not await except_proof(connection):
                return 1
    log("done")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
