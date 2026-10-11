import csv
import urllib.error
import urllib.request
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[3]
SCHEMA_FILE = ROOT / "schema" / "initial-schema.sql"
SEED_FILE = ROOT / "schema" / "seed.sql"
RAW_DIR = ROOT / "data" / "raw"
ZONE_FILE = RAW_DIR / "taxi_zone_lookup.csv"
ZONE_URL = "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv"
DOWNLOAD_TIMEOUT_SECONDS = 60

TABLES = [
    "dim_date",
    "dim_hour",
    "dim_location",
    "dim_vendor",
    "dim_rate_code",
    "dim_payment_type",
    "dim_trip_type",
    "dim_taxi_type",
    "fact_trip",
]

UPSERT_ZONE = """
    INSERT INTO warehouse.dim_location (location_key, zone, borough, service_zone)
    VALUES (%s, %s, %s, %s)
    ON CONFLICT (location_key) DO UPDATE
    SET zone = EXCLUDED.zone, borough = EXCLUDED.borough,
        service_zone = EXCLUDED.service_zone
"""


def existing_tables(conn: psycopg.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'warehouse'"
    ).fetchall()
    return [row[0] for row in rows]


def ensure_schema(conn: psycopg.Connection) -> str:
    """Create schemas and tables from schema/ only when none exist yet."""
    present = [name for name in TABLES if name in existing_tables(conn)]
    if len(present) == len(TABLES):
        return "schema already exists"
    if present:
        missing = sorted(set(TABLES) - set(present))
        raise ValueError(
            f"The warehouse schema is incomplete (missing {', '.join(missing)}). "
            "Run `docker compose down -v` then `docker compose up -d` to start fresh."
        )
    conn.execute(SCHEMA_FILE.read_text())
    conn.commit()
    return "schema created"


def download_zone_file() -> None:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {ZONE_URL}")
    try:
        with urllib.request.urlopen(ZONE_URL, timeout=DOWNLOAD_TIMEOUT_SECONDS) as r:
            ZONE_FILE.write_bytes(r.read())
    except (urllib.error.URLError, TimeoutError) as error:
        raise ValueError(
            f"Could not download the zone lookup ({error}). "
            f"Download {ZONE_URL} by hand and save it as {ZONE_FILE}."
        ) from error


def read_zones() -> list[tuple]:
    if not ZONE_FILE.exists():
        download_zone_file()
    with ZONE_FILE.open(newline="", encoding="utf-8-sig") as file:
        rows = list(csv.DictReader(file))
    if not rows or not {"LocationID", "Borough", "Zone", "service_zone"} <= set(
        rows[0]
    ):
        raise ValueError(f"{ZONE_FILE} is not a taxi zone lookup (bad header).")
    return [
        (
            int(r["LocationID"]),
            r["Zone"] or None,
            r["Borough"] or None,
            r["service_zone"] or None,
        )
        for r in rows
    ]


def load_dimensions(conn: psycopg.Connection) -> int:
    """Seed the small dimensions and upsert the zones. Safe to run again."""
    conn.execute(SEED_FILE.read_text())
    zones = read_zones()
    with conn.cursor() as cursor:
        cursor.executemany(UPSERT_ZONE, zones)
    conn.commit()
    return len(zones)
