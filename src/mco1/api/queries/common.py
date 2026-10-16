from datetime import date
from typing import NamedTuple

from mco1.config import query_version

# Every report joins fact_trip as "f" and dim_location (pickup) as "l".
# Each filter is a fixed SQL fragment. The value is always a bound parameter.
FILTER_CLAUSES = {
    "date_from": "f.pickup_date_key >= %(date_from)s",
    "date_to": "f.pickup_date_key <= %(date_to)s",
    "borough": "l.borough = %(borough)s",
    "zone": "f.pickup_location_key = %(zone)s",
    "payment_type": "f.payment_type_key = %(payment_type)s",
    "vendor": "f.vendor_key = %(vendor)s",
    "rate_code": "f.rate_code_key = %(rate_code)s",
    "taxi_type": "f.taxi_type_key = %(taxi_type)s",
}

DATE_FILTERS = ("date_from", "date_to")

# Filters that touch only fact_trip. The rewritten queries apply these inside the
# grouped fact query; the others (borough) stay on the dimension join.
FACT_FILTERS = (
    "date_from",
    "date_to",
    "zone",
    "payment_type",
    "vendor",
    "rate_code",
    "taxi_type",
)

# 100 * SUM(tip) / SUM(total - tip). NULL when the denominator is 0 or NULL.
TIP_PCT_SQL = """ROUND(
        100 * SUM(f.tip_amount) / NULLIF(SUM(f.total_amount - f.tip_amount), 0), 2
    )"""


def date_key(value: date) -> int:
    """2025-01-15 becomes 20250115, the key used by dim_date."""
    return value.year * 10000 + value.month * 100 + value.day


def build_where(filters: dict | None) -> tuple[str, dict]:
    """Return the WHERE text and the bound parameters for the filters given.

    Filters that are None are ignored. An unknown filter name or a bad date
    range raises ValueError, so the API can answer 400.
    """
    given = {
        name: value for name, value in (filters or {}).items() if value is not None
    }
    for name in given:
        if name not in FILTER_CLAUSES:
            raise ValueError(f"Unknown filter: {name}")
    check_date_range(given)

    clauses = []
    parameters = {}
    for name, clause in FILTER_CLAUSES.items():
        if name not in given:
            continue
        clauses.append(clause)
        value = given[name]
        parameters[name] = date_key(value) if name in DATE_FILTERS else value

    where = "WHERE " + " AND ".join(clauses) if clauses else ""
    return where, parameters


def split_where(filters: dict | None) -> tuple[str, str, dict]:
    """Like build_where, but split into (fact_where, dimension_where, parameters)."""
    _, parameters = build_where(filters)
    fact = [
        clause
        for name, clause in FILTER_CLAUSES.items()
        if name in parameters and name in FACT_FILTERS
    ]
    dimension = [
        clause
        for name, clause in FILTER_CLAUSES.items()
        if name in parameters and name not in FACT_FILTERS
    ]
    fact_where = "WHERE " + " AND ".join(fact) if fact else ""
    dimension_where = "WHERE " + " AND ".join(dimension) if dimension else ""
    return fact_where, dimension_where, parameters


class Source(NamedTuple):
    """Where the grouped inner query reads from, and how it sums each measure.

    The fact table counts and sums rows. A summary table already holds the counts
    and sums per group, so the same measures are summed again from its columns.
    Both use the alias f and the same key column names, so the filter clauses
    work on either.
    """

    table: str
    trips: str
    fare_sum: str
    fare_count: str
    tip_sum: str
    base_sum: str
    total_sum: str


FACT = Source(
    "warehouse.fact_trip",
    "COUNT(*)",
    "SUM(f.fare_amount)",
    "COUNT(f.fare_amount)",
    "SUM(f.tip_amount)",
    "SUM(f.total_amount - f.tip_amount)",
    "SUM(f.total_amount)",
)


def view_source(view: str) -> Source:
    return Source(
        view,
        "SUM(f.trips)",
        "SUM(f.fare_sum)",
        "SUM(f.fare_count)",
        "SUM(f.tip_sum)",
        "SUM(f.base_sum)",
        "SUM(f.total_sum)",
    )


def use_rewrite() -> bool:
    return query_version() in ("rewrite", "index")


def check_date_range(filters: dict) -> None:
    date_from = filters.get("date_from")
    date_to = filters.get("date_to")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValueError("date_from must not be after date_to")


def check_level(level: str, allowed) -> None:
    if level not in allowed:
        choices = ", ".join(allowed)
        raise ValueError(f"Unknown level '{level}'. Choose one of: {choices}")


# Reports that need the borough name join dim_location only when borough is filtered.
LOCATION_JOIN = (
    "JOIN warehouse.dim_location AS l ON l.location_key = f.pickup_location_key"
)
