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
from mco1.api.queries.summary import VIEW_E, build_for_run, build_static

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
    version: str | None = None,
) -> list[dict]:
    query, parameters = await build_for_run(
        connection,
        "cardtip",
        level,
        filters,
        build_cardtip,
        build_cardtip_rewrite,
        version=version,
    )
    cursor = await connection.execute(cast(LiteralString, query), parameters)
    return await cursor.fetchall()


REWRITE_QUERY = """
    WITH card AS (
        SELECT {card_columns},
               {trips} AS trips,
               {tip_sum} AS tip_sum,
               {base_sum} AS base_sum
        FROM {table} AS f
        {fact_where}
        GROUP BY {card_columns}
    ),
    card_trips AS (
        SELECT COALESCE(l.borough, %(not_recorded)s) AS borough,
               {weekend} AS is_weekend,
               SUM(c.trips) AS trips,
               SUM(c.tip_sum) AS tip_sum,
               SUM(c.base_sum) AS base_sum
        FROM card AS c
        JOIN warehouse.dim_location AS l ON l.location_key = c.pickup_location_key
        {date_join}
        {dimension_where}
        GROUP BY COALESCE(l.borough, %(not_recorded)s), {weekend}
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
           SUM(trips)::bigint AS trips,
           SUM(tip_sum) AS tips,
           ROUND(100 * SUM(tip_sum) / NULLIF(SUM(base_sum), 0), 2) AS tip_pct
    FROM card_trips
    GROUP BY CUBE (borough, is_weekend)
    HAVING SUM(trips) > 0
    ORDER BY GROUPING(borough), borough, GROUPING(is_weekend), is_weekend
"""

# Daily summary tables and the fact table need dim_date for the weekend flag.
# mv_trip_e already holds it, at month grain, so it needs no date join.
DATE_GRAIN = {
    "card_columns": "f.pickup_date_key, f.pickup_location_key",
    "weekend": "d.is_weekend",
    "date_join": "JOIN warehouse.dim_date AS d ON d.date_key = c.pickup_date_key",
}
MONTH_GRAIN = {
    "card_columns": "f.is_weekend, f.pickup_location_key",
    "weekend": "c.is_weekend",
    "date_join": "",
}

CARD_CLAUSE = """f.payment_type_key IN (
            SELECT payment_type_key
            FROM warehouse.dim_payment_type
            WHERE payment_type_name = %(card_name)s
        )"""


def build_cardtip_rewrite(
    level: str, filters: dict | None, source: Source = FACT
) -> tuple[str, dict]:
    check_level(level, LEVELS)
    fact_where, dimension_where, parameters = split_where(filters)
    fact_where = (
        f"{fact_where} AND {CARD_CLAUSE}" if fact_where else f"WHERE {CARD_CLAUSE}"
    )
    parameters |= {"card_name": CARD_PAYMENT_NAME, "not_recorded": NOT_RECORDED}
    grain = MONTH_GRAIN if source.table == VIEW_E else DATE_GRAIN
    query = REWRITE_QUERY.format(
        **grain,
        fact_where=fact_where,
        dimension_where=dimension_where,
        table=source.table,
        trips=source.trips,
        tip_sum=source.tip_sum,
        base_sum=source.base_sum,
    )
    return query, parameters


def build_for_version(
    level: str, filters: dict | None, version: str | None = None
) -> tuple[str, dict]:
    return build_static(
        "cardtip", level, filters, build_cardtip, build_cardtip_rewrite, version
    )
