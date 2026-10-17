from typing import Any

from pydantic import BaseModel


class FilterOption(BaseModel):
    id: int | str
    label: str


class ZoneFilterOption(BaseModel):
    id: int
    label: str
    borough: str | None


class HealthResponse(BaseModel):
    status: str


class ErrorResponse(BaseModel):
    detail: str


class ReportInfo(BaseModel):
    id: str
    title: str
    operation: str
    levels: list[str]
    default_level: str
    filters: list[str]
    available: bool


class ReportResponse(BaseModel):
    report: str
    level: str
    next_level: str | None
    columns: list[str]
    rows: list[list[Any]]
    totals: dict[str, Any]
    query_ms: float
    version: str
    requested_version: str


class SqlResponse(BaseModel):
    report: str
    level: str
    version: str
    requested_version: str
    sql: str
    parameters: dict[str, Any]
