import asyncio
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import LiteralString, cast

import psycopg
import pytest
from dotenv import load_dotenv
from psycopg import sql
from psycopg.conninfo import make_conninfo
from psycopg.rows import DictRow, dict_row

from mco1.config import query_version
from mco1.setup import sql_statements

ROOT = Path(__file__).resolve().parents[1]
SQL_FILES = [
    ROOT / "schema" / "initial-schema.sql",
    ROOT / "schema" / "seed.sql",
    ROOT / "tests" / "fixtures" / "sample_trips.sql",
]


ASYNCIO_OPTIONS: dict[str, object] = (
    {"loop_factory": asyncio.SelectorEventLoop} if sys.platform == "win32" else {}
)

OPTIMIZATIONS_BY_VERSION = {
    "index": ["optimizations.sql"],
    "mv": ["summary_tables.sql"],
}


def optimization_files() -> list[Path]:
    """The indexes or summary tables the query version under test reads."""
    return [
        ROOT / "schema" / name
        for name in OPTIMIZATIONS_BY_VERSION.get(query_version(), [])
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
                    setup.execute(cast(LiteralString, path.read_text()))
                for path in optimization_files():
                    for statement in sql_statements(path.read_text()):
                        setup.execute(cast(LiteralString, statement))
            yield test_url
        finally:
            drop = sql.SQL("DROP DATABASE {} WITH (FORCE)")
            server.execute(drop.format(sql.Identifier(name)))


@pytest.fixture
def anyio_backend() -> tuple[str, dict[str, object]]:
    return "asyncio", ASYNCIO_OPTIONS


@pytest.fixture
async def connection(sample_database_url: str):
    connecting = psycopg.AsyncConnection[DictRow].connect(
        sample_database_url, autocommit=True, row_factory=dict_row
    )
    async with await connecting as conn:
        yield conn


# Tests of the report plumbing (API, bench) run against the query template, which
# this fixture registers as the only report, "example", with fake mock rows.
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
        "build": _template.build_template,
    }
    monkeypatch.setattr(reports, "REPORTS", {"example": entry})
    monkeypatch.setitem(mock_data.MOCK_ROWS, "example", EXAMPLE_MOCK_ROWS)
    return "example"


ZONES_CSV = (
    '"LocationID","Borough","Zone","service_zone"\n'
    '1,"EWR","Newark Airport","EWR"\n'
    '74,"Manhattan","East Harlem North","Boro Zone"\n'
    '75,"Manhattan","East Harlem South","Boro Zone"\n'
    '264,"Unknown","N/A","N/A"\n'
    '265,"N/A","Outside of NYC","N/A"\n'
)


@pytest.fixture
def etl_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """An EMPTY throwaway database (the loader builds the schema itself).

    The zone lookup is a 5-row file in tmp_path, so tests never download anything.
    """
    from mco1.etl import schema

    zones = tmp_path / "taxi_zone_lookup.csv"
    zones.write_text(ZONES_CSV)
    monkeypatch.setattr(schema, "ZONE_FILE", zones)

    load_dotenv()
    server_url = os.getenv("DATABASE_URL")
    if server_url is None:
        pytest.skip("DATABASE_URL is not set")
    try:
        server = psycopg.connect(server_url, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("PostgreSQL is not reachable")

    name = f"mco1_etl_test_{uuid.uuid4().hex[:8]}"
    with server:
        server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield make_conninfo(server_url, dbname=name)
        finally:
            drop = sql.SQL("DROP DATABASE {} WITH (FORCE)")
            server.execute(drop.format(sql.Identifier(name)))
