from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from psycopg_pool import AsyncConnectionPool

from mco1.api.filters import router as filters_router
from mco1.api.health import router as health_router
from mco1.api.report_routes import router as reports_router
from mco1.config import Settings
from mco1.db import create_database_pool


def create_app(
    settings: Settings | None = None,
    pool_factory: Callable[[Settings], AsyncConnectionPool] = create_database_pool,
) -> FastAPI:
    resolved_settings = settings or Settings.from_environment()

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        pool = pool_factory(resolved_settings)
        await pool.open(wait=False)
        application.state.database_pool = pool
        application.state.settings = resolved_settings
        try:
            yield
        finally:
            await pool.close()

    application = FastAPI(title="STADVDB MCO1 API", lifespan=lifespan)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(resolved_settings.frontend_origins),
        allow_credentials=True,
        allow_methods=["GET"],
        allow_headers=["*"],
    )
    application.include_router(health_router)
    application.include_router(filters_router)
    application.include_router(reports_router)

    web_dist = Path(__file__).resolve().parents[3] / "web" / "dist"
    if web_dist.is_dir():
        application.mount("/", StaticFiles(directory=web_dist, html=True), name="web")

    return application


app = create_app()
