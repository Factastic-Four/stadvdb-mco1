from datetime import date

import pytest

from mco1.api import reports
from mco1.api.queries.pivot import COLUMNS, HOUR_COLUMNS, build_pivot, pivot


def hours_of(row: dict) -> dict:
    return {name: row[name] for name in HOUR_COLUMNS if row[name]}


def summary(rows: list[dict]) -> list[tuple]:
    return [(r["label"], hours_of(r), r["total"]) for r in rows]


@pytest.mark.anyio
async def test_given_no_filter_when_pivoting_by_zone_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await pivot(connection, "zone")

    assert summary(rows) == [
        ("Alphabet City", {"h08": 8, "h09": 2, "h10": 2, "h23": 1}, 13),
        ("Astoria", {"h08": 2, "h09": 1, "h14": 1, "h17": 5}, 9),
        (
            "Battery Park",
            {"h00": 2, "h08": 1, "h09": 2, "h10": 1, "h12": 1, "h22": 2},
            9,
        ),
        ("Boerum Hill", {"h17": 4, "h22": 1}, 5),
        ("Not recorded", {"h08": 1, "h17": 1}, 2),
    ]


@pytest.mark.anyio
async def test_given_no_filter_when_pivoting_then_every_row_has_all_24_hours(
    connection,
) -> None:
    rows = await pivot(connection, "zone")

    assert list(rows[0]) == COLUMNS
    assert len(HOUR_COLUMNS) == 24
    assert all(row["total"] == sum(row[name] for name in HOUR_COLUMNS) for row in rows)


@pytest.mark.anyio
async def test_given_no_filter_when_pivoting_by_borough_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await pivot(connection, "borough")

    assert summary(rows) == [
        (
            "Manhattan",
            {"h00": 2, "h08": 9, "h09": 4, "h10": 3, "h12": 1, "h22": 2, "h23": 1},
            22,
        ),
        ("Queens", {"h08": 2, "h09": 1, "h14": 1, "h17": 5}, 9),
        ("Brooklyn", {"h17": 4, "h22": 1}, 5),
        ("Not recorded", {"h08": 1, "h17": 1}, 2),
    ]


@pytest.mark.anyio
async def test_given_manhattan_when_pivoting_by_zone_then_only_its_zones(
    connection,
) -> None:
    rows = await pivot(connection, "zone", {"borough": "Manhattan"})

    assert [(r["label"], r["total"]) for r in rows] == [
        ("Alphabet City", 13),
        ("Battery Park", 9),
    ]


@pytest.mark.anyio
async def test_given_cash_when_pivoting_by_zone_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await pivot(connection, "zone", {"payment_type": 2})

    assert summary(rows) == [
        ("Battery Park", {"h08": 1, "h09": 1, "h10": 1}, 3),
        ("Boerum Hill", {"h17": 2, "h22": 1}, 3),
        ("Astoria", {"h17": 1}, 1),
    ]


@pytest.mark.anyio
async def test_given_no_filter_when_totalling_columns_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await pivot(connection)

    totals = reports.REPORTS["pivot"]["totals"](rows)

    assert {name: count for name, count in totals.items() if count} == {
        "h00": 2,
        "h08": 12,
        "h09": 5,
        "h10": 3,
        "h12": 1,
        "h14": 1,
        "h17": 10,
        "h22": 3,
        "h23": 1,
        "total": 38,
    }


@pytest.mark.anyio
async def test_given_cash_when_totalling_columns_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await pivot(connection, "zone", {"payment_type": 2})

    totals = reports.REPORTS["pivot"]["totals"](rows)

    assert {name: count for name, count in totals.items() if count} == {
        "h08": 1,
        "h09": 1,
        "h10": 1,
        "h17": 3,
        "h22": 1,
        "total": 7,
    }


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_pivoting_then_no_rows(
    connection,
) -> None:
    assert await pivot(connection, "zone", {"borough": "Atlantis"}) == []


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_pivoting_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await pivot(connection, "zone", {"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_pivot("zone", {"borough": "Manhattan", "vendor": 1})

    assert "Manhattan" not in query
    assert "%(borough)s" in query
    assert parameters == {"borough": "Manhattan", "vendor": 1}


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_pivot("hour", {})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_pivot(
            "zone", {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)}
        )
