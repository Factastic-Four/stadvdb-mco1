import logging
import time
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from psycopg_pool import PoolClosed, PoolTimeout

from mco1.api import reports
from mco1.api.models import ErrorResponse, ReportInfo, ReportResponse, SqlResponse
from mco1.api.queries.summary import resolve_version
from mco1.db import DatabasePool, get_database_pool

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/reports", tags=["reports"])

ERRORS: dict[int | str, dict[str, Any]] = {
    status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
    status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
    status.HTTP_501_NOT_IMPLEMENTED: {"model": ErrorResponse},
    status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    status.HTTP_504_GATEWAY_TIMEOUT: {"model": ErrorResponse},
}


@router.get("", response_model=list[ReportInfo])
async def list_reports(request: Request) -> list[dict]:
    mock_mode = request.app.state.settings.mock_mode
    return [reports.report_info(report_id, mock_mode) for report_id in reports.REPORTS]


class ReportRequest:
    """The parsed and validated parameters of one report request."""

    def __init__(
        self,
        report_id: str,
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
        taxi_type: str | None = None,
        version: Annotated[
            str | None,
            Query(description="original, rewrite, index or mv (default: the server's)"),
        ] = None,
    ) -> None:
        # Filter values arrive as text so that a bad value is a clear 400, not a 422.
        if report_id not in reports.REPORTS:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"Unknown report '{report_id}'."
            )
        self.report_id = report_id
        self.report = reports.REPORTS[report_id]
        self.level = level or self.report["default_level"]
        raw = {
            "date_from": date_from,
            "date_to": date_to,
            "borough": borough,
            "zone": zone,
            "payment_type": payment_type,
            "vendor": vendor,
            "rate_code": rate_code,
            "taxi_type": taxi_type,
        }
        try:
            self.filters = reports.parse_filters(raw)
            self.version = reports.parse_version(version)
            reports.validate(report_id, self.level, self.filters)
        except ValueError as error:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error


@router.get("/{report_id}", response_model=ReportResponse, responses=ERRORS)
async def get_report(
    request: Request,
    report_request: Annotated[ReportRequest, Depends()],
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> dict:
    report = report_request.report
    level = report_request.level
    settings = request.app.state.settings
    requested = report_request.version or settings.query_version
    query_ms = 0.0
    used = requested
    if settings.mock_mode:
        rows = reports.mock_rows(report_request.report_id, level)
    elif report["run"] is None:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            f"Report '{report_request.report_id}' is not implemented yet.",
        )
    else:
        rows, query_ms, used = await _run_query(report_request, pool, settings)
    return reports.shape_response(
        report_request.report_id, level, rows, query_ms, used, requested
    )


@router.get("/{report_id}/sql", response_model=SqlResponse, responses=ERRORS)
async def get_report_sql(
    request: Request,
    report_request: Annotated[ReportRequest, Depends()],
    pool: Annotated[DatabasePool, Depends(get_database_pool)],
) -> dict:
    """The SQL and bound parameters the report runs for these parameters."""
    build = report_request.report.get("build")
    if build is None:
        raise HTTPException(
            status.HTTP_501_NOT_IMPLEMENTED,
            f"Report '{report_request.report_id}' has no SQL to show.",
        )
    settings = request.app.state.settings
    requested = report_request.version or settings.query_version
    used = await _version_for_sql(report_request, pool, settings, requested)
    try:
        sql, parameters = build(report_request.level, report_request.filters, used)
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    return {
        "report": report_request.report_id,
        "level": report_request.level,
        "version": used,
        "requested_version": requested,
        "sql": reports.tidy_sql(sql),
        "parameters": reports.json_parameters(parameters),
    }


async def _version_for_sql(report_request, pool, settings, requested: str) -> str:
    if settings.mock_mode:
        return requested
    try:
        async with pool.connection(
            timeout=settings.database_pool_timeout_seconds
        ) as conn:
            return await resolve_version(
                conn,
                report_request.report_id,
                report_request.level,
                report_request.filters,
                requested,
            )
    except (psycopg.Error, PoolClosed, PoolTimeout):
        return requested


async def _run_query(report_request, pool, settings) -> tuple[list[dict], float, str]:
    requested = report_request.version or settings.query_version
    try:
        async with pool.connection(
            timeout=settings.database_pool_timeout_seconds
        ) as conn:
            used = await resolve_version(
                conn,
                report_request.report_id,
                report_request.level,
                report_request.filters,
                requested,
            )
            started = time.perf_counter()
            rows = await report_request.report["run"](
                conn, report_request.level, report_request.filters, used
            )
            return rows, round((time.perf_counter() - started) * 1000, 1), used
    except ValueError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except psycopg.errors.QueryCanceled as error:
        seconds = settings.database_statement_timeout_milliseconds / 1000
        logger.warning("Report query hit the %ss statement timeout", seconds)
        raise HTTPException(
            status.HTTP_504_GATEWAY_TIMEOUT,
            f"The query took longer than {seconds:g} seconds.",
        ) from error
    except (psycopg.Error, PoolClosed, PoolTimeout) as error:
        logger.warning("Report query failed (%s)", type(error).__name__, exc_info=True)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Database is unavailable."
        ) from error
