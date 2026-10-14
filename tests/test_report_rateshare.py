from datetime import date

import pytest

from mco1.api import reports
from mco1.api.queries.rateshare import COLUMNS, build_rateshare, rateshare


def summary(rows: list[dict]) -> list[tuple]:
    return [
        (
            r["borough"],
            r["period"],
            r["rate_code"],
            r["trips"],
            float(r["share"]),
            float(r["avg_fare"]),
        )
        for r in rows
    ]


def approx(rows: list[tuple]) -> list[tuple]:
    return [(*row[:4], pytest.approx(row[4]), pytest.approx(row[5])) for row in rows]


@pytest.mark.anyio
async def test_given_no_filter_when_sharing_by_month_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rateshare(connection)

    assert list(rows[0]) == COLUMNS
    assert summary(rows) == approx(
        [
            ("Brooklyn", "2025-01", "Standard rate", 3, 100.00, 20.00),
            ("Brooklyn", "2025-02", "JFK", 1, 50.00, 20.00),
            ("Brooklyn", "2025-02", "Standard rate", 1, 50.00, 10.00),
            ("Manhattan", "2025-01", "Standard rate", 15, 93.75, 17.14),
            ("Manhattan", "2025-01", "JFK", 1, 6.25, 30.00),
            ("Manhattan", "2025-02", "Standard rate", 4, 100.00, 15.00),
            ("Manhattan", "2025-12", "Standard rate", 2, 100.00, 25.00),
            ("Not recorded", "2025-01", "Standard rate", 1, 100.00, 10.00),
            ("Not recorded", "2025-02", "Not recorded", 1, 100.00, 20.00),
            ("Queens", "2025-01", "Standard rate", 6, 85.71, 14.00),
            ("Queens", "2025-01", "JFK", 1, 14.29, 30.00),
            ("Queens", "2025-02", "Standard rate", 2, 100.00, 30.00),
        ]
    )


@pytest.mark.anyio
async def test_given_year_level_when_sharing_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rateshare(connection, "year")

    assert summary(rows) == approx(
        [
            ("Brooklyn", "2025", "Standard rate", 4, 80.00, 17.50),
            ("Brooklyn", "2025", "JFK", 1, 20.00, 20.00),
            ("Manhattan", "2025", "Standard rate", 21, 95.45, 17.50),
            ("Manhattan", "2025", "JFK", 1, 4.55, 30.00),
            ("Not recorded", "2025", "Not recorded", 1, 50.00, 20.00),
            ("Not recorded", "2025", "Standard rate", 1, 50.00, 10.00),
            ("Queens", "2025", "Standard rate", 8, 88.89, 18.57),
            ("Queens", "2025", "JFK", 1, 11.11, 30.00),
        ]
    )


@pytest.mark.anyio
async def test_given_february_when_sharing_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rateshare(
        connection,
        "month",
        {"date_from": date(2025, 2, 1), "date_to": date(2025, 2, 28)},
    )

    assert summary(rows) == approx(
        [
            ("Brooklyn", "2025-02", "JFK", 1, 50.00, 20.00),
            ("Brooklyn", "2025-02", "Standard rate", 1, 50.00, 10.00),
            ("Manhattan", "2025-02", "Standard rate", 4, 100.00, 15.00),
            ("Not recorded", "2025-02", "Not recorded", 1, 100.00, 20.00),
            ("Queens", "2025-02", "Standard rate", 2, 100.00, 30.00),
        ]
    )


@pytest.mark.anyio
async def test_given_cash_when_sharing_then_shares_are_of_cash_trips_only(
    connection,
) -> None:
    rows = await rateshare(connection, "month", {"payment_type": 2})

    assert summary(rows) == approx(
        [
            ("Brooklyn", "2025-01", "Standard rate", 3, 100.00, 20.00),
            ("Manhattan", "2025-01", "Standard rate", 3, 100.00, 13.33),
            ("Queens", "2025-02", "Standard rate", 1, 100.00, 30.00),
        ]
    )


@pytest.mark.anyio
async def test_given_manhattan_vendor_one_when_sharing_then_matches_hand_numbers(
    connection,
) -> None:
    rows = await rateshare(connection, "month", {"borough": "Manhattan", "vendor": 1})

    assert summary(rows) == approx(
        [
            ("Manhattan", "2025-01", "Standard rate", 7, 87.50, 15.71),
            ("Manhattan", "2025-01", "JFK", 1, 12.50, 30.00),
            ("Manhattan", "2025-02", "Standard rate", 3, 100.00, 13.33),
            ("Manhattan", "2025-12", "Standard rate", 1, 100.00, 30.00),
        ]
    )


@pytest.mark.anyio
async def test_given_no_filter_when_sharing_then_each_borough_period_sums_to_100(
    connection,
) -> None:
    rows = await rateshare(connection)

    sums: dict[tuple, float] = {}
    for row in rows:
        key = (row["borough"], row["period"])
        sums[key] = sums.get(key, 0) + float(row["share"])
    assert all(total == pytest.approx(100, abs=0.02) for total in sums.values())


@pytest.mark.anyio
async def test_given_no_filter_when_totalling_then_totals_are_all_trips(
    connection,
) -> None:
    rows = await rateshare(connection)

    assert reports.REPORTS["rate_share"]["totals"](rows) == {"trips": 38}


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_sharing_then_no_rows(
    connection,
) -> None:
    assert await rateshare(connection, "month", {"borough": "Atlantis"}) == []


@pytest.mark.anyio
async def test_given_sql_text_as_borough_when_sharing_then_it_is_only_a_value(
    connection,
) -> None:
    attack = "Manhattan'; DROP TABLE warehouse.fact_trip; --"

    rows = await rateshare(connection, "month", {"borough": attack})
    cursor = await connection.execute("SELECT COUNT(*) AS n FROM warehouse.fact_trip")

    assert rows == []
    assert (await cursor.fetchone())["n"] == 38


@pytest.mark.parametrize("name", ["rate_code", "zone"])
def test_given_filter_that_would_make_every_share_100_when_validating_then_rejected(
    name: str,
) -> None:
    with pytest.raises(ValueError, match="not allowed"):
        reports.validate("rate_share", "month", {name: 1})


def test_given_user_values_when_building_query_then_they_are_bound_not_inlined() -> (
    None
):
    query, parameters = build_rateshare("month", {"borough": "Manhattan", "vendor": 1})

    assert "Manhattan" not in query
    assert "%(borough)s" in query
    assert parameters == {"borough": "Manhattan", "vendor": 1}


def test_given_query_when_built_then_it_uses_a_window_over_borough_and_period() -> None:
    query, _ = build_rateshare("month", None)

    assert "SUM(COUNT(*)) OVER (PARTITION BY l.borough, d.year, d.month)" in query


def test_given_unknown_level_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="Unknown level"):
        build_rateshare("day; DROP TABLE x", {})


def test_given_reversed_dates_when_building_query_then_value_error() -> None:
    with pytest.raises(ValueError, match="date_from"):
        build_rateshare(
            "month", {"date_from": date(2025, 2, 1), "date_to": date(2025, 1, 1)}
        )
