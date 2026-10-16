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

COLUMNS = ["borough", "period", "rate_code", "trips", "share", "avg_fare"]
FILTERS = ("date_from", "date_to", "borough", "payment_type", "vendor", "taxi_type")
DEFAULT_LEVEL = "month"
NEXT_LEVEL = {"year": "month", "month": None}

LEVELS = {
    "year": {
        "period": "d.year::text",
        "period_columns": "d.year",
    },
    "month": {
        "period": "d.year::text || '-' || lpad(d.month::text, 2, '0')",
        "period_columns": "d.year, d.month",
    },
}


def build_rateshare(level: str, filters: dict | None) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    spec = LEVELS[level]
    period_columns = spec["period_columns"]
    query = f"""
        SELECT l.borough AS borough,
               {spec["period"]} AS period,
               r.rate_code_name AS rate_code,
               COUNT(*) AS trips,
               ROUND(
                   100.0 * COUNT(*)
                   / SUM(COUNT(*)) OVER (PARTITION BY l.borough, {period_columns}),
                   2
               ) AS share,
               ROUND(AVG(f.fare_amount), 2) AS avg_fare
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        JOIN warehouse.dim_date AS d ON d.date_key = f.pickup_date_key
        JOIN warehouse.dim_rate_code AS r ON r.rate_code_key = f.rate_code_key
        {where}
        GROUP BY l.borough, {period_columns}, r.rate_code_key, r.rate_code_name
        ORDER BY l.borough, {period_columns}, trips DESC, r.rate_code_name
    """
    return query, parameters


def sum_trips(rows: list[dict]) -> dict:
    return {"trips": sum(row["trips"] for row in rows)}


async def rateshare(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
) -> list[dict]:
    query, parameters = await build_for_run(
        connection,
        "rate_share",
        level,
        filters,
        build_rateshare,
        build_rateshare_rewrite,
    )
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()


SUMMARY_PERIOD = {
    "month": "g.year::text || '-' || lpad(g.month::text, 2, '0')",
    "year": "g.year::text",
}
SUMMARY_PERIOD_COLUMNS = {"month": "g.year, g.month", "year": "g.year"}
BOROUGH_KEYS = """f.pickup_location_key IN (
                SELECT b.location_key
                FROM warehouse.dim_location AS b
                WHERE b.borough = %(borough)s
            )"""


def build_rateshare_summary(
    level: str, filters: dict | None, source: Source
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    fact_where, _, parameters = split_where(filters)
    if "borough" in parameters:
        joiner = "AND" if fact_where else "WHERE"
        fact_where = f"{fact_where} {joiner} {BOROUGH_KEYS}"
    period_columns = SUMMARY_PERIOD_COLUMNS[level]
    inner_columns = LEVELS[level]["period_columns"]
    query = f"""
        WITH g AS (
            SELECT f.pickup_location_key,
                   f.rate_code_key,
                   {inner_columns},
                   {source.trips} AS trips,
                   {source.fare_sum} AS fare_sum,
                   {source.fare_count} AS fare_count
            FROM {source.table} AS f
            JOIN warehouse.dim_date AS d ON d.date_key = f.pickup_date_key
            {fact_where}
            GROUP BY f.pickup_location_key, f.rate_code_key, {inner_columns}
        )
        SELECT l.borough AS borough,
               {SUMMARY_PERIOD[level]} AS period,
               r.rate_code_name AS rate_code,
               SUM(g.trips)::bigint AS trips,
               ROUND(
                   100.0 * SUM(g.trips)
                   / SUM(SUM(g.trips)) OVER (PARTITION BY l.borough, {period_columns}),
                   2
               ) AS share,
               ROUND(SUM(g.fare_sum) / NULLIF(SUM(g.fare_count), 0), 2) AS avg_fare
        FROM g
        JOIN warehouse.dim_location AS l ON l.location_key = g.pickup_location_key
        JOIN warehouse.dim_rate_code AS r ON r.rate_code_key = g.rate_code_key
        GROUP BY l.borough, {period_columns}, r.rate_code_key, r.rate_code_name
        ORDER BY l.borough, {period_columns}, trips DESC, r.rate_code_name
    """
    return query, parameters


def build_rateshare_rewrite(
    level: str, filters: dict | None, source: Source = FACT
) -> tuple[str, dict]:
    if source.table != FACT.table:
        return build_rateshare_summary(level, filters, source)
    check_level(level, LEVELS)
    fact_where, dimension_where, parameters = split_where(filters)
    spec = LEVELS[level]
    period_columns = spec["period_columns"]
    query = f"""
        WITH g AS (
            SELECT f.pickup_location_key,
                   f.pickup_date_key,
                   f.rate_code_key,
                   {source.trips} AS trips,
                   {source.fare_sum} AS fare_sum,
                   {source.fare_count} AS fare_count
            FROM {source.table} AS f
            {fact_where}
            GROUP BY f.pickup_location_key, f.pickup_date_key, f.rate_code_key
        )
        SELECT l.borough AS borough,
               {spec["period"]} AS period,
               r.rate_code_name AS rate_code,
               SUM(g.trips)::bigint AS trips,
               ROUND(
                   100.0 * SUM(g.trips)
                   / SUM(SUM(g.trips)) OVER (PARTITION BY l.borough, {period_columns}),
                   2
               ) AS share,
               ROUND(SUM(g.fare_sum) / NULLIF(SUM(g.fare_count), 0), 2) AS avg_fare
        FROM g
        JOIN warehouse.dim_location AS l ON l.location_key = g.pickup_location_key
        JOIN warehouse.dim_date AS d ON d.date_key = g.pickup_date_key
        JOIN warehouse.dim_rate_code AS r ON r.rate_code_key = g.rate_code_key
        {dimension_where}
        GROUP BY l.borough, {period_columns}, r.rate_code_key, r.rate_code_name
        ORDER BY l.borough, {period_columns}, trips DESC, r.rate_code_name
    """
    return query, parameters


def build_for_version(level: str, filters: dict | None) -> tuple[str, dict]:
    return build_static(
        "rate_share", level, filters, build_rateshare, build_rateshare_rewrite
    )
