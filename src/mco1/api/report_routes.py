import logging
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from psycopg_pool import AsyncConnectionPool, PoolClosed, PoolTimeout

from mco1.api import reports
from mco1.api.models import ErrorResponse, ReportInfo, ReportResponse
from mco1.db import get_database_pool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])

ERRORS = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
    status.HTTP_501_NOT_IMPLEMENTED: {"model": ErrorResponse},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
}


@router.get("", response_model=list[ReportInfo])
async def list_reports(request: Request) -> list[dict]:
    mock_mode = request.app.state.settings.mock_mode
    return [reports.report_info(report_id, mock_mode) for report_id in reports.REPORTS]


@router.get("/{report_id}", response_model=ReportResponse, responses=ERRORS)
async def get_report(
    request: Request,
    report_id: str,
    pool: Annotated[AsyncConnectionPool, Depends(get_database_pool)],
    level: Annotated[
        str | None, Query(description="Granularity of the grouping")
    ] = None,
    date_from: Annotated[str | None, Query(description="YYYY-MM-DD")] = None,
    date_to: Annotated[str | None, Query(description="YYYY-MM-DD")] = None,
    borough: str | None = None,
    zone: str | None = None,
    payment_type: str | None = None,
    vendor: str | None = None,
    rate_code: str | None = None,
) -> dict:
    # The filter values arrive as text so that a bad value is a clear 400, not a 422.
    if report_id not in reports.REPORTS:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Unknown report '{report_id}'.")
    report = reports.REPORTS[report_id]
    level = level or report["default_level"]
    raw = {
        "date_from": date_from,
        "date_to": date_to,
        "borough": borough,
        "zone": zone,
        "payment_type": payment_type,
        "vendor": vendor,
        "rate_code": rate_code,
    }
    try:
        filters = reports.parse_filters(raw)
        reports.validate(report_id, level, filters)
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error

    settings = request.app.state.settings
    if settings.mock_mode:
        rows = reports.mock_rows(report_id, level)
    elif report["run"] is None:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            f"Report '{report_id}' is not implemented yet.",
        )
    else:
        rows = await _run_query(report["run"], pool, settings, level, filters)
    return reports.shape_response(report_id, level, rows)


async def _run_query(run, pool, settings, level, filters) -> list[dict]:
    try:
        async with pool.connection(
            timeout=settings.database_pool_timeout_seconds
        ) as conn:
            return await run(conn, level, filters)
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except (psycopg.Error, PoolClosed, PoolTimeout) as error:
        logger.warning("Report query failed (%s)", type(error).__name__, exc_info=True)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Database is unavailable."
        ) from error
