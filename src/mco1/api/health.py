import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request, status
from psycopg_pool import AsyncConnectionPool, PoolClosed, PoolTimeout

from mco1.api.models import ErrorResponse, HealthResponse
from mco1.db import get_database_pool

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def application_health() -> HealthResponse:
    return HealthResponse(status="ok")


@router.get(
    "/health/db",
    response_model=HealthResponse,
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse}},
)
async def database_health(
    request: Request,
    pool: Annotated[AsyncConnectionPool, Depends(get_database_pool)],
) -> HealthResponse:
    timeout_seconds = request.app.state.settings.database_pool_timeout_seconds
    try:
        async with pool.connection(timeout=timeout_seconds) as connection:
            await connection.execute("SELECT 1")
    except (psycopg.Error, PoolClosed, PoolTimeout) as error:
        logger.warning(
            "Database readiness check failed (%s)", type(error).__name__, exc_info=True
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        ) from error

    return HealthResponse(status="ok")
