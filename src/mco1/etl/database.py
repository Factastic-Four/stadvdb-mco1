import os
import time

import psycopg

import mco1.config  # noqa: F401  (importing it loads .env)

WAIT_SECONDS = 60
RETRY_SECONDS = 2


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL is not set. Copy .env.example to .env.")
    return url


def connect_when_ready(url: str, wait_seconds: int = WAIT_SECONDS):
    """Retry until Postgres accepts connections (it may still be starting)."""
    deadline = time.monotonic() + wait_seconds
    while True:
        try:
            return psycopg.connect(url, connect_timeout=3)
        except psycopg.OperationalError as error:
            reason = str(error).strip().splitlines()[0]
            if time.monotonic() >= deadline:
                raise ValueError(
                    f"Postgres was not ready after {wait_seconds}s ({reason}). "
                    "Run `docker compose up -d` and check `docker compose logs db`."
                ) from error
            print(f"Waiting for Postgres... ({reason})")
            time.sleep(RETRY_SECONDS)
