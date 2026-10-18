from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from typing import Any, cast

import httpx
import pytest
from psycopg.errors import QueryCanceled

from mco1.api.main import create_app
from mco1.config import Settings

UNREACHABLE_URL = "postgresql://unused:unused@127.0.0.1:1/unused"


def make_settings(database_url: str, mock_mode: bool) -> Settings:
    return Settings(
        database_url=database_url,
        frontend_origins=("http://localhost:5173",),
        database_pool_timeout_seconds=0.5,
        database_connect_timeout_seconds=1,
        mock_mode=mock_mode,
    )


@asynccontextmanager
async def api_client(
    database_url: str, mock_mode: bool
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings=make_settings(database_url, mock_mode))
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            yield client


@pytest.fixture
async def mock_client() -> AsyncIterator[httpx.AsyncClient]:
    async with api_client(UNREACHABLE_URL, mock_mode=True) as client:
        yield client


@pytest.fixture
async def real_client(sample_database_url: str) -> AsyncIterator[httpx.AsyncClient]:
    async with api_client(sample_database_url, mock_mode=False) as client:
        yield client


@pytest.fixture
async def offline_client() -> AsyncIterator[httpx.AsyncClient]:
    """Real mode, but the database cannot be reached."""
    async with api_client(UNREACHABLE_URL, mock_mode=False) as client:
        yield client


# These tests use the query template registered as report "example" (see the
# example_report fixture in conftest.py). The app itself has no reports yet.
pytestmark = pytest.mark.usefixtures("example_report")


# ---------------------------------------------------------------- GET /api/reports


@pytest.mark.anyio
async def test_given_mock_mode_when_listing_reports_then_example_is_available(
    mock_client: httpx.AsyncClient,
) -> None:
    response = await mock_client.get("/api/reports")

    assert response.status_code == 200
    reports = {item["id"]: item for item in response.json()}
    assert list(reports) == ["example"]
    assert reports["example"]["available"]
    assert reports["example"]["levels"] == ["borough", "payment_type"]
    assert reports["example"]["default_level"] == "borough"
    assert "rate_code" in reports["example"]["filters"]


@pytest.mark.anyio
async def test_given_real_mode_when_listing_reports_then_example_is_available(
    offline_client: httpx.AsyncClient,
) -> None:
    response = await offline_client.get("/api/reports")

    available = {item["id"]: item["available"] for item in response.json()}
    assert available == {"example": True}


@pytest.mark.anyio
async def test_given_no_reports_registered_when_listing_then_empty_list(
    mock_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mco1.api import reports

    monkeypatch.setattr(reports, "REPORTS", {})

    response = await mock_client.get("/api/reports")

    assert response.status_code == 200
    assert response.json() == []


# ------------------------------------------------------------------- mock mode


@pytest.mark.anyio
async def test_given_mock_mode_when_requesting_any_level_then_shape_is_the_contract(
    mock_client: httpx.AsyncClient,
) -> None:
    for level in ("borough", "payment_type"):
        response = await mock_client.get(
            "/api/reports/example", params={"level": level}
        )
        body = response.json()
        assert response.status_code == 200, level
        assert set(body) == {
            "report",
            "level",
            "next_level",
            "columns",
            "rows",
            "totals",
            "query_ms",
            "version",
            "requested_version",
        }
        assert body["report"] == "example"
        assert body["level"] == level
        assert body["rows"], level
        assert all(len(row) == len(body["columns"]) for row in body["rows"])
        assert isinstance(body["totals"], dict)


@pytest.mark.anyio
async def test_given_no_level_when_requesting_mock_report_then_default_level_is_used(
    mock_client: httpx.AsyncClient,
) -> None:
    response = await mock_client.get("/api/reports/example")

    body = response.json()
    assert body["level"] == "borough"
    assert body["next_level"] == "payment_type"
    assert body["columns"] == ["label", "trips"]
    assert body["rows"][0] == ["Manhattan", 19]
    assert body["totals"] == {"trips": 34}


# --------------------------------------------------- invalid requests, both modes


@pytest.fixture(params=["mock", "real_offline"])
async def validating_client(request) -> AsyncIterator[httpx.AsyncClient]:
    """Invalid requests must be refused before any database is touched."""
    mock_mode = request.param == "mock"
    async with api_client(UNREACHABLE_URL, mock_mode=mock_mode) as client:
        yield client


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({"level": "galaxy"}, "Unknown level 'galaxy'"),
        ({"date_from": "15/01/2025"}, "date_from must be a date"),
        ({"date_to": "soon"}, "date_to must be a date"),
        (
            {"date_from": "2025-02-01", "date_to": "2025-01-01"},
            "date_from must not be after date_to",
        ),
        ({"zone": "Astoria"}, "zone must be a whole number"),
        ({"vendor": "1.5"}, "vendor must be a whole number"),
        ({"taxi_type": "green"}, "taxi_type must be a whole number"),
    ],
)
@pytest.mark.anyio
async def test_given_invalid_parameter_when_requesting_report_then_400_with_message(
    validating_client: httpx.AsyncClient,
    params: dict[str, str],
    message: str,
) -> None:
    response = await validating_client.get("/api/reports/example", params=params)

    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert "Traceback" not in response.text


@pytest.mark.anyio
async def test_given_filter_the_report_does_not_accept_then_400(
    validating_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mco1.api import reports

    narrow = dict(reports.REPORTS["example"], filters=("date_from", "date_to"))
    monkeypatch.setitem(reports.REPORTS, "example", narrow)

    response = await validating_client.get(
        "/api/reports/example", params={"rate_code": "1"}
    )

    assert response.status_code == 400
    assert "Filter 'rate_code' is not allowed" in response.json()["detail"]


@pytest.mark.anyio
async def test_given_unknown_report_when_requesting_then_404(
    validating_client: httpx.AsyncClient,
) -> None:
    response = await validating_client.get("/api/reports/nonsense")

    assert response.status_code == 404
    assert response.json() == {"detail": "Unknown report 'nonsense'."}


# ------------------------------------------------------------------- real mode
# Expected numbers are copied from the comments in tests/fixtures/sample_trips.sql.


@pytest.mark.anyio
async def test_given_real_mode_when_requesting_report_then_rows_match_hand_numbers(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get("/api/reports/example")

    body = response.json()
    assert response.status_code == 200
    assert body["level"] == "borough"
    assert body["next_level"] == "payment_type"
    assert body["rows"] == [
        ["Manhattan", 22],
        ["Queens", 9],
        ["Brooklyn", 5],
        ["Not recorded", 2],
    ]
    assert body["totals"] == {"trips": 38}


@pytest.mark.anyio
async def test_given_real_mode_when_requesting_report_then_query_ms_is_reported(
    real_client: httpx.AsyncClient,
) -> None:
    body = (await real_client.get("/api/reports/example")).json()

    assert isinstance(body["query_ms"], float)
    assert body["query_ms"] > 0


@pytest.mark.anyio
async def test_given_taxi_type_all_when_requesting_report_then_rows_equal_no_filter(
    real_client: httpx.AsyncClient,
) -> None:
    plain = (await real_client.get("/api/reports/example")).json()
    everything = (
        await real_client.get("/api/reports/example", params={"taxi_type": "all"})
    ).json()

    assert everything["rows"] == plain["rows"]
    assert everything["totals"] == plain["totals"]


@pytest.mark.anyio
async def test_given_taxi_type_when_requesting_sql_then_it_is_a_bound_parameter(
    real_client: httpx.AsyncClient,
) -> None:
    body = (
        await real_client.get("/api/reports/example/sql", params={"taxi_type": "2"})
    ).json()

    assert "f.taxi_type_key = %(taxi_type)s" in body["sql"]
    assert body["parameters"] == {"taxi_type": 2}


@pytest.mark.anyio
async def test_given_date_range_when_requesting_report_then_filter_reaches_the_query(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/example",
        params={"date_from": "2025-02-10", "date_to": "2025-02-10"},
    )

    assert response.json()["rows"] == [
        ["Manhattan", 4],
        ["Brooklyn", 2],
        ["Queens", 2],
        ["Not recorded", 1],
    ]


@pytest.mark.anyio
async def test_given_filter_matching_nothing_when_requesting_report_then_empty_rows(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/example", params={"borough": "Atlantis"}
    )

    assert response.status_code == 200
    assert response.json()["rows"] == []
    assert response.json()["totals"] == {"trips": 0}


@pytest.mark.anyio
async def test_given_database_down_when_requesting_report_then_503_is_safe(
    offline_client: httpx.AsyncClient,
) -> None:
    response = await offline_client.get("/api/reports/example")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable."}
    assert "127.0.0.1" not in response.text


@pytest.mark.anyio
async def test_given_report_without_a_query_when_requesting_real_mode_then_501(
    real_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mco1.api import reports

    unfinished = dict(reports.REPORTS["example"], run=None)
    monkeypatch.setitem(reports.REPORTS, "example", unfinished)

    response = await real_client.get("/api/reports/example")

    assert response.status_code == 501
    assert response.json() == {"detail": "Report 'example' is not implemented yet."}


# ------------------------------------------------------ GET /api/reports/{id}/sql


@pytest.mark.anyio
async def test_given_filters_when_requesting_sql_then_query_and_bound_parameters(
    validating_client: httpx.AsyncClient,
) -> None:
    response = await validating_client.get(
        "/api/reports/example/sql",
        params={"level": "payment_type", "borough": "Manhattan", "vendor": "2"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["report"] == "example"
    assert body["level"] == "payment_type"
    assert body["sql"].startswith("SELECT")
    assert "%(borough)s" in body["sql"]
    assert "Manhattan" not in body["sql"]
    assert body["parameters"] == {"borough": "Manhattan", "vendor": 2}


@pytest.mark.anyio
async def test_given_no_level_when_requesting_sql_then_default_level_is_used(
    validating_client: httpx.AsyncClient,
) -> None:
    response = await validating_client.get("/api/reports/example/sql")

    assert response.status_code == 200
    assert response.json()["level"] == "borough"
    assert response.json()["parameters"] == {}


@pytest.mark.anyio
async def test_given_invalid_parameter_when_requesting_sql_then_same_400(
    validating_client: httpx.AsyncClient,
) -> None:
    response = await validating_client.get(
        "/api/reports/example/sql", params={"level": "galaxy"}
    )

    assert response.status_code == 400
    assert "Unknown level 'galaxy'" in response.json()["detail"]


@pytest.mark.anyio
async def test_given_unknown_report_when_requesting_sql_then_404(
    validating_client: httpx.AsyncClient,
) -> None:
    response = await validating_client.get("/api/reports/nope/sql")

    assert response.status_code == 404


@pytest.mark.anyio
async def test_given_report_without_a_builder_when_requesting_sql_then_501(
    mock_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from mco1.api import reports

    without_builder = {**reports.REPORTS["example"], "build": None}
    monkeypatch.setitem(reports.REPORTS, "example", without_builder)

    response = await mock_client.get("/api/reports/example/sql")

    assert response.status_code == 501


# ------------------------------------------------------------ statement timeout


class CancelledConnection:
    async def execute(self, query: str, parameters: dict) -> None:
        raise QueryCanceled("canceling statement due to statement timeout")


class CancellingPool:
    async def open(self, wait: bool = False) -> None:
        return None

    async def close(self) -> None:
        return None

    @asynccontextmanager
    async def connection(self, timeout: float) -> AsyncIterator[CancelledConnection]:
        yield CancelledConnection()


@pytest.mark.anyio
async def test_given_query_hits_statement_timeout_when_requesting_then_504() -> None:
    settings = replace(
        make_settings(UNREACHABLE_URL, mock_mode=False),
        database_statement_timeout_milliseconds=2_000,
    )
    app = create_app(
        settings=settings,
        pool_factory=lambda _settings: cast(Any, CancellingPool()),
    )
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            response = await client.get("/api/reports/example")

    assert response.status_code == 504
    assert response.json() == {"detail": "The query took longer than 2 seconds."}
