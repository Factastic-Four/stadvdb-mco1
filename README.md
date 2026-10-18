<div align="center">
  <h1 align="center">STADVDB MCO1</h1>
  <p>Query Processing in a Data Warehouse: NYC TLC Green Taxi trip records.</p>

<a href="https://www.postgresql.org/"><img src="https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white" alt="PostgreSQL" /></a>
<a href="https://www.docker.com/"><img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker" /></a>
<a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" /></a>
<a href="https://docs.astral.sh/uv/"><img src="https://img.shields.io/badge/uv-managed-DE5FE9?style=flat-square&logo=uv&logoColor=white" alt="uv" /></a>
<a href="https://fastapi.tiangolo.com/"><img src="https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI" /></a>
<a href="https://svelte.dev/"><img src="https://img.shields.io/badge/Svelte-5-FF3E00?style=flat-square&logo=svelte&logoColor=white" alt="Svelte" /></a>
<a href="https://bun.sh/"><img src="https://img.shields.io/badge/Bun-1.x-000000?style=flat-square&logo=bun&logoColor=white" alt="Bun" /></a>
<a href="https://tailwindcss.com/"><img src="https://img.shields.io/badge/Tailwind_CSS-v4-06B6D4?style=flat-square&logo=tailwindcss&logoColor=white" alt="Tailwind CSS" /></a>

</div>

---

###### Setup as of 09-29-26

---

## What This Is

A course project for STADVDB (Section S40A). The goal:

1. Load one year of NYC Green Taxi trip data (monthly Parquet files plus the Taxi Zone Lookup CSV) into PostgreSQL through a Python ETL script (staging table, cleaning, warehouse load).
2. Model it as a star/snowflake schema (1 fact table, 3 or more dimensions).
3. Serve parameter-driven OLAP reports (roll-up, drill-down, slice, dice) through a web app.
4. Measure and improve query performance (indexes, rewrites, `EXPLAIN ANALYZE`) and write it up in the technical report.

## Tech Stack

| Layer               | Technology                              |
| :------------------ | :-------------------------------------- |
| **Database**        | PostgreSQL 16 (Docker)                  |
| **ETL**             | Python 3.11+, pandas, pyarrow, psycopg  |
| **Backend**         | FastAPI + uvicorn                       |
| **Frontend**        | Svelte + Vite (no SvelteKit)            |
| **Styling**         | Tailwind CSS v4 + shadcn-svelte (bits-ui) |
| **Data / Charts**   | TanStack Query, zod, Apache ECharts, TanStack Table |
| **Python tooling**  | uv, ruff, pytest                        |
| **JS tooling**      | Bun                                     |

## Documentation Index

- [Workflow and Contributing](./docs/CONTRIBUTING.md): how we work, commit, and hand off. **Read this first.**
- [Infrastructure and CI](./docs/INFRASTRUCTURE.md): Docker, environment variables, database access, GitHub setup.

## Project Structure

| Directory  | Description                                                      |
| :--------- | :--------------------------------------------------------------- |
| `data/`    | Parquet files and the zone CSV. Contents are gitignored          |
| `schema/`  | SQL for the warehouse (dimensions, fact table, indexes)          |
| `src/mco1/`| The Python package (`db.py` is shared by API and ETL)            |
| `src/mco1/api/` | FastAPI backend (`main.py` routes)                          |
| `scripts/etl/`  | Download and cleaning scripts (standalone, run from inside the folder) |
| `web/`     | Svelte frontend (Vite dev server proxies `/api` to the backend)  |
| `tests/`   | pytest tests                                                     |
| `report/`  | Technical report (ACM format). PDFs are gitignored               |
| `notes/`   | Working notes, `EXPLAIN ANALYZE` results, meeting notes          |
| `docs/`    | Team documentation                                               |

## Quick Setup

**Prerequisites:** [Git](https://git-scm.com/), [Docker Desktop](https://www.docker.com/products/docker-desktop/), [uv](https://docs.astral.sh/uv/), [Bun](https://bun.sh/). Windows users: use PowerShell and follow [Windows Setup](./docs/CONTRIBUTING.md#211-windows-setup). New here? The full step-by-step guide is in [CONTRIBUTING.md](./docs/CONTRIBUTING.md#2-getting-started-new-teammate).

```bash
uv sync
uv run setup          # quick: green taxis only, a few minutes
uv run dev
```

That is the whole setup, the same in PowerShell, macOS and Linux. Docker Desktop must be running first. `uv run setup` does this, with a spinner per step that turns into a ✓ and the time it took:

0. Creates `.env` from `.env.example` with local defaults if you have none.
1. Checks Docker is running.
2. Starts the database and waits until it is healthy.
3. Builds the cleaned CSVs in `data/clean/` if there are none: it downloads the 2025 TLC files and cleans them with the pipeline in `scripts/etl/` (or unzips `.csv.gz` files you were given).
4. Loads the warehouse.
5. Prints the `fact_trip` row count and `Setup OK`.

**Quick or full.** The default is quick: Green only, about 530,000 trips, a few minutes in total. Use `uv run setup --full` for Green and Yellow together (about 44.7 million trips). A full setup downloads about 1 GB, loads in longer than the 5 to 8 minutes the earlier 20.8 million row dataset took, and the Yellow cleaning holds a whole year in memory, so it wants a computer with plenty of RAM. Use quick for frontend and report-SQL work, and full for benchmarks and the final numbers.

It is safe to run again: the load replaces the rows, it never adds to them. If you run quick after full, the warehouse goes back to Green only.

Check application liveness at <http://localhost:8000/health>. Check database
readiness at <http://localhost:8000/health/db>. The liveness endpoint remains
available when PostgreSQL is down.

The loader creates the warehouse schema, fills the dimensions and loads the
cleaned Green CSV. The `/api/filters/*` endpoints return options only after it
has run. See [Loading the warehouse](./docs/INFRASTRUCTURE.md#loading-the-warehouse)
for what it checks and which defaults it uses. The API does not create or seed
tables at startup.

In a second terminal, for the frontend:

```bash
cd web && bun install && bun run dev
```

`data/` is gitignored, so every teammate builds their own copy (setup does it). To use CSVs you were given instead, put `green_taxi.csv` or `green_taxi.csv.gz` (and `yellow_taxi.csv`) in `data/clean/` before running setup. The loader downloads the zone lookup to `data/raw/` by itself. The database container sees `data/` read-only at `/data`.

## Deploying with ngrok

The API serves the built frontend at `/`, and the frontend calls `/api` on the same origin, so one tunnel to port 8000 shares the whole app. No CORS change is needed.

**One time, on the machine that will host the demo:** install ngrok (`brew install ngrok`, or the [installer](https://ngrok.com/download) on Windows), then add your own authtoken from the [ngrok dashboard](https://dashboard.ngrok.com/get-started/your-authtoken). Never commit the token.

```bash
ngrok config add-authtoken YOUR_TOKEN
```

Claim your free static domain under Universal Gateway, then Domains, so the link stays the same between sessions.

**Each time:**

```bash
docker compose up -d
cd web && bun install && bun run build && cd ..
uv run dev --no-reload
```

In a second terminal:

```bash
ngrok http --url=YOUR_DOMAIN.ngrok-free.app 8000
```

Open the URL, then check `/health/db` and `/docs`. Without a static domain, run `ngrok http 8000` and use the random URL it prints.

- The warehouse must already be loaded (`uv run setup`, or `uv run setup --full` for the final numbers).
- Run the demo queries once beforehand. The first cold query is the slow one.
- The tunnel only works while the host machine is awake and online. Run `caffeinate -dims` on macOS.
- The free tier shows a one-time "Visit Site" page on a browser's first visit, and allows one agent session per account, so only one machine can serve a domain at a time.
- The URL is public. Do not expose the Postgres port.

## Commands Reference

### Development

| Command                                    | Description                              |
| :----------------------------------------- | :--------------------------------------- |
| `uv sync`                                  | Install Python dependencies              |
| `uv run dev`                               | Start the API with auto-reload on port 8000 (`--port`, `--no-reload`) |
| `uv run ruff check .`                      | Lint                                     |
| `uv run ruff format .`                     | Format                                   |
| `uv run pytest`                            | Run tests                                |
| `uv run setup`                             | Fresh clone to a loaded warehouse (Docker, unzip, load) |
| `uv run optimize`                          | Rebuild the indexes and summary tables (after a pull that changes them) |
| `uv run load --csv data/clean`        | Load the cleaned CSV into the warehouse (re-runnable) |
| `uv run python tests/sanity_real_data.py`  | Read-only PASS/FAIL checks on the loaded data |
| `cd web && bun install`                    | Install frontend dependencies            |
| `cd web && bun run dev`                    | Start the Vite dev server                |
| `cd web && bun run check`                  | Type check Svelte and TypeScript         |
| `cd web && bun run build`                  | Production build into `web/dist`         |

After `bun run build`, the API serves the built frontend from `web/dist` at `/`, so a single `uvicorn` command runs everything.

### Database

| Command                                                  | Description                                  |
| :------------------------------------------------------- | :------------------------------------------- |
| `docker compose up -d`                                   | Start PostgreSQL                             |
| `docker compose down`                                    | Stop it (data is kept)                       |
| `docker compose down -v`                                 | Stop it and **delete all data**              |
| `docker exec -it mco1-db psql -U YOUR_USER -d YOUR_DATABASE` | Open a psql shell using values from `.env` |
| `docker compose logs -f db`                              | Follow database logs                         |
