from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from mco1.db import get_conn

app = FastAPI()


@app.get("/health")
def health():
    with get_conn() as conn:
        version = conn.execute("SELECT version()").fetchone()[0]
    return {"status": "ok", "version": version}


WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"
if WEB_DIST.is_dir():
    app.mount("/", StaticFiles(directory=WEB_DIST, html=True), name="web")
