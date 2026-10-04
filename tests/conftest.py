import os
import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[1]
SQL_FILES = [
    ROOT / "schema" / "initial-schema.sql",
    ROOT / "schema" / "seed.sql",
    ROOT / "tests" / "fixtures" / "sample_trips.sql",
]


@pytest.fixture(scope="session")
def sample_database_url() -> Iterator[str]:
    """Create a throwaway database with schema + seed + sample trips, then drop it.

    The server comes from DATABASE_URL but the dev database itself is never
    written to: all work happens in a new database named mco1_test_<random>.
    """
    load_dotenv()
    server_url = os.getenv("DATABASE_URL")
    if server_url is None:
        pytest.skip("DATABASE_URL is not set")
    try:
        server = psycopg.connect(server_url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL is not reachable")

    name = f"mco1_test_{uuid.uuid4().hex[:8]}"
    with server:
        server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        test_url = make_conninfo(server_url, dbname=name)
        try:
            with psycopg.connect(test_url, autocommit=True) as setup:
                for path in SQL_FILES:
                    setup.execute(path.read_text())
            yield test_url
        finally:
            drop = sql.SQL("DROP DATABASE {} WITH (FORCE)")
            server.execute(drop.format(sql.Identifier(name)))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def connection(sample_database_url: str):
    async with await psycopg.AsyncConnection.connect(
        sample_database_url, autocommit=True, row_factory=dict_row
    ) as conn:
        yield conn


# The app has no reports until the team picks them. Tests that need one register
# the query template as report "example" (and fake mock rows) for their duration.
EXAMPLE_MOCK_ROWS = {
    "borough": [
        ("Manhattan", 19),
        ("Queens", 8),
        ("Brooklyn", 5),
        ("Not recorded", 2),
    ],
    "payment_type": [
        ("Credit card", 24),
        ("Cash", 6),
        ("Flex Fare trip", 2),
        ("No charge", 1),
        ("Not recorded", 1),
    ],
}


@pytest.fixture
def example_report(monkeypatch: pytest.MonkeyPatch) -> str:
    from mco1.api import mock_data, reports
    from mco1.api.queries import _template

    entry = {
        "title": "Example report",
        "operation": "Template",
        "levels": tuple(_template.LEVELS),
        "default_level": _template.DEFAULT_LEVEL,
        "filters": reports.SHARED_FILTERS,
        "columns": lambda level: ["label", "trips"],
        "totals": reports._sum_trips,
        "next_level": {"borough": "payment_type", "payment_type": None}.get,
        "run": _template.template,
    }
    monkeypatch.setitem(reports.REPORTS, "example", entry)
    monkeypatch.setitem(mock_data.MOCK_ROWS, "example", EXAMPLE_MOCK_ROWS)
    return "example"
