from datetime import date

import pytest

from mco1.api import reports
from mco1.api.queries.rollup import COLUMNS, build_rollup, rollup


def summary(rows: list[dict]) -> list[tuple]:
    return [(r["row_type"], r["label"], r["trips"], int(r["revenue"])) for r in rows]


@pytest.mark.anyio
async def test_given_day_level_when_rolling_up_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rollup(connection, "day")

    assert summary(rows) == [
        ("day", "2025-01-15", 16, 328),
        ("day", "2025-01-16", 7, 158),
        ("day", "2025-01-18", 3, 65),
        ("day", "2025-01-19", 1, 13),
        ("month_total", "2025-01", 27, 564),
        ("day", "2025-02-10", 9, 194),
        ("month_total", "2025-02", 9, 194),
        ("day", "2025-12-31", 2, 60),
        ("month_total", "2025-12", 2, 60),
        ("year_total", "2025", 38, 818),
        ("grand_total", "All years", 38, 818),
    ]


@pytest.mark.anyio
async def test_given_default_level_when_rolling_up_then_it_is_month(
    connection,
) -> None:
    rows = await rollup(connection)

    assert list(rows[0]) == COLUMNS
    assert summary(rows) == [
        ("month", "2025-01", 27, 564),
        ("month", "2025-02", 9, 194),
        ("month", "2025-12", 2, 60),
        ("year_total", "2025", 38, 818),
        ("grand_total", "All years", 38, 818),
    ]


@pytest.mark.anyio
async def test_given_year_level_when_rolling_up_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rollup(connection, "year")

    assert summary(rows) == [
        ("year", "2025", 38, 818),
        ("grand_total", "All years", 38, 818),
    ]


@pytest.mark.anyio
async def test_given_date_range_when_rolling_up_by_day_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rollup(
        connection,
        "day",
        {"date_from": date(2025, 1, 16), "date_to": date(2025, 2, 10)},
    )

    assert summary(rows) == [
        ("day", "2025-01-16", 7, 158),
        ("day", "2025-01-18", 3, 65),
        ("day", "2025-01-19", 1, 13),
        ("month_total", "2025-01", 11, 236),
        ("day", "2025-02-10", 9, 194),
        ("month_total", "2025-02", 9, 194),
        ("year_total", "2025", 20, 430),
        ("grand_total", "All years", 20, 430),
    ]


@pytest.mark.anyio
async def test_given_queens_when_rolling_up_by_day_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rollup(connection, "day", {"borough": "Queens"})

    assert summary(rows) == [
        ("day", "2025-01-15", 4, 72),
        ("day", "2025-01-16", 2, 56),
        ("day", "2025-01-19", 1, 13),
        ("month_total", "2025-01", 7, 141),
        ("day", "2025-02-10", 2, 66),
        ("month_total", "2025-02", 2, 66),
        ("year_total", "2025", 9, 207),
        ("grand_total", "All years", 9, 207),
    ]


@pytest.mark.anyio
async def test_given_no_filter_when_totalling_then_totals_are_the_grand_total(
    connection,
) -> None:
    rows = await rollup(connection, "month")

    totals = reports.REPORTS["rollup"]["totals"](rows)

    assert totals["trips"] == 38
    assert int(totals["revenue"]) == 818


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_rolling_up_then_no_rows(
    connection,
) -> None:
    rows = await rollup(connection, "day", {"borough": "Atlantis"})

    assert rows == []
    assert reports.REPORTS["rollup"]["totals"](rows) == {"trips": 0, "revenue": 0}


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_rolling_up_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await rollup(connection, "day", {"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_rollup("day", {"borough": "Manhattan"})

    assert "Manhattan" not in query
    assert "%(borough)s" in query
    assert parameters == {"borough": "Manhattan"}


@pytest.mark.parametrize(
    ("level", "grouping"),
    [
        ("year", "ROLLUP (d.year)"),
        ("month", "ROLLUP (d.year, d.month)"),
        ("day", "ROLLUP (d.year, d.month, d.day)"),
    ],
)
def test_given_level_when_building_query_then_it_rolls_up_that_hierarchy(
    level: str, grouping: str
) -> None:
    query, _ = build_rollup(level, None)

    assert grouping in query
    assert "GROUPING(" in query


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_rollup("hour; DROP TABLE x", {})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_rollup(
            "day", {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)}
        )
