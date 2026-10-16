"""Save EXPLAIN (ANALYZE, BUFFERS) plans for one query version.

    uv run python notes/bench/save_plans.py original --tag s1 cardtip:borough_daytype

Plans go to notes/bench/plans/opt1_<tag>_<version>_<report>_<level>.txt,
with no filters.
"""

import asyncio
import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv

PLANS = Path(__file__).resolve().parent / "plans"
DEFAULT_TARGETS = [
    "cardtip:borough_daytype",
    "rollup:day",
    "rate_share:month",
    "pivot:zone",
    "drilldown:zone",
]


async def main(version: str, tag: str, targets: list[str]) -> None:
    load_dotenv()
    os.environ["MCO1_QUERY_VERSION"] = version
    from mco1.api import reports

    PLANS.mkdir(parents=True, exist_ok=True)
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        for target in targets:
            report, _, level = target.partition(":")
            sql, parameters = reports.REPORTS[report]["build"](level, {})
            cursor = await connection.execute(
                "EXPLAIN (ANALYZE, BUFFERS) " + sql, parameters
            )
            lines = [row[0] for row in await cursor.fetchall()]
            path = PLANS / f"opt1_{tag}_{version}_{report}_{level}.txt"
            path.write_text(
                f"-- version: {version}\n{sql}\n\n" + "\n".join(lines) + "\n"
            )
            print(f"wrote {path}")


if __name__ == "__main__":
    arguments = sys.argv[1:]
    tag = "s1"
    if "--tag" in arguments:
        position = arguments.index("--tag")
        tag = arguments[position + 1]
        del arguments[position : position + 2]
    asyncio.run(main(arguments[0], tag, arguments[1:] or DEFAULT_TARGETS))
