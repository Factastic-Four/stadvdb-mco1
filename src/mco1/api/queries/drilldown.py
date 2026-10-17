from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import (
    FACT,
    TIP_PCT_SQL,
    Source,
    build_where,
    check_level,
    split_where,
)
from mco1.api.queries.summary import build_for_run, build_static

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
    "hour": {
        "label": "f.pickup_hour_key",
        "group_by": "f.pickup_hour_key",
    },
}

DEFAULT_LEVEL = "borough"
NEXT_LEVEL = {"borough": "zone", "zone": "hour", "hour": None}
COLUMNS = ["label", "trips", "avg_fare", "tip_pct"]
ZONE_COLUMNS = ["label", "location_key", "trips", "avg_fare", "tip_pct"]


def columns_for(level: str) -> list[str]:
    return ZONE_COLUMNS if level == "zone" else COLUMNS


def build_drilldown(level: str, filters: dict | None) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    spec = LEVELS[level]
    key = f"{spec['key']} AS location_key,\n               " if "key" in spec else ""
    query = f"""
        SELECT {spec["label"]} AS label,
               {key}COUNT(*) AS trips,
               ROUND(AVG(f.fare_amount), 2) AS avg_fare,
               {TIP_PCT_SQL} AS tip_pct
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        {where}
        GROUP BY {spec["group_by"]}
        ORDER BY trips DESC, label
    """
    return query, parameters


async def drilldown(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
    version: str | None = None,
) -> list[dict]:
    query, parameters = await build_for_run(
        connection,
        "drilldown",
        level,
        filters,
        build_drilldown,
        build_drilldown_rewrite,
        version=version,
    )
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()


REWRITE_LABELS = {
    "borough": "l.borough",
    "zone": "l.zone",
    "hour": "g.pickup_hour_key",
}
REWRITE_GROUPS = {
    "borough": "l.borough",
    "zone": "l.location_key, l.zone",
    "hour": "g.pickup_hour_key",
}


def build_drilldown_rewrite(
    level: str, filters: dict | None, source: Source = FACT
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    fact_where, dimension_where, parameters = split_where(filters)
    by_hour = level == "hour"
    needs_location = not by_hour or bool(dimension_where)
    inner_keys = ", ".join(
        (["f.pickup_hour_key"] if by_hour else [])
        + (["f.pickup_location_key"] if needs_location else [])
    )
    join = (
        "JOIN warehouse.dim_location AS l ON l.location_key = g.pickup_location_key"
        if needs_location
        else ""
    )
    key = "l.location_key AS location_key,\n           " if level == "zone" else ""
    query = f"""
        WITH g AS (
            SELECT {inner_keys},
                   {source.trips} AS trips,
                   {source.fare_sum} AS fare_sum,
                   {source.fare_count} AS fare_count,
                   {source.tip_sum} AS tip_sum,
                   {source.base_sum} AS base_sum
            FROM {source.table} AS f
            {fact_where}
            GROUP BY {inner_keys}
        )
        SELECT {REWRITE_LABELS[level]} AS label,
               {key}SUM(g.trips)::bigint AS trips,
               ROUND(SUM(g.fare_sum) / NULLIF(SUM(g.fare_count), 0), 2) AS avg_fare,
               ROUND(
                   100 * SUM(g.tip_sum) / NULLIF(SUM(g.base_sum), 0), 2
               ) AS tip_pct
        FROM g
        {join}
        {dimension_where}
        GROUP BY {REWRITE_GROUPS[level]}
        ORDER BY trips DESC, label
    """
    return query, parameters


def build_for_version(
    level: str, filters: dict | None, version: str | None = None
) -> tuple[str, dict]:
    return build_static(
        "drilldown", level, filters, build_drilldown, build_drilldown_rewrite, version
    )
