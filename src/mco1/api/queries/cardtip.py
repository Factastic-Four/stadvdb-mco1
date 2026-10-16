from typing import LiteralString, cast

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import build_where, check_level

CARD_PAYMENT_NAME = "Credit card"
NOT_RECORDED = "Not recorded"

LEVELS = {"borough_daytype": {}}
DEFAULT_LEVEL = "borough_daytype"
NEXT_LEVEL = {"borough_daytype": None}
FILTERS = ("date_from", "date_to", "borough", "taxi_type")
COLUMNS = ["row_type", "borough", "day_type", "trips", "tips", "tip_pct"]

QUERY = """
    WITH card_trips AS (
        SELECT COALESCE(l.borough, %(not_recorded)s) AS borough,
               d.is_weekend,
               f.tip_amount,
               f.total_amount
        FROM warehouse.fact_trip AS f
        JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key
        JOIN warehouse.dim_date AS d ON d.date_key = f.pickup_date_key
        JOIN warehouse.dim_payment_type AS p
            ON p.payment_type_key = f.payment_type_key
           AND p.payment_type_name = %(card_name)s
        {where}
    )
    SELECT CASE GROUPING(borough, is_weekend)
               WHEN 0 THEN 'borough_daytype'
               WHEN 1 THEN 'borough_total'
               WHEN 2 THEN 'daytype_total'
               ELSE 'grand_total'
           END AS row_type,
           CASE WHEN GROUPING(borough) = 1 THEN 'All boroughs' ELSE borough END
               AS borough,
           CASE
               WHEN GROUPING(is_weekend) = 1 THEN 'All days'
               WHEN is_weekend THEN 'Weekend'
               ELSE 'Weekday'
           END AS day_type,
           COUNT(*) AS trips,
           SUM(tip_amount) AS tips,
           ROUND(
               100 * SUM(tip_amount) / NULLIF(SUM(total_amount - tip_amount), 0), 2
           ) AS tip_pct
    FROM card_trips
    GROUP BY CUBE (borough, is_weekend)
    HAVING COUNT(*) > 0
    ORDER BY GROUPING(borough), borough, GROUPING(is_weekend), is_weekend
"""


def build_cardtip(level: str, filters: dict | None) -> tuple[str, dict]:
    check_level(level, LEVELS)
    where, parameters = build_where(filters)
    parameters |= {"card_name": CARD_PAYMENT_NAME, "not_recorded": NOT_RECORDED}
    return QUERY.format(where=where), parameters


def grand_totals(rows: list[dict]) -> dict:
    grand = [row for row in rows if row["row_type"] == "grand_total"]
    return {"trips": grand[0]["trips"] if grand else 0}


async def cardtip(
    connection: AsyncConnection[DictRow],
    level: str = DEFAULT_LEVEL,
    filters: dict | None = None,
) -> list[dict]:
    query, parameters = build_cardtip(level, filters)
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()
