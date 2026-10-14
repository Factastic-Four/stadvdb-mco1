from datetime import date

import pytest

from mco1.api.queries._template import build_template, template

# Expected numbers are copied from the comments in tests/fixtures/sample_trips.sql
# (worked out by hand, not taken from the query). These tests also show how to
# test a new report: hand numbers, bound parameters, bad input.


def as_tuples(rows: list[dict]) -> list[tuple]:
    return [(r["label"], r["trips"]) for r in rows]


@pytest.mark.anyio
async def test_given_no_filter_when_counting_by_borough_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await template(connection)

    assert as_tuples(rows) == [
        ("Manhattan", 22),
        ("Queens", 9),
        ("Brooklyn", 5),
        ("Not recorded", 2),
    ]


@pytest.mark.anyio
async def test_given_no_filter_when_counting_by_payment_type_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await template(connection, "payment_type")

    assert as_tuples(rows) == [
        ("Credit card", 27),
        ("Cash", 7),
        ("Flex Fare trip", 2),
        ("No charge", 1),
        ("Not recorded", 1),
    ]


@pytest.mark.anyio
async def test_given_one_day_when_counting_by_borough_then_only_that_day_counts(
    connection,
) -> None:
    day = date(2025, 2, 10)

    rows = await template(connection, "borough", {"date_from": day, "date_to": day})

    assert as_tuples(rows) == [
        ("Manhattan", 4),
        ("Brooklyn", 2),
        ("Queens", 2),
        ("Not recorded", 1),
    ]


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_counting_then_no_rows(
    connection,
) -> None:
    rows = await template(connection, "borough", {"borough": "Atlantis"})

    assert rows == []


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_counting_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await template(connection, "borough", {"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_template(
        "borough",
        {"borough": "Manhattan", "vendor": 1, "date_from": date(2025, 1, 15)},
    )

    assert "Manhattan" not in query
    assert "%(borough)s" in query
    assert parameters == {"date_from": 20250115, "borough": "Manhattan", "vendor": 1}


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_template("borough; DROP TABLE x", {})


def test_given_unknown_filter_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown filter"):
        build_template("borough", {"hour": 8})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_template(
            "borough", {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)}
        )
