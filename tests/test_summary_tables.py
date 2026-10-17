from datetime import date

import pytest

from mco1.api.queries import cardtip, drilldown, pivot, rateshare, rollup
from mco1.api.queries.summary import (
    VIEW_A,
    VIEW_B,
    VIEW_C,
    VIEW_D,
    VIEW_E,
    build_for_run,
    choose_static,
)
from mco1.setup import ROOT, sql_statements

CARD = {"payment_type": 1}
MARCH = {"date_from": date(2025, 1, 1), "date_to": date(2025, 3, 31)}
SUMMARY_FILE = ROOT / "schema" / "summary_tables.sql"
DROP_FILE = ROOT / "schema" / "drop_optimizations.sql"


@pytest.mark.parametrize(
    ("report", "level", "filters", "expected"),
    [
        ("drilldown", "borough", {}, VIEW_D),
        ("drilldown", "zone", {"payment_type": 1, "taxi_type": 2}, VIEW_D),
        ("drilldown", "zone", {"date_from": date(2025, 3, 1)}, VIEW_A),
        ("drilldown", "hour", {"borough": "Manhattan"}, VIEW_D),
        ("drilldown", "hour", {"date_to": date(2025, 3, 31)}, VIEW_B),
        ("drilldown", "zone", {"rate_code": 1}, VIEW_C),
        ("drilldown", "hour", {"rate_code": 1}, None),
        ("pivot", "zone", {}, VIEW_D),
        ("pivot", "zone", {"date_from": None, "borough": "Manhattan"}, VIEW_D),
        ("pivot", "borough", {"date_from": date(2025, 3, 1)}, VIEW_B),
        ("pivot", "borough", {"rate_code": 1}, None),
        ("rollup", "day", {"vendor": 1}, VIEW_A),
        ("rollup", "month", {"rate_code": 2}, VIEW_C),
        ("cardtip", "borough_daytype", {"borough": "Manhattan"}, VIEW_E),
        ("cardtip", "borough_daytype", {"taxi_type": 2}, VIEW_E),
        ("cardtip", "borough_daytype", {"date_from": date(2025, 3, 1)}, VIEW_A),
        ("rate_share", "month", {"payment_type": 1}, VIEW_E),
        ("rate_share", "year", {}, VIEW_E),
        ("rate_share", "month", {"date_to": date(2025, 3, 31)}, VIEW_C),
    ],
)
def test_given_report_level_and_filters_when_choosing_then_the_covering_table(
    report: str, level: str, filters: dict, expected: str | None
) -> None:
    assert choose_static(report, level, filters) == expected


@pytest.mark.anyio
async def test_given_views_missing_or_present_when_mv_then_fallback_or_same_rows(
    connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MCO1_QUERY_VERSION", "mv")
    original = drilldown.build_drilldown
    rewrite = drilldown.build_drilldown_rewrite
    async with connection.transaction(force_rollback=True):
        for statement in sql_statements(DROP_FILE.read_text()):
            await connection.execute(statement)

        missing_sql, _ = await build_for_run(
            connection, "drilldown", "zone", {}, original, rewrite
        )
        assert missing_sql == original("zone", {})[0]
        fallback_rows = await drilldown.drilldown(connection, "zone", {})
        assert sum(row["trips"] for row in fallback_rows) == 38

        for statement in sql_statements(SUMMARY_FILE.read_text()):
            await connection.execute(statement)

        covered_sql, _ = await build_for_run(
            connection, "drilldown", "zone", {}, original, rewrite
        )
        assert "warehouse.mv_trip_d" in covered_sql
        uncovered_sql, _ = await build_for_run(
            connection, "drilldown", "hour", {"rate_code": 1}, original, rewrite
        )
        assert uncovered_sql == original("hour", {"rate_code": 1})[0]

        monkeypatch.setenv("MCO1_QUERY_VERSION", "original")
        expected = {
            "drilldown": await drilldown.drilldown(connection, "zone", {}),
            "pivot": await pivot.pivot(connection, "zone", {}),
            "rollup": await rollup.rollup(connection, "day", {}),
            "rate_share": await rateshare.rateshare(connection, "month", {}),
            "pivot_card": await pivot.pivot(connection, "borough", CARD),
            "pivot_march": await pivot.pivot(connection, "zone", MARCH),
            "hour": await drilldown.drilldown(connection, "hour", CARD),
            "rate_year": await rateshare.rateshare(connection, "year", CARD),
            "rate_march": await rateshare.rateshare(connection, "month", MARCH),
            "tip": await cardtip.cardtip(connection, "borough_daytype", {}),
            "tip_borough": await cardtip.cardtip(
                connection, "borough_daytype", {"borough": "Manhattan"}
            ),
            "tip_march": await cardtip.cardtip(connection, "borough_daytype", MARCH),
        }
        monkeypatch.setenv("MCO1_QUERY_VERSION", "mv")
        assert (
            await drilldown.drilldown(connection, "zone", {}) == expected["drilldown"]
        )
        assert await pivot.pivot(connection, "zone", {}) == expected["pivot"]
        assert await rollup.rollup(connection, "day", {}) == expected["rollup"]
        assert await pivot.pivot(connection, "borough", CARD) == expected["pivot_card"]
        assert await pivot.pivot(connection, "zone", MARCH) == expected["pivot_march"]
        assert await drilldown.drilldown(connection, "hour", CARD) == expected["hour"]
        assert (
            await rateshare.rateshare(connection, "month", {}) == expected["rate_share"]
        )
        assert (
            await rateshare.rateshare(connection, "year", CARD) == expected["rate_year"]
        )
        assert (
            await rateshare.rateshare(connection, "month", MARCH)
            == expected["rate_march"]
        )
        assert (
            await cardtip.cardtip(connection, "borough_daytype", {}) == expected["tip"]
        )
        assert (
            await cardtip.cardtip(
                connection, "borough_daytype", {"borough": "Manhattan"}
            )
            == expected["tip_borough"]
        )
        assert (
            await cardtip.cardtip(connection, "borough_daytype", MARCH)
            == expected["tip_march"]
        )
        rate_sql, _ = await build_for_run(
            connection,
            "rate_share",
            "month",
            {},
            rateshare.build_rateshare,
            rateshare.build_rateshare_rewrite,
        )
        assert "warehouse.mv_trip_e" in rate_sql
        tip_sql, _ = await build_for_run(
            connection,
            "cardtip",
            "borough_daytype",
            {},
            cardtip.build_cardtip,
            cardtip.build_cardtip_rewrite,
        )
        assert "warehouse.mv_trip_e" in tip_sql
