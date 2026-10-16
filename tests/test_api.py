from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from psycopg.errors import UndefinedTable
from psycopg_pool import PoolTimeout

from mco1.api.main import create_app
from mco1.config import Settings


class FakeCursor:
    def __init__(self, rows: list[dict[str, Any]]) -> None:
        self.rows = rows

    async def fetchall(self) -> list[dict[str, Any]]:
        return self.rows


class FakeConnection:
    def __init__(self, pool: "FakePool") -> None:
        self.pool = pool

    async def execute(
        self, query: str, parameters: tuple[str, ...] | None = None
    ) -> FakeCursor:
        self.pool.executed.append((query, parameters))
        if self.pool.query_error is not None:
            raise self.pool.query_error
        return FakeCursor(self.pool.rows_by_query(query, parameters))


class FakeConnectionContext:
    def __init__(self, pool: "FakePool") -> None:
        self.pool = pool

    async def __aenter__(self) -> FakeConnection:
        if self.pool.connection_error is not None:
            raise self.pool.connection_error
        return FakeConnection(self.pool)

    async def __aexit__(self, *args: object) -> None:
        return None


class FakePool:
    def __init__(
        self,
        rows_by_query: Callable[[str, tuple[str, ...] | None], list[dict[str, Any]]]
        | None = None,
        connection_error: Exception | None = None,
        query_error: Exception | None = None,
    ) -> None:
        self.rows_by_query = rows_by_query or (lambda _query, _parameters: [])
        self.connection_error = connection_error
        self.query_error = query_error
        self.executed: list[tuple[str, tuple[str, ...] | None]] = []
        self.opened = False
        self.closed = False

    async def open(self, wait: bool = False) -> None:
        self.opened = True

    async def close(self) -> None:
        self.closed = True

    def connection(self, timeout: float) -> FakeConnectionContext:
        return FakeConnectionContext(self)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="postgresql://unused:unused@127.0.0.1:1/unused",
        frontend_origins=("http://localhost:5173",),
    )


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@asynccontextmanager
async def client_for_pool(
    settings: Settings, pool: FakePool
) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(settings=settings, pool_factory=lambda _settings: pool)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            yield client


@pytest.mark.anyio
async def test_given_database_unavailable_when_checking_liveness_then_api_is_healthy(
    settings: Settings,
) -> None:
    pool = FakePool(connection_error=PoolTimeout("database is offline"))

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert pool.executed == []
    assert pool.opened is True
    assert pool.closed is True


@pytest.mark.anyio
async def test_given_configured_frontend_when_preflight_requested_then_cors_is_allowed(
    settings: Settings,
) -> None:
    pool = FakePool()

    async with client_for_pool(settings, pool) as client:
        response = await client.options(
            "/api/filters/zones",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


@pytest.mark.anyio
async def test_given_database_available_when_checking_readiness_then_api_is_ready(
    settings: Settings,
) -> None:
    pool = FakePool()

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/health/db")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert pool.executed[0][0] == "SELECT 1"


@pytest.mark.anyio
async def test_given_database_unavailable_when_checking_readiness_then_503_is_safe(
    settings: Settings,
) -> None:
    pool = FakePool(connection_error=PoolTimeout("contains internal detail"))

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/health/db")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable."}
    assert "internal" not in response.text


@pytest.mark.parametrize(
    ("path", "table_name", "rows", "expected"),
    [
        (
            "/api/filters/boroughs",
            "warehouse.dim_location",
            [{"id": "Bronx", "label": "Bronx"}],
            [{"id": "Bronx", "label": "Bronx"}],
        ),
        (
            "/api/filters/zones",
            "warehouse.dim_location",
            [{"id": -1, "label": "Not recorded", "borough": None}],
            [{"id": -1, "label": "Not recorded", "borough": None}],
        ),
        (
            "/api/filters/vendors",
            "warehouse.dim_vendor",
            [{"id": 1, "label": "Creative Mobile Technologies"}],
            [{"id": 1, "label": "Creative Mobile Technologies"}],
        ),
        (
            "/api/filters/payment-types",
            "warehouse.dim_payment_type",
            [{"id": 5, "label": "Unknown"}],
            [{"id": 5, "label": "Unknown"}],
        ),
        (
            "/api/filters/rate-codes",
            "warehouse.dim_rate_code",
            [{"id": 99, "label": "Not recorded"}],
            [{"id": 99, "label": "Not recorded"}],
        ),
        (
            "/api/filters/taxi-types",
            "warehouse.dim_taxi_type",
            [{"id": 2, "label": "Green"}],
            [{"id": 2, "label": "Green"}],
        ),
        (
            "/api/filters/trip-types",
            "warehouse.dim_trip_type",
            [{"id": 3, "label": "Not recorded"}],
            [{"id": 3, "label": "Not recorded"}],
        ),
    ],
)
@pytest.mark.anyio
async def test_given_loaded_dimension_when_requesting_filter_then_options_are_typed(
    settings: Settings,
    path: str,
    table_name: str,
    rows: list[dict[str, Any]],
    expected: list[dict[str, Any]],
) -> None:
    pool = FakePool(rows_by_query=lambda _query, _parameters: rows)

    async with client_for_pool(settings, pool) as client:
        response = await client.get(path)

    assert response.status_code == 200
    assert response.json() == expected
    assert table_name in pool.executed[0][0]
    assert "ORDER BY" in pool.executed[0][0]


@pytest.mark.anyio
async def test_given_borough_when_requesting_zones_then_query_uses_bound_parameter(
    settings: Settings,
) -> None:
    rows = [{"id": 18, "label": "Bedford", "borough": "Brooklyn"}]
    pool = FakePool(rows_by_query=lambda _query, _parameters: rows)

    async with client_for_pool(settings, pool) as client:
        response = await client.get(
            "/api/filters/zones", params={"borough": "Brooklyn"}
        )

    query, parameters = pool.executed[0]
    assert response.status_code == 200
    assert response.json() == rows
    assert "borough = %s" in query
    assert "Brooklyn" not in query
    assert parameters == ("Brooklyn",)


@pytest.mark.anyio
async def test_given_empty_dimension_when_requesting_filter_then_empty_list_is_returned(
    settings: Settings,
) -> None:
    pool = FakePool()

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/api/filters/vendors")

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.anyio
async def test_given_missing_schema_when_requesting_filter_then_503_is_safe(
    settings: Settings,
) -> None:
    pool = FakePool(query_error=UndefinedTable("raw database exception"))

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/api/filters/vendors")

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Required warehouse dimension tables are unavailable."
    }
    assert "raw database exception" not in response.text


@pytest.mark.anyio
async def test_given_database_unavailable_when_requesting_filter_then_503_is_safe(
    settings: Settings,
) -> None:
    pool = FakePool(connection_error=PoolTimeout("raw connection exception"))

    async with client_for_pool(settings, pool) as client:
        response = await client.get("/api/filters/vendors")

    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable."}
    assert "raw connection exception" not in response.text


def test_given_any_route_then_it_lives_under_api_or_health() -> None:
    """The Vite dev server proxies only /api, so other paths 404 from the frontend."""
    app = create_app(
        settings=Settings(
            database_url="postgresql://unused:unused@127.0.0.1:1/unused",
            frontend_origins=("http://localhost:5173",),
        )
    )
    # The OpenAPI schema lists every API route. FastAPI's own /docs pages and the
    # static frontend mount are not in it, so they are not checked.
    paths = list(app.openapi()["paths"])

    outside = [p for p in paths if not p.startswith(("/api/", "/health"))]
    assert outside == []
    assert "/api/filters/zones" in paths
    assert "/api/reports" in paths
