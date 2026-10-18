from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import build_where, check_level

# TEMPLATE for a new report. Copy this file, rename it, then register the
# report in REPORTS in api/reports.py (an example entry is there as a comment).
#
# The pattern every report follows:
#   1. LEVELS: one entry per level. Column names cannot be bound parameters,
#      so each level's SQL is written here and picked by name. Anything not
#      listed is rejected with ValueError (the API turns that into HTTP 400).
#   2. build_*: check the level, build the WHERE from the filters, return
#      (query, parameters). User values are ALWAYS bound parameters.
#   3. an async function that runs the query and returns a list of dict rows.
#
# This example counts trips by borough or by payment type.
LEVELS = {
    "borough": {
        "label": "l.borough",
        "join": "",
        "group_by": "l.borough",
    },
    "payment_type": {
        "label": "p.payment_type_name",
        "join": "JOIN warehouse.dim_payment_type AS p"
        " ON p.payment_type_key = f.payment_type_key",
        "group_by": "p.payment_type_name",
    },
}

DEFAULT_LEVEL = "borough"


def build_template(
    level: str, filters: dict | None, version: str | None = None
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    spec = LEVELS[level]
    # build_where filters on alias "l" (dim_location) and "f" (fact_trip),
    # so every report joins both under those names.
    query = f"""
        SELECT {spec["label"]} AS label,
               COUNT(*) AS trips
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        {spec["join"]}
        {where}
        GROUP BY {spec["group_by"]}
        ORDER BY trips DESC, label
    """
    return query, parameters


async def template(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
    version: str | None = None,
) -> list[dict]:
    query, parameters = build_template(level, filters)
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()
