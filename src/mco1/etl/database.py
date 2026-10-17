import os
import time

import psycopg

import mco1.config  # noqa: F401  (importing it loads .env)
from mco1 import console

WAIT_SECONDS = 60
RETRY_SECONDS = 2
PROBE_TIMEOUT_SECONDS = 1


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL is not set. Run `uv run setup` to create .env.")
    return url


def is_reachable(url: str) -> bool:
    try:
        psycopg.connect(url, connect_timeout=PROBE_TIMEOUT_SECONDS).close()
    except psycopg.OperationalError:
        return False
    return True


def connect_when_ready(url: str, wait_seconds: int = WAIT_SECONDS):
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
            console.detail(f"waiting for Postgres ({reason})")
            time.sleep(RETRY_SECONDS)
