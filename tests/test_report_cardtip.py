from datetime import date

import pytest

from mco1.api import reports
from mco1.api.queries.cardtip import COLUMNS, build_cardtip, cardtip


def summary(rows: list[dict]) -> list[tuple]:
    return [
        (
            r["row_type"],
            r["borough"],
            r["day_type"],
            r["trips"],
            float(r["tips"]),
            float(r["tip_pct"]),
        )
        for r in rows
    ]


def approx(rows: list[tuple]) -> list[tuple]:
    return [(*row[:4], pytest.approx(row[4]), pytest.approx(row[5])) for row in rows]


@pytest.mark.anyio
async def test_given_no_filter_when_running_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await cardtip(connection)

    assert summary(rows) == approx(
        [
            ("borough_daytype", "Brooklyn", "Weekday", 2, 6, 20.00),
            ("borough_total", "Brooklyn", "All days", 2, 6, 20.00),
            ("borough_daytype", "Manhattan", "Weekday", 16, 58, 20.00),
            ("borough_daytype", "Manhattan", "Weekend", 2, 5, 10.00),
            ("borough_total", "Manhattan", "All days", 18, 63, 18.53),
            ("borough_daytype", "Not recorded", "Weekday", 1, 2, 20.00),
            ("borough_total", "Not recorded", "All days", 1, 2, 20.00),
            ("borough_daytype", "Queens", "Weekday", 5, 24, 20.00),
            ("borough_daytype", "Queens", "Weekend", 1, 3, 30.00),
            ("borough_total", "Queens", "All days", 6, 27, 20.77),
            ("daytype_total", "All boroughs", "Weekday", 24, 90, 20.00),
            ("daytype_total", "All boroughs", "Weekend", 3, 8, 13.33),
            ("grand_total", "All boroughs", "All days", 27, 98, 19.22),
        ]
    )


@pytest.mark.anyio
async def test_given_no_filter_when_running_then_columns_follow_the_contract(
    connection,
) -> None:
    rows = await cardtip(connection)

    assert list(rows[0]) == COLUMNS


@pytest.mark.anyio
async def test_given_cash_weekend_trip_when_running_then_card_slice_skips_it(
    connection,
) -> None:
    rows = await cardtip(connection, filters={"borough": "Manhattan"})

    weekend = [
        r for r in rows if r["borough"] == "Manhattan" and r["day_type"] == "Weekend"
    ]
    assert [r["trips"] for r in weekend] == [2]


@pytest.mark.anyio
async def test_given_manhattan_when_running_then_only_manhattan_and_all_boroughs(
    connection,
) -> None:
    rows = await cardtip(connection, filters={"borough": "Manhattan"})

    assert summary(rows) == approx(
        [
            ("borough_daytype", "Manhattan", "Weekday", 16, 58, 20.00),
            ("borough_daytype", "Manhattan", "Weekend", 2, 5, 10.00),
            ("borough_total", "Manhattan", "All days", 18, 63, 18.53),
            ("daytype_total", "All boroughs", "Weekday", 16, 58, 20.00),
            ("daytype_total", "All boroughs", "Weekend", 2, 5, 10.00),
            ("grand_total", "All boroughs", "All days", 18, 63, 18.53),
        ]
    )


@pytest.mark.anyio
async def test_given_one_saturday_when_running_then_matches_hand_numbers(
    connection,
) -> None:
    day = date(2025, 1, 18)

    rows = await cardtip(connection, filters={"date_from": day, "date_to": day})

    assert summary(rows) == approx(
        [
            ("borough_daytype", "Manhattan", "Weekend", 2, 5, 10.00),
            ("borough_total", "Manhattan", "All days", 2, 5, 10.00),
            ("daytype_total", "All boroughs", "Weekend", 2, 5, 10.00),
            ("grand_total", "All boroughs", "All days", 2, 5, 10.00),
        ]
    )


@pytest.mark.anyio
async def test_given_the_weekend_when_running_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await cardtip(
        connection,
        filters={"date_from": date(2025, 1, 18), "date_to": date(2025, 1, 19)},
    )

    assert summary(rows) == approx(
        [
            ("borough_daytype", "Manhattan", "Weekend", 2, 5, 10.00),
            ("borough_total", "Manhattan", "All days", 2, 5, 10.00),
            ("borough_daytype", "Queens", "Weekend", 1, 3, 30.00),
            ("borough_total", "Queens", "All days", 1, 3, 30.00),
            ("daytype_total", "All boroughs", "Weekend", 3, 8, 13.33),
            ("grand_total", "All boroughs", "All days", 3, 8, 13.33),
        ]
    )


@pytest.mark.anyio
async def test_given_no_filter_when_totalling_then_totals_are_the_grand_total(
    connection,
) -> None:
    rows = await cardtip(connection)

    assert reports.REPORTS["cardtip"]["totals"](rows) == {"trips": 27}


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_running_then_no_rows(
    connection,
) -> None:
    rows = await cardtip(connection, filters={"borough": "Atlantis"})

    assert rows == []
    assert reports.REPORTS["cardtip"]["totals"](rows) == {"trips": 0}


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_running_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await cardtip(connection, filters={"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_cardtip("borough_daytype", {"borough": "Manhattan"})

    assert "Manhattan" not in query
    assert "Credit card" not in query
    assert "%(borough)s" in query
    assert parameters["borough"] == "Manhattan"
    assert parameters["card_name"] == "Credit card"


def test_given_query_when_built_then_it_uses_one_cte_and_cube() -> None:
    query, _ = build_cardtip("borough_daytype", None)

    assert query.count("WITH ") == 1
    assert "CUBE (borough, is_weekend)" in query
    assert "GROUPING(borough, is_weekend)" in query


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_cardtip("borough; DROP TABLE x", {})


def test_given_filter_not_allowed_when_validating_then_value_error() -> None:
    with pytest.raises(ValueError, match="not allowed"):
        reports.validate("cardtip", "borough_daytype", {"payment_type": 2})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_cardtip(
            "borough_daytype",
            {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)},
        )
