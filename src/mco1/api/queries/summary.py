from collections.abc import Callable

from psycopg import AsyncConnection
from psycopg.rows import DictRow

from mco1.api.queries.common import DATE_FILTERS, Source, view_source
from mco1.config import query_version

VIEW_A = "warehouse.mv_trip_a"
VIEW_B = "warehouse.mv_trip_b"
VIEW_C = "warehouse.mv_trip_c"
VIEW_D = "warehouse.mv_trip_d"
VIEW_E = "warehouse.mv_trip_e"
VIEWS = (VIEW_A, VIEW_B, VIEW_C, VIEW_D, VIEW_E)

# (needs the pickup hour, needs the rate code) for each report and level.
NEEDS = {
    ("drilldown", "borough"): (False, False),
    ("drilldown", "zone"): (False, False),
    ("drilldown", "hour"): (True, False),
    ("pivot", "zone"): (True, False),
    ("pivot", "borough"): (True, False),
    ("rollup", "year"): (False, False),
    ("rollup", "month"): (False, False),
    ("rollup", "day"): (False, False),
    ("cardtip", "borough_daytype"): (False, False),
    ("rate_share", "year"): (False, True),
    ("rate_share", "month"): (False, True),
}

DATE_FREE_REPORTS = ("drilldown", "pivot")
MONTH_GRAIN_REPORTS = ("rate_share", "cardtip")

Builder = Callable[..., tuple[str, dict]]


def choose_static(report: str, level: str, filters: dict | None) -> str | None:
    """The summary table that covers this report, level and filters, or None.

    A has date, zone, payment type, vendor and taxi type. B adds the pickup hour,
    C adds the rate code. Nothing has both, so hour plus rate code is not covered.
    D is B without the date, the smallest table: it serves the reports that never
    group by date (drilldown and pivot) when no date filter is set. E is C at month
    grain with the weekend flag: it serves rate_share and cardtip, which only need
    the year and month or the weekday/weekend split, when no date filter is set.
    """
    needs_hour, needs_rate_code = NEEDS[(report, level)]
    given = {name for name, value in (filters or {}).items() if value is not None}
    needs_rate_code = needs_rate_code or "rate_code" in given
    if needs_hour and needs_rate_code:
        return None
    if report in MONTH_GRAIN_REPORTS and not given.intersection(DATE_FILTERS):
        return VIEW_E
    if (
        report in DATE_FREE_REPORTS
        and not needs_rate_code
        and not given.intersection(DATE_FILTERS)
    ):
        return VIEW_D
    if needs_hour:
        return VIEW_B
    if needs_rate_code:
        return VIEW_C
    return VIEW_A


async def available_views(connection: AsyncConnection[DictRow]) -> set[str]:
    cursor = await connection.execute(
        """
        SELECT schemaname || '.' || matviewname AS name
        FROM pg_matviews
        WHERE ispopulated AND schemaname || '.' || matviewname = ANY(%s)
        """,
        (list(VIEWS),),
    )
    return {row["name"] for row in await cursor.fetchall()}


async def resolve_version(
    connection: AsyncConnection[DictRow],
    report: str,
    level: str,
    filters: dict | None,
    version: str | None = None,
) -> str:
    """The version that really runs: mv becomes original when no table covers it."""
    requested = version or query_version()
    if (report, level) not in NEEDS:
        return "original"
    if requested != "mv":
        return requested
    view = choose_static(report, level, filters)
    if view is None or view not in await available_views(connection):
        return "original"
    return requested


async def build_for_run(
    connection: AsyncConnection[DictRow],
    report: str,
    level: str,
    filters: dict | None,
    original: Builder,
    rewrite: Builder,
    version: str | None = None,
) -> tuple[str, dict]:
    resolved = await resolve_version(connection, report, level, filters, version)
    return build_static(report, level, filters, original, rewrite, resolved)


def build_static(
    report: str,
    level: str,
    filters: dict | None,
    original: Builder,
    rewrite: Builder,
    version: str | None = None,
) -> tuple[str, dict]:
    version = version or query_version()
    if version == "original":
        return original(level, filters)
    if version in ("rewrite", "index"):
        return rewrite(level, filters)
    view = choose_static(report, level, filters)
    if view is None:
        return original(level, filters)
    return rewrite(level, filters, source=view_source(view))


__all__ = [
    "Source",
    "build_for_run",
    "build_static",
    "choose_static",
    "resolve_version",
    "VIEWS",
]
