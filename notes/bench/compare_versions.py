"""Prove a query version returns exactly what the original queries return.

    uv run python notes/bench/compare_versions.py [rewrite|index|mv]

For every report, level and filter set it runs both versions and compares them
with EXCEPT ALL in both directions (so duplicates count), then compares the two
ordered row lists, the column names and the column types.
"""

import asyncio
import os
import sys
from datetime import date

import psycopg
from dotenv import load_dotenv
from psycopg.rows import tuple_row

from mco1.api.queries import cardtip, drilldown, pivot, rateshare, rollup
from mco1.api.queries.common import view_source
from mco1.api.queries.summary import choose_static

PAIRS = {
    "drilldown": (drilldown.build_drilldown, drilldown.build_drilldown_rewrite),
    "pivot": (pivot.build_pivot, pivot.build_pivot_rewrite),
    "rollup": (rollup.build_rollup, rollup.build_rollup_rewrite),
    "cardtip": (cardtip.build_cardtip, cardtip.build_cardtip_rewrite),
    "rate_share": (rateshare.build_rateshare, rateshare.build_rateshare_rewrite),
}
LEVELS = {
    "drilldown": drilldown.LEVELS,
    "pivot": pivot.LEVELS,
    "rollup": rollup.LEVELS,
    "cardtip": cardtip.LEVELS,
    "rate_share": rateshare.LEVELS,
}
FILTER_SETS = {
    "none": {},
    "manhattan+card": {"borough": "Manhattan", "payment_type": 1},
    "manhattan+march": {
        "borough": "Manhattan",
        "date_from": date(2025, 3, 1),
        "date_to": date(2025, 3, 31),
    },
}

DIFFERENCE = """
    WITH a AS MATERIALIZED ({original}),
         b AS MATERIALIZED ({rewrite})
    SELECT 'original minus rewrite' AS side, count(*) AS rows
    FROM (SELECT * FROM a EXCEPT ALL SELECT * FROM b) AS x
    UNION ALL
    SELECT 'rewrite minus original', count(*)
    FROM (SELECT * FROM b EXCEPT ALL SELECT * FROM a) AS y
"""


def build_version(version: str, report: str, level: str, filters: dict):
    """(sql, parameters, source name) the given version runs."""
    _, build_rewrite = PAIRS[report]
    if version in ("rewrite", "index"):
        sql, parameters = build_rewrite(level, filters)
        return sql, parameters, "fact_trip"
    view = choose_static(report, level, filters)
    if view is None:
        return *PAIRS[report][0](level, filters), "fact_trip (fallback)"
    sql, parameters = build_rewrite(level, filters, source=view_source(view))
    return sql, parameters, view.split(".")[1]


async def compare(
    connection, version: str, report: str, level: str, set_name: str
) -> bool:
    build_original, _ = PAIRS[report]
    filters = FILTER_SETS[set_name]
    original, original_parameters = build_original(level, filters)
    rewrite, rewrite_parameters, source = build_version(version, report, level, filters)
    if original_parameters != rewrite_parameters:
        print(f"  parameters differ: {original_parameters} vs {rewrite_parameters}")
        return False
    cursor = await connection.execute(
        DIFFERENCE.format(original=original, rewrite=rewrite), original_parameters
    )
    differences = {side: count for side, count in await cursor.fetchall()}

    first = await connection.execute(original, original_parameters)
    original_rows = await first.fetchall()
    original_columns = [(c.name, c.type_code) for c in first.description or []]
    second = await connection.execute(rewrite, rewrite_parameters)
    rewrite_rows = await second.fetchall()
    rewrite_columns = [(c.name, c.type_code) for c in second.description or []]

    same_order = original_rows == rewrite_rows
    same_columns = original_columns == rewrite_columns
    ok = (
        all(count == 0 for count in differences.values())
        and same_order
        and same_columns
        and len(original_rows) == len(rewrite_rows)
    )
    print(
        f"{'OK  ' if ok else 'FAIL'} {report}/{level} [{set_name}] from {source} "
        f"rows {len(original_rows)}={len(rewrite_rows)}  "
        f"orig-rewrite {differences['original minus rewrite']}  "
        f"rewrite-orig {differences['rewrite minus original']}  "
        f"order {'same' if same_order else 'DIFFERENT'}  "
        f"columns {'same' if same_columns else 'DIFFERENT'}"
    )
    return ok


async def main() -> int:
    version = sys.argv[1] if len(sys.argv) > 1 else "rewrite"
    load_dotenv()
    failures = 0
    total = 0
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True, row_factory=tuple_row
    ) as connection:
        for report in PAIRS:
            for level in LEVELS[report]:
                for set_name in FILTER_SETS:
                    total += 1
                    if not await compare(connection, version, report, level, set_name):
                        failures += 1
    print(f"\n{version}: {total - failures} of {total} identical, {failures} different")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
