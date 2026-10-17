from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import (
    FACT,
    Source,
    build_where,
    check_level,
    split_where,
)
from mco1.api.queries.summary import build_for_run, build_static

HOURS = range(24)
HOUR_COLUMNS = [f"h{hour:02d}" for hour in HOURS]
COLUMNS = ["label", "location_key", *HOUR_COLUMNS, "total"]
BOROUGH_COLUMNS = ["label", *HOUR_COLUMNS, "total"]


def columns_for(level: str) -> list[str]:
    return COLUMNS if level == "zone" else BOROUGH_COLUMNS


HOUR_SELECT = ",\n               ".join(
    f"COUNT(*) FILTER (WHERE f.pickup_hour_key = {hour}) AS h{hour:02d}"
    for hour in HOURS
)

LEVELS = {
    "borough": {
        "label": "l.borough",
        "group_by": "l.borough",
    },
    "zone": {
        "label": "l.zone",
        "key": "l.location_key",
        "group_by": "l.location_key, l.zone",
    },
}

DEFAULT_LEVEL = "borough"
NEXT_LEVEL = {"zone": None, "borough": "zone"}


def build_pivot(level: str, filters: dict | None) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    spec = LEVELS[level]
    key = f"{spec['key']} AS location_key,\n               " if "key" in spec else ""
    query = f"""
        SELECT {spec["label"]} AS label,
               {key}{HOUR_SELECT},
               COUNT(*) AS total
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        {where}
        GROUP BY {spec["group_by"]}
        ORDER BY total DESC, label
    """
    return query, parameters


def column_totals(rows: list[dict]) -> dict:
    return {name: sum(row[name] for row in rows) for name in [*HOUR_COLUMNS, "total"]}


async def pivot(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
    version: str | None = None,
) -> list[dict]:
    query, parameters = await build_for_run(
        connection,
        "pivot",
        level,
        filters,
        build_pivot,
        build_pivot_rewrite,
        version=version,
    )
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()


REWRITE_HOUR_SELECT = ",\n               ".join(
    "COALESCE(SUM(g.trips) FILTER (WHERE g.pickup_hour_key = "
    f"{hour}), 0)::bigint AS h{hour:02d}"
    for hour in HOURS
)


def build_pivot_rewrite(
    level: str, filters: dict | None, source: Source = FACT
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    fact_where, dimension_where, parameters = split_where(filters)
    spec = LEVELS[level]
    key = "l.location_key AS location_key,\n               " if "key" in spec else ""
    query = f"""
        WITH g AS (
            SELECT f.pickup_location_key,
                   f.pickup_hour_key,
                   {source.trips} AS trips
            FROM {source.table} AS f
            {fact_where}
            GROUP BY f.pickup_location_key, f.pickup_hour_key
        )
        SELECT {spec["label"]} AS label,
               {key}{REWRITE_HOUR_SELECT},
               SUM(g.trips)::bigint AS total
        FROM g
        JOIN warehouse.dim_location AS l ON l.location_key = g.pickup_location_key
        {dimension_where}
        GROUP BY {spec["group_by"]}
        ORDER BY total DESC, label
    """
    return query, parameters


def build_for_version(
    level: str, filters: dict | None, version: str | None = None
) -> tuple[str, dict]:
    return build_static(
        "pivot", level, filters, build_pivot, build_pivot_rewrite, version
    )
