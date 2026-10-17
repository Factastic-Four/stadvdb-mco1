import argparse
import sys
import time
from pathlib import Path

import uvicorn

from mco1 import console
from mco1.config import query_version
from mco1.etl.database import database_url, is_reachable

APP = "mco1.api.main:app"
SOURCE_DIR = Path(__file__).resolve().parents[1]
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8000


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Start the API with auto-reload.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", default=DEFAULT_PORT, type=int)
    parser.add_argument(
        "--no-reload", action="store_true", help="do not restart on file changes"
    )
    return parser.parse_args(argv)


def database_status() -> str:
    if is_reachable(database_url()):
        return "online"
    return "offline (run `uv run setup`)"


def print_banner(host: str, port: int) -> None:
    started = time.perf_counter()
    status = database_status()
    elapsed = time.perf_counter() - started
    console.banner("MCO1 API", f"ready in {console.format_seconds(elapsed)}")
    console.link("Local", f"http://{host}:{port}")
    console.link("Docs", f"http://{host}:{port}/docs")
    console.link("Database", status)
    console.link("Queries", query_version())
    console.emit()


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        print_banner(arguments.host, arguments.port)
        uvicorn.run(
            APP,
            host=arguments.host,
            port=arguments.port,
            reload=not arguments.no_reload,
            reload_dirs=[str(SOURCE_DIR)],
            log_level="warning",
            access_log=False,
        )
    except ValueError as error:
        console.failure(str(error))
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
