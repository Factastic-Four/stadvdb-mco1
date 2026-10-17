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

COLUMNS = ["row_type", "label", "trips", "revenue"]
DEFAULT_LEVEL = "month"
NEXT_LEVEL = {"year": "month", "month": "day", "day": None}

YEAR_LABEL = "CASE WHEN GROUPING(d.year) = 1 THEN 'All years' ELSE d.year::text END"
MONTH_LABEL = """CASE
               WHEN GROUPING(d.year) = 1 THEN 'All years'
               WHEN GROUPING(d.month) = 1 THEN d.year::text
               ELSE d.year::text || '-' || lpad(d.month::text, 2, '0')
           END"""
DAY_LABEL = """CASE
               WHEN GROUPING(d.year) = 1 THEN 'All years'
               WHEN GROUPING(d.month) = 1 THEN d.year::text
               WHEN GROUPING(d.day) = 1
                   THEN d.year::text || '-' || lpad(d.month::text, 2, '0')
               ELSE d.year::text || '-' || lpad(d.month::text, 2, '0')
                   || '-' || lpad(d.day::text, 2, '0')
           END"""

LEVELS = {
    "year": {
        "columns": ("d.year",),
        "label": YEAR_LABEL,
        "row_types": ("year", "grand_total"),
    },
    "month": {
        "columns": ("d.year", "d.month"),
        "label": MONTH_LABEL,
        "row_types": ("month", "year_total", "grand_total"),
    },
    "day": {
        "columns": ("d.year", "d.month", "d.day"),
        "label": DAY_LABEL,
        "row_types": ("day", "month_total", "year_total", "grand_total"),
    },
}


def row_type_sql(columns: tuple[str, ...], row_types: tuple[str, ...]) -> str:
    whens = " ".join(
        f"WHEN {(1 << position) - 1} THEN '{name}'"
        for position, name in enumerate(row_types)
    )
    return f"CASE GROUPING({', '.join(columns)}) {whens} END"


def build_rollup(level: str, filters: dict | None) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    spec = LEVELS[level]
    columns = ", ".join(spec["columns"])
    query = f"""
        SELECT {row_type_sql(spec["columns"], spec["row_types"])} AS row_type,
               {spec["label"]} AS label,
               COUNT(*) AS trips,
               SUM(f.total_amount) AS revenue
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        JOIN warehouse.dim_date AS d ON d.date_key = f.pickup_date_key
        {where}
        GROUP BY ROLLUP ({columns})
        HAVING COUNT(*) > 0
        ORDER BY {columns}
    """
    return query, parameters


def grand_totals(rows: list[dict]) -> dict:
    grand = [row for row in rows if row["row_type"] == "grand_total"]
    if not grand:
        return {"trips": 0, "revenue": 0}
    return {"trips": grand[0]["trips"], "revenue": grand[0]["revenue"]}


async def rollup(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
    version: str | None = None,
) -> list[dict]:
    query, parameters = await build_for_run(
        connection,
        "rollup",
        level,
        filters,
        build_rollup,
        build_rollup_rewrite,
        version=version,
    )
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()


def build_rollup_rewrite(
    level: str, filters: dict | None, source: Source = FACT
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    fact_where, dimension_where, parameters = split_where(filters)
    spec = LEVELS[level]
    columns = ", ".join(spec["columns"])
    needs_location = bool(dimension_where)
    inner_keys = "f.pickup_date_key" + (
        ", f.pickup_location_key" if needs_location else ""
    )
    location_join = (
        "JOIN warehouse.dim_location AS l ON l.location_key = g.pickup_location_key"
        if needs_location
        else ""
    )
    query = f"""
        WITH g AS (
            SELECT {inner_keys},
                   {source.trips} AS trips,
                   {source.total_sum} AS revenue
            FROM {source.table} AS f
            {fact_where}
            GROUP BY {inner_keys}
        )
        SELECT {row_type_sql(spec["columns"], spec["row_types"])} AS row_type,
               {spec["label"]} AS label,
               SUM(g.trips)::bigint AS trips,
               SUM(g.revenue) AS revenue
        FROM g
        JOIN warehouse.dim_date AS d ON d.date_key = g.pickup_date_key
        {location_join}
        {dimension_where}
        GROUP BY ROLLUP ({columns})
        HAVING SUM(g.trips) > 0
        ORDER BY {columns}
    """
    return query, parameters


def build_for_version(
    level: str, filters: dict | None, version: str | None = None
) -> tuple[str, dict]:
    return build_static(
        "rollup", level, filters, build_rollup, build_rollup_rewrite, version
    )
