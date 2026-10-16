from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import TIP_PCT_SQL, build_where, check_level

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
) -> list[dict]:
    query, parameters = build_drilldown(level, filters)
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()
