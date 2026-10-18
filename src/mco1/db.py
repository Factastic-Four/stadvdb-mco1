from fastapi import Request
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from mco1.config import Settings

DatabasePool = AsyncConnectionPool[AsyncConnection[DictRow]]


def create_database_pool(settings: Settings) -> DatabasePool:
    return AsyncConnectionPool(
        connection_class=AsyncConnection[DictRow],
        conninfo=settings.database_url,
        min_size=settings.database_pool_min_size,
        max_size=settings.database_pool_max_size,
        timeout=settings.database_pool_timeout_seconds,
        kwargs={
            "autocommit": True,
            "connect_timeout": settings.database_connect_timeout_seconds,
            "options": (
                "-c statement_timeout="
                f"{settings.database_statement_timeout_milliseconds}"
            ),
            "row_factory": dict_row,
        },
        open=False,
    )


async def get_database_pool(request: Request) -> DatabasePool:
    return request.app.state.database_pool
