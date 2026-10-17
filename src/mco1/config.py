import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

QUERY_VERSIONS = ("original", "rewrite", "index", "mv")
DEFAULT_QUERY_VERSION = "mv"
DEFAULT_STATEMENT_TIMEOUT_MILLISECONDS = 120_000


def query_version() -> str:
    version = os.getenv("MCO1_QUERY_VERSION", DEFAULT_QUERY_VERSION)
    if version not in QUERY_VERSIONS:
        choices = ", ".join(QUERY_VERSIONS)
        raise ValueError(f"MCO1_QUERY_VERSION must be one of: {choices}")
    return version


@dataclass(frozen=True)
class Settings:
    database_url: str
    frontend_origins: tuple[str, ...]
    database_pool_min_size: int = 0
    database_pool_max_size: int = 5
    database_pool_timeout_seconds: float = 3.0
    database_connect_timeout_seconds: int = 3
    database_statement_timeout_milliseconds: int = (
        DEFAULT_STATEMENT_TIMEOUT_MILLISECONDS
    )
    mock_mode: bool = False
    query_version: str = DEFAULT_QUERY_VERSION

    @classmethod
    def from_environment(cls) -> "Settings":
        return cls(
            database_url=os.environ["DATABASE_URL"],
            frontend_origins=_parse_origins(
                os.getenv("FRONTEND_ORIGINS", "http://localhost:5173")
            ),
            database_pool_min_size=int(os.getenv("DATABASE_POOL_MIN_SIZE", "0")),
            database_pool_max_size=int(os.getenv("DATABASE_POOL_MAX_SIZE", "5")),
            database_pool_timeout_seconds=float(
                os.getenv("DATABASE_POOL_TIMEOUT_SECONDS", "3")
            ),
            database_connect_timeout_seconds=int(
                os.getenv("DATABASE_CONNECT_TIMEOUT_SECONDS", "3")
            ),
            database_statement_timeout_milliseconds=int(
                os.getenv(
                    "DATABASE_STATEMENT_TIMEOUT_MILLISECONDS",
                    str(DEFAULT_STATEMENT_TIMEOUT_MILLISECONDS),
                )
            ),
            mock_mode=os.getenv("MCO1_MOCK", "0") == "1",
            query_version=query_version(),
        )


def _parse_origins(value: str) -> tuple[str, ...]:
    origins = tuple(origin.strip() for origin in value.split(",") if origin.strip())
    if not origins:
        raise ValueError("FRONTEND_ORIGINS must contain at least one origin")
    return origins
