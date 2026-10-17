import textwrap
from datetime import date
from decimal import Decimal

from mco1.api import mock_data
from mco1.api.queries import cardtip, drilldown, pivot, rateshare, rollup
from mco1.api.queries.common import build_where, check_level
from mco1.config import QUERY_VERSIONS

SHARED_FILTERS = (
    "date_from",
    "date_to",
    "borough",
    "zone",
    "payment_type",
    "vendor",
    "rate_code",
    "taxi_type",
)

INTEGER_FILTERS = ("zone", "payment_type", "vendor", "rate_code", "taxi_type")
ALL_VALUE = "all"
DATE_FILTERS = ("date_from", "date_to")


def _sum_trips(rows: list[dict]) -> dict:
    return {"trips": sum(row["trips"] for row in rows)}


# The registry of reports: what each accepts, and how its rows become a response.
# Plain dictionaries and functions; the query functions live in api/queries/.
# To add one, write its query file (copy api/queries/_template.py) and add an entry:
#
# REPORTS["example"] = {
#     "title": "Trips by place",               # shown in the report list
#     "operation": "Drill-down",               # the OLAP operation it shows
#     "levels": tuple(example.LEVELS),         # allowed levels, first = default
#     "default_level": example.DEFAULT_LEVEL,
#     "filters": SHARED_FILTERS,               # the filters this report accepts
#     "columns": lambda level: ["label", "trips"],
#     "totals": _sum_trips,                    # rows -> dict shown as totals
#     "next_level": lambda level: None,        # what a click drills into
#     "run": example.example,                  # async (connection, level, filters)
#     "build": example.build_example,          # (level, filters) -> (sql, params)
# }
# Also add mock rows for it in api/mock_data.py.
REPORTS: dict[str, dict] = {
    "drilldown": {
        "title": "Trips, average fare and tip % by place",
        "operation": "Drill-down",
        "levels": tuple(drilldown.LEVELS),
        "default_level": drilldown.DEFAULT_LEVEL,
        "filters": SHARED_FILTERS,
        "columns": drilldown.columns_for,
        "totals": _sum_trips,
        "next_level": drilldown.NEXT_LEVEL.get,
        "run": drilldown.drilldown,
        "build": drilldown.build_for_version,
    },
    "pivot": {
        "title": "Trips by pickup zone and hour",
        "operation": "Pivot",
        "levels": tuple(pivot.LEVELS),
        "default_level": pivot.DEFAULT_LEVEL,
        "filters": SHARED_FILTERS,
        "columns": pivot.columns_for,
        "totals": pivot.column_totals,
        "next_level": pivot.NEXT_LEVEL.get,
        "run": pivot.pivot,
        "build": pivot.build_for_version,
    },
    "rollup": {
        "title": "Revenue and trips by year, month and day",
        "operation": "Roll-up",
        "levels": tuple(rollup.LEVELS),
        "default_level": rollup.DEFAULT_LEVEL,
        "filters": SHARED_FILTERS,
        "columns": lambda level: rollup.COLUMNS,
        "totals": rollup.grand_totals,
        "next_level": rollup.NEXT_LEVEL.get,
        "run": rollup.rollup,
        "build": rollup.build_for_version,
    },
    "cardtip": {
        "title": "Card tipping by borough and weekday/weekend",
        "operation": "Slice, dice, CUBE",
        "levels": tuple(cardtip.LEVELS),
        "default_level": cardtip.DEFAULT_LEVEL,
        "filters": cardtip.FILTERS,
        "columns": lambda level: cardtip.COLUMNS,
        "totals": cardtip.grand_totals,
        "next_level": cardtip.NEXT_LEVEL.get,
        "run": cardtip.cardtip,
        "build": cardtip.build_for_version,
    },
    "rate_share": {
        "title": "Rate code share and average fare by borough and month",
        "operation": "Dice, window function",
        "levels": tuple(rateshare.LEVELS),
        "default_level": rateshare.DEFAULT_LEVEL,
        "filters": rateshare.FILTERS,
        "columns": lambda level: rateshare.COLUMNS,
        "totals": rateshare.sum_trips,
        "next_level": rateshare.NEXT_LEVEL.get,
        "run": rateshare.rateshare,
        "build": rateshare.build_for_version,
    },
}


def report_info(report_id: str, mock_mode: bool) -> dict:
    report = REPORTS[report_id]
    return {
        "id": report_id,
        "title": report["title"],
        "operation": report["operation"],
        "levels": list(report["levels"]),
        "default_level": report["default_level"],
        "filters": list(report["filters"]),
        "available": mock_mode or report["run"] is not None,
    }


def parse_filters(raw: dict[str, str | None]) -> dict:
    """Turn query-string text into typed filters. Raises ValueError if one is bad."""
    filters = {}
    for name, text in raw.items():
        if text is None or text == "":
            continue
        if name == "taxi_type" and text.lower() == ALL_VALUE:
            continue
        filters[name] = _parse_one(name, text)
    return filters


def parse_version(text: str | None) -> str | None:
    if text is None or text == "":
        return None
    if text not in QUERY_VERSIONS:
        choices = ", ".join(QUERY_VERSIONS)
        raise ValueError(f"Unknown version '{text}'. Choose one of: {choices}")
    return text


def _parse_one(name: str, text: str):
    if name in DATE_FILTERS:
        try:
            return date.fromisoformat(text)
        except ValueError:
            raise ValueError(f"{name} must be a date like 2025-01-31") from None
    if name in INTEGER_FILTERS:
        try:
            return int(text)
        except ValueError:
            raise ValueError(f"{name} must be a whole number") from None
    return text


def validate(report_id: str, level: str, filters: dict) -> None:
    """The checks every request gets, in mock mode too."""
    report = REPORTS[report_id]
    check_level(level, report["levels"])
    for name in filters:
        if name not in report["filters"]:
            allowed = ", ".join(report["filters"])
            raise ValueError(f"Filter '{name}' is not allowed here. Use: {allowed}")
    build_where(filters)  # checks the date range


def _json_value(value):
    return float(value) if isinstance(value, Decimal) else value


def tidy_sql(sql: str) -> str:
    """Drop the indentation the query builders leave, for showing the SQL."""
    return textwrap.dedent(sql).strip()


def json_parameters(parameters: dict) -> dict:
    return {
        name: value.isoformat() if isinstance(value, date) else _json_value(value)
        for name, value in parameters.items()
    }


def shape_response(
    report_id: str,
    level: str,
    rows: list[dict],
    query_ms: float,
    version: str,
    requested_version: str,
) -> dict:
    report = REPORTS[report_id]
    columns = report["columns"](level)
    totals = {name: _json_value(v) for name, v in report["totals"](rows).items()}
    return {
        "report": report_id,
        "level": level,
        "next_level": report["next_level"](level),
        "columns": columns,
        "rows": [[_json_value(row[name]) for name in columns] for row in rows],
        "totals": totals,
        "query_ms": query_ms,
        "version": version,
        "requested_version": requested_version,
    }


def mock_rows(report_id: str, level: str) -> list[dict]:
    columns = REPORTS[report_id]["columns"](level)
    return [
        dict(zip(columns, row, strict=True))
        for row in mock_data.MOCK_ROWS[report_id][level]
    ]
