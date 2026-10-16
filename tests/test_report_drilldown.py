from datetime import date

import pytest

from mco1.api.queries.drilldown import ZONE_COLUMNS, build_drilldown, drilldown


def as_tuples(rows: list[dict]) -> list[tuple]:
    return [
        (r["label"], r["trips"], float(r["avg_fare"]), float(r["tip_pct"]))
        for r in rows
    ]


def approx(rows: list[tuple]) -> list[tuple]:
    return [
        (label, trips, pytest.approx(fare), pytest.approx(tip))
        for label, trips, fare, tip in rows
    ]


@pytest.mark.anyio
async def test_given_no_filter_when_drilling_by_borough_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await drilldown(connection)

    assert as_tuples(rows) == approx(
        [
            ("Manhattan", 22, 18.10, 15.00),
            ("Queens", 9, 20.00, 15.00),
            ("Brooklyn", 5, 18.00, 6.67),
            ("Not recorded", 2, 15.00, 6.67),
        ]
    )


@pytest.mark.anyio
async def test_given_manhattan_when_drilling_by_zone_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await drilldown(connection, "zone", {"borough": "Manhattan"})

    assert as_tuples(rows) == approx(
        [
            ("Alphabet City", 13, 19.17, 15.19),
            ("Battery Park", 9, 16.67, 14.67),
        ]
    )


@pytest.mark.anyio
async def test_given_zone_level_when_drilling_then_rows_carry_the_location_key(
    connection,
) -> None:
    rows = await drilldown(connection, "zone", {"borough": "Manhattan"})

    assert [(r["label"], r["location_key"]) for r in rows] == [
        ("Alphabet City", 4),
        ("Battery Park", 12),
    ]
    assert list(rows[0]) == ZONE_COLUMNS
    assert "location_key" not in (await drilldown(connection))[0]


@pytest.mark.anyio
async def test_given_one_zone_when_drilling_by_hour_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await drilldown(connection, "hour", {"zone": 4})

    assert as_tuples(rows) == approx(
        [
            (8, 8, 17.14, 15.00),
            (9, 2, 15.00, 20.00),
            (10, 2, 25.00, 10.00),
            (23, 1, 30.00, 20.00),
        ]
    )


@pytest.mark.anyio
async def test_given_one_day_when_drilling_by_borough_then_only_that_day_counts(
    connection,
) -> None:
    day = date(2025, 2, 10)

    rows = await drilldown(connection, "borough", {"date_from": day, "date_to": day})

    assert as_tuples(rows) == approx(
        [
            ("Manhattan", 4, 15.00, 20.00),
            ("Brooklyn", 2, 15.00, 20.00),
            ("Queens", 2, 30.00, 10.00),
            ("Not recorded", 1, 20.00, 0.00),
        ]
    )


@pytest.mark.anyio
async def test_given_flex_trips_when_averaging_fare_then_null_fares_are_skipped(
    connection,
) -> None:
    rows = await drilldown(connection, "borough", {"borough": "Queens"})

    assert rows[0]["trips"] == 9
    assert float(rows[0]["avg_fare"]) == pytest.approx(20.00)


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_drilling_then_no_rows(
    connection,
) -> None:
    assert await drilldown(connection, "borough", {"borough": "Atlantis"}) == []


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_drilling_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await drilldown(connection, "zone", {"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_drilldown("zone", {"borough": "Manhattan", "zone": 4})

    assert "Manhattan" not in query
    assert "%(borough)s" in query
    assert parameters == {"borough": "Manhattan", "zone": 4}


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_drilldown("borough; DROP TABLE x", {})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_drilldown(
            "borough", {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)}
        )
