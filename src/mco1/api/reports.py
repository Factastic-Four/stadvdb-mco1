from datetime import date
from decimal import Decimal

from mco1.api import mock_data
from mco1.api.queries.common import build_where, check_level

SHARED_FILTERS = (
    "date_from",
    "date_to",
    "borough",
    "zone",
    "payment_type",
    "vendor",
    "rate_code",
)

INTEGER_FILTERS = ("zone", "payment_type", "vendor", "rate_code")
DATE_FILTERS = ("date_from", "date_to")


def _sum_trips(rows: list[dict]) -> dict:
    return {"trips": sum(row["trips"] for row in rows)}


# The registry of reports: what each accepts, and how its rows become a response.
# Plain dictionaries and functions; the query functions live in api/queries/.
# It is empty until the team decides the final reports.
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
# }
# Also add mock rows for it in api/mock_data.py.
REPORTS: dict[str, dict] = {}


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
        filters[name] = _parse_one(name, text)
    return filters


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


def shape_response(report_id: str, level: str, rows: list[dict]) -> dict:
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
    }


def mock_rows(report_id: str, level: str) -> list[dict]:
    columns = REPORTS[report_id]["columns"](level)
    return [
        dict(zip(columns, row, strict=True))
        for row in mock_data.MOCK_ROWS[report_id][level]
    ]
