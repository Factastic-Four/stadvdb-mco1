import asyncio
from pathlib import Path

import httpx
import pytest
from test_reports_api import UNREACHABLE_URL, api_client

from mco1.api.queries.summary import resolve_version
from mco1.config import (
    DEFAULT_QUERY_VERSION,
    DEFAULT_STATEMENT_TIMEOUT_MILLISECONDS,
    QUERY_VERSIONS,
    Settings,
    query_version,
)
from mco1.setup import ROOT, sql_statements

SUMMARY_FILE = ROOT / "schema" / "summary_tables.sql"
DROP_FILE = ROOT / "schema" / "drop_optimizations.sql"
ENV_EXAMPLE = ROOT / ".env.example"
UNCOVERED = {"level": "zone", "rate_code": 1}


@pytest.fixture
async def real_client(sample_database_url: str):
    async with api_client(sample_database_url, mock_mode=False) as client:
        yield client


@pytest.fixture
async def mock_client():
    async with api_client(UNREACHABLE_URL, mock_mode=True) as client:
        yield client


def env_example_value(name: str) -> str:
    for line in Path(ENV_EXAMPLE).read_text().splitlines():
        key, _, value = line.partition("=")
        if key == name:
            return value
    raise AssertionError(f"{name} is missing from .env.example")


def test_given_no_environment_when_reading_the_default_then_it_is_mv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("MCO1_QUERY_VERSION", raising=False)

    settings = Settings(database_url="x", frontend_origins=("http://localhost",))

    assert query_version() == "mv"
    assert DEFAULT_QUERY_VERSION == settings.query_version == "mv"


def test_given_no_environment_when_reading_settings_then_the_timeout_is_120_seconds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("DATABASE_STATEMENT_TIMEOUT_MILLISECONDS", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost/db")

    settings = Settings.from_environment()

    assert settings.database_statement_timeout_milliseconds == 120_000
    assert Settings.database_statement_timeout_milliseconds == 120_000
    assert DEFAULT_STATEMENT_TIMEOUT_MILLISECONDS == 120_000


def test_given_env_example_when_reading_then_it_documents_the_new_defaults() -> None:
    assert env_example_value("MCO1_QUERY_VERSION") == DEFAULT_QUERY_VERSION
    assert env_example_value("DATABASE_STATEMENT_TIMEOUT_MILLISECONDS") == "120000"


@pytest.mark.anyio
async def test_given_no_version_when_requesting_then_the_server_default_is_used(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get("/api/reports/rollup", params={"level": "year"})

    body = response.json()
    assert response.status_code == 200
    assert body["version"] == body["requested_version"] == "mv"
    assert body["query_ms"] > 0


@pytest.mark.anyio
@pytest.mark.parametrize("version", QUERY_VERSIONS)
async def test_given_a_version_when_requesting_then_it_is_used_and_returned(
    real_client: httpx.AsyncClient, version: str
) -> None:
    response = await real_client.get(
        "/api/reports/rollup", params={"level": "month", "version": version}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["version"] == body["requested_version"] == version
    assert isinstance(body["query_ms"], float)


@pytest.mark.anyio
async def test_given_every_version_when_requesting_then_the_rows_are_identical(
    real_client: httpx.AsyncClient,
) -> None:
    rows = {}
    for version in QUERY_VERSIONS:
        response = await real_client.get(
            "/api/reports/drilldown", params={"level": "zone", "version": version}
        )
        rows[version] = response.json()["rows"]

    assert rows["rewrite"] == rows["index"] == rows["mv"] == rows["original"]


@pytest.mark.anyio
async def test_given_mv_but_a_filter_no_table_covers_when_requesting_then_it_falls_back(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/pivot", params={**UNCOVERED, "version": "mv"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["requested_version"] == "mv"
    assert body["version"] == "original"


@pytest.mark.anyio
@pytest.mark.parametrize("bad", ["fast", "MV", "mv;drop", "0"])
async def test_given_an_unknown_version_when_requesting_then_400_like_other_fields(
    real_client: httpx.AsyncClient, bad: str
) -> None:
    response = await real_client.get(
        "/api/reports/rollup", params={"level": "year", "version": bad}
    )

    assert response.status_code == 400
    assert response.json() == {
        "detail": f"Unknown version '{bad}'. Choose one of: "
        "original, rewrite, index, mv"
    }


@pytest.mark.anyio
async def test_given_an_empty_version_when_requesting_then_the_default_is_used(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/rollup", params={"level": "year", "version": ""}
    )

    assert response.status_code == 200
    assert response.json()["version"] == "mv"


@pytest.mark.anyio
async def test_given_concurrent_requests_when_versions_differ_then_none_leak(
    real_client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MCO1_QUERY_VERSION", "index")
    versions = ["original", "mv", "rewrite", "mv", "original", "index"] * 3

    responses = await asyncio.gather(
        *(
            real_client.get(
                "/api/reports/rollup", params={"level": "day", "version": version}
            )
            for version in versions
        )
    )

    assert [r.json()["version"] for r in responses] == versions
    assert query_version() == "index"


@pytest.mark.anyio
async def test_given_a_version_when_asking_for_sql_then_it_is_that_versions_sql(
    real_client: httpx.AsyncClient,
) -> None:
    sql = {}
    for version in ("original", "rewrite", "mv"):
        response = await real_client.get(
            "/api/reports/rollup/sql", params={"level": "year", "version": version}
        )
        assert response.status_code == 200
        sql[version] = response.json()

    assert sql["original"]["version"] == "original"
    assert "warehouse.fact_trip" in sql["original"]["sql"]
    assert "WITH g AS" in sql["rewrite"]["sql"]
    assert "warehouse.fact_trip" in sql["rewrite"]["sql"]
    assert sql["mv"]["version"] == "mv"
    assert "warehouse.mv_trip_a" in sql["mv"]["sql"]


@pytest.mark.anyio
async def test_given_an_uncovered_request_when_asking_for_sql_then_it_is_the_original(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/pivot/sql", params={**UNCOVERED, "version": "mv"}
    )

    body = response.json()
    assert body["requested_version"] == "mv"
    assert body["version"] == "original"
    assert "mv_trip" not in body["sql"]


@pytest.mark.anyio
async def test_given_an_invalid_version_when_asking_for_sql_then_400(
    real_client: httpx.AsyncClient,
) -> None:
    response = await real_client.get(
        "/api/reports/rollup/sql", params={"version": "fast"}
    )

    assert response.status_code == 400


@pytest.mark.anyio
async def test_given_mock_mode_when_requesting_a_version_then_it_is_echoed(
    mock_client: httpx.AsyncClient,
) -> None:
    response = await mock_client.get(
        "/api/reports/rollup", params={"level": "year", "version": "index"}
    )

    body = response.json()
    assert response.status_code == 200
    assert body["version"] == body["requested_version"] == "index"


@pytest.mark.anyio
async def test_given_views_missing_or_present_when_resolving_then_mv_falls_back(
    connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MCO1_QUERY_VERSION", raising=False)
    async with connection.transaction(force_rollback=True):
        for statement in sql_statements(DROP_FILE.read_text()):
            await connection.execute(statement)

        missing = await resolve_version(connection, "drilldown", "zone", {}, "mv")
        kept = await resolve_version(connection, "drilldown", "zone", {}, "rewrite")

        for statement in sql_statements(SUMMARY_FILE.read_text()):
            await connection.execute(statement)

        covered = await resolve_version(connection, "drilldown", "zone", {}, "mv")
        uncovered = await resolve_version(
            connection, "pivot", "zone", {"rate_code": 1}, "mv"
        )
        default = await resolve_version(connection, "drilldown", "zone", {})
        unknown_report = await resolve_version(
            connection, "example", "borough", {}, "mv"
        )

    assert missing == "original"
    assert kept == "rewrite"
    assert covered == "mv"
    assert uncovered == "original"
    assert default == "mv"
    assert unknown_report == "original"
