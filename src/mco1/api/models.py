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
