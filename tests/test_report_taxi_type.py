from collections import defaultdict

import pytest
from psycopg import sql

from mco1.api import reports
from mco1.api.queries import cardtip, drilldown, pivot, rateshare, rollup

YELLOW = 1
GREEN = 2

CASES = {
    "drilldown_borough": (drilldown.drilldown, "borough", ("label",), ("trips",)),
    "drilldown_zone": (drilldown.drilldown, "zone", ("label",), ("trips",)),
    "pivot_zone": (pivot.pivot, "zone", ("label",), ("total", *pivot.HOUR_COLUMNS)),
    "rollup_month": (rollup.rollup, "month", ("row_type", "label"), ("trips",)),
    "cardtip": (
        cardtip.cardtip,
        "borough_daytype",
        ("row_type", "borough", "day_type"),
        ("trips",),
    ),
    "rateshare_month": (
        rateshare.rateshare,
        "month",
        ("borough", "period", "rate_code"),
        ("trips",),
    ),
}

BUILDERS = {
    "drilldown": (drilldown.build_drilldown, "zone"),
    "pivot": (pivot.build_pivot, "zone"),
    "rollup": (rollup.build_rollup, "month"),
    "cardtip": (cardtip.build_cardtip, "borough_daytype"),
    "rateshare": (rateshare.build_rateshare, "month"),
}


def totals_by_key(rows: list[dict], keys, counts) -> dict:
    merged: dict = defaultdict(lambda: dict.fromkeys(counts, 0))
    for row in rows:
        entry = merged[tuple(row[key] for key in keys)]
        for count in counts:
            entry[count] += row[count]
    return dict(merged)


@pytest.fixture
async def split_connection(connection):
    """From noon on every sample trip is green, the rest yellow (rolled back)."""
    async with connection.transaction(force_rollback=True):
        await connection.execute(
            "UPDATE warehouse.fact_trip SET taxi_type_key = "
            "CASE WHEN pickup_hour_key >= 12 THEN 2 ELSE 1 END"
        )
        cursor = await connection.execute(
            "SELECT schemaname || '.' || matviewname AS name FROM pg_matviews"
            " WHERE schemaname = 'warehouse' ORDER BY name"
        )
        for row in await cursor.fetchall():
            await connection.execute(
                sql.SQL("REFRESH MATERIALIZED VIEW {}").format(sql.SQL(row["name"]))
            )
        yield connection


@pytest.mark.parametrize("text", ["all", "ALL", "All"])
def test_given_taxi_type_all_when_parsing_then_the_filter_is_dropped(text: str) -> None:
    assert reports.parse_filters({"taxi_type": text}) == {}


def test_given_taxi_type_number_when_parsing_then_it_is_an_integer() -> None:
    assert reports.parse_filters({"taxi_type": "2"}) == {"taxi_type": 2}
    with pytest.raises(ValueError, match="taxi_type must be a whole number"):
        reports.parse_filters({"taxi_type": "green"})


@pytest.mark.parametrize(
    "report_id", ["drilldown", "pivot", "rollup", "cardtip", "rate_share"]
)
def test_given_any_report_then_taxi_type_is_an_allowed_filter(report_id: str) -> None:
    assert "taxi_type" in reports.REPORTS[report_id]["filters"]


@pytest.mark.parametrize("name", list(BUILDERS))
def test_given_taxi_type_all_when_building_sql_then_it_equals_no_filter(
    name: str,
) -> None:
    build, level = BUILDERS[name]

    with_all = build(level, reports.parse_filters({"taxi_type": "all"}))

    assert with_all == build(level, {})


@pytest.mark.parametrize("name", list(BUILDERS))
def test_given_taxi_type_number_when_building_sql_then_it_is_bound_not_concatenated(
    name: str,
) -> None:
    build, level = BUILDERS[name]

    sql, parameters = build(level, {"taxi_type": GREEN})

    assert "f.taxi_type_key = %(taxi_type)s" in sql
    assert parameters["taxi_type"] == GREEN
    assert "taxi_type_key = 2" not in sql


@pytest.mark.anyio
@pytest.mark.parametrize("name", list(CASES))
async def test_given_taxi_type_all_when_running_then_rows_equal_no_filter(
    connection, name: str
) -> None:
    run, level, _keys, _counts = CASES[name]

    plain = await run(connection, level, {})
    everything = await run(
        connection, level, reports.parse_filters({"taxi_type": "all"})
    )

    assert plain
    assert everything == plain


@pytest.mark.anyio
@pytest.mark.parametrize("name", list(CASES))
async def test_given_split_taxi_types_when_running_then_green_plus_yellow_equals_all(
    split_connection, name: str
) -> None:
    run, level, keys, counts = CASES[name]

    everything = await run(split_connection, level, {})
    yellow = await run(split_connection, level, {"taxi_type": YELLOW})
    green = await run(split_connection, level, {"taxi_type": GREEN})

    assert yellow
    assert green
    assert len(yellow) < len(everything) or len(green) < len(everything)
    combined = totals_by_key(yellow + green, keys, counts)
    assert combined == totals_by_key(everything, keys, counts)
