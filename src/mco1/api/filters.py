import logging
from collections.abc import Mapping, Sequence
from typing import Annotated, Any, LiteralString, cast

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from psycopg.errors import UndefinedColumn, UndefinedTable
from psycopg_pool import PoolClosed, PoolTimeout

from mco1.api.models import ErrorResponse, FilterOption, ZoneFilterOption
from mco1.db import DatabasePool, get_database_pool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/filters", tags=["filters"])

SCHEMA_ERROR_RESPONSE: dict[int | str, dict[str, Any]] = {
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse}
}


async def _fetch_rows(
    request: Request,
    pool: DatabasePool,
    query: str,
    parameters: Sequence[Any] | Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    timeout_seconds = request.app.state.settings.database_pool_timeout_seconds
    try:
        async with pool.connection(timeout=timeout_seconds) as connection:
            cursor = await connection.execute(cast(LiteralString, query), parameters)
            return await cursor.fetchall()
    except (UndefinedColumn, UndefinedTable) as error:
        logger.warning(
            "Required warehouse schema is unavailable (%s)",
            type(error).__name__,
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Required warehouse dimension tables are unavailable.",
        ) from error
    except (psycopg.Error, PoolClosed, PoolTimeout) as error:
        logger.warning(
            "Filter query failed because the database is unavailable (%s)",
            type(error).__name__,
            exc_info=True,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        ) from error


@router.get(
    "/boroughs",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_boroughs(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT DISTINCT borough AS id, borough AS label
        FROM warehouse.dim_location
        WHERE borough IS NOT NULL
        ORDER BY borough
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]


@router.get(
    "/zones",
    response_model=list[ZoneFilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_zones(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
    borough: Annotated[str | None, Query(min_length=1)] = None,
) -> list[ZoneFilterOption]:
    query = """
        SELECT location_key AS id, zone AS label, borough
        FROM warehouse.dim_location
        WHERE zone IS NOT NULL
    """
    parameters = None
    if borough is not None:
        query += " AND borough = %s"
        parameters = (borough,)
    query += " ORDER BY zone, location_key"

    rows = await _fetch_rows(request, pool, query, parameters)
    return [ZoneFilterOption.model_validate(row) for row in rows]


@router.get(
    "/vendors",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_vendors(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT vendor_key AS id, vendor_name AS label
        FROM warehouse.dim_vendor
        ORDER BY vendor_name, vendor_key
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]


@router.get(
    "/payment-types",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_payment_types(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT payment_type_key AS id, payment_type_name AS label
        FROM warehouse.dim_payment_type
        ORDER BY payment_type_name, payment_type_key
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]


@router.get(
    "/rate-codes",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_rate_codes(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT rate_code_key AS id, rate_code_name AS label
        FROM warehouse.dim_rate_code
        ORDER BY rate_code_name, rate_code_key
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]


@router.get(
    "/trip-types",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_trip_types(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT trip_type_key AS id, trip_type_name AS label
        FROM warehouse.dim_trip_type
        ORDER BY trip_type_name, trip_type_key
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]


@router.get(
    "/taxi-types",
    response_model=list[FilterOption],
    responses=SCHEMA_ERROR_RESPONSE,
)
async def list_taxi_types(
    request: Request,
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> list[FilterOption]:
    rows = await _fetch_rows(
        request,
        pool,
        """
        SELECT taxi_type_key AS id, taxi_type_name AS label
        FROM warehouse.dim_taxi_type
        ORDER BY taxi_type_name, taxi_type_key
        """,
    )
    return [FilterOption.model_validate(row) for row in rows]
