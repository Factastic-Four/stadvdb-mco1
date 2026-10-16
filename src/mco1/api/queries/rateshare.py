from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import build_where, check_level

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
    query, parameters = build_rateshare(level, filters)
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()
