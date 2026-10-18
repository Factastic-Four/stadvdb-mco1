###### Setup as of 09-29-26

---

# Infrastructure and Environment

This project runs locally. There is no cloud deployment. The infrastructure is one PostgreSQL container, a Python API, a Vite dev server, and a GitHub Actions pipeline that checks every push.

## 1. Architecture

```
  Browser ──> Vite dev server (:5173) ──/api──> FastAPI (:8000) ──> PostgreSQL (:5432, Docker)
                                                                        ^
                                                        ./data mounted read-only at /data
```

| Component      | How it runs                                    | Port | Started by                              |
| :------------- | :--------------------------------------------- | :--- | :-------------------------------------- |
| **PostgreSQL** | Docker container `mco1-db` (`postgres:16`)     | 5432 | `docker compose up -d`                  |
| **API**        | uvicorn                                        | 8000 | `uv run dev`  |
| **Web (dev)**  | Vite                                           | 5173 | `cd web && bun run dev`                 |

In development the Vite server proxies every `/api` request to `http://localhost:8000` (see `web/vite.config.ts`). For a single-process run, build the frontend with `cd web && bun run build`. FastAPI then serves `web/dist` at `/` if that folder exists.

## 2. Database Container

Defined in `docker-compose.yml`.

| Setting        | Value                                                          |
| :------------- | :------------------------------------------------------------- |
| **Image**      | `postgres:16` (pinned to major version 16)                     |
| **Container**  | `mco1-db`                                                      |
| **Volume**     | `pgdata` (named volume, survives `docker compose down`)        |
| **Data mount** | `./data` mounted read-only at `/data` inside the container     |
| **Healthcheck**| `pg_isready` every 5 seconds                                   |
| **Credentials**| Set locally in `.env`; `.env.example` contains placeholders     |

### Common operations

In the commands below, replace `YOUR_USER` and `YOUR_DATABASE` with the values
from `.env`.

| Task                         | Command                                                |
| :--------------------------- | :----------------------------------------------------- |
| Start                        | `docker compose up -d`                                 |
| Check health                 | `docker inspect -f '{{.State.Health.Status}}' mco1-db` |
| psql shell                   | `docker exec -it mco1-db psql -U YOUR_USER -d YOUR_DATABASE` |
| Run a SQL file (macOS/Linux) | `docker exec -i mco1-db psql -U YOUR_USER -d YOUR_DATABASE < schema/001_example.sql` |
| Run a SQL file (PowerShell)  | `Get-Content schema/001_example.sql \| docker exec -i mco1-db psql -U YOUR_USER -d YOUR_DATABASE` |
| Logs                         | `docker compose logs -f db`                            |
| Stop, keep data              | `docker compose down`                                  |
| **Wipe and start over**      | `docker compose down -v`                               |

### Why `./data` is read-only

The container can read the Parquet and CSV files (for example, with `COPY` or `file_fdw`) but can never modify the raw data. Raw files are the source of truth for the ETL.

### Gotchas

- **Credentials only apply on first start.** `POSTGRES_USER`, `POSTGRES_PASSWORD` and `POSTGRES_DB` are read only when the `pgdata` volume is created. If you change them in `.env` later, run `docker compose down -v` to recreate the volume, or the old credentials stay.
- **Port 5432 already in use.** You probably have a local PostgreSQL running. Stop it, or change the left side of the port mapping in `docker-compose.yml` and update `DATABASE_URL`.
- **Everyone has their own database.** The volume is local to your machine. Share schema and ETL through the repo, never through a shared database.

## 3. Environment Variables

`uv run setup` creates `.env` for you; to do it by hand, copy the template once: `cp .env.example .env` (PowerShell: `Copy-Item .env.example .env`). `.env` is gitignored. Never commit it.

| Key                                      | Used by        | Purpose                                                        |
| :--------------------------------------- | :------------- | :------------------------------------------------------------- |
| `POSTGRES_USER`                          | Docker Compose | Database user created on first start                           |
| `POSTGRES_PASSWORD`                      | Docker Compose | Password for that user                                         |
| `POSTGRES_DB`                            | Docker Compose | Database created on first start                                |
| `DATABASE_URL`                           | Python         | PostgreSQL connection string used by the API and future ETL    |
| `FRONTEND_ORIGINS`                       | API            | Comma-separated origins allowed by CORS                        |
| `DATABASE_POOL_MIN_SIZE`                 | API            | Minimum idle connections; keep `0` so offline DB does not block startup |
| `DATABASE_POOL_MAX_SIZE`                 | API            | Maximum open database connections                              |
| `DATABASE_POOL_TIMEOUT_SECONDS`          | API            | Maximum wait for a pooled connection                           |
| `DATABASE_CONNECT_TIMEOUT_SECONDS`       | API            | Maximum PostgreSQL connection attempt                          |
| `DATABASE_STATEMENT_TIMEOUT_MILLISECONDS`| API            | Server-side maximum statement duration in ms. Default `120000` (120 s), long enough for the original SQL on 44.7M rows; a longer query answers 504 |
| `MCO1_MOCK`                              | API            | `1` makes `/api/reports` return fixed fake rows without querying the database |
| `MCO1_QUERY_VERSION`                     | API, bench     | `mv` (default), `original`, `rewrite` or `index`. `rewrite` runs the pre-aggregating version of every report query (same rows, same order). `index` runs the same SQL and relies on the covering indexes in `schema/optimizations.sql`. `mv` reads the summary tables in `schema/summary_tables.sql` and falls back to the original SQL when a table is missing or a filter is not covered. Any other value stops the API at start. It is the server default: one request can choose another with `?version=` without changing it (see `docs/reports.md`). Restart the API after changing `.env` |

`DATABASE_URL` format: `postgresql://<user>:<password>@localhost:5432/<database>`. It must match the three values above. Replace every `your_*` placeholder after copying `.env.example`; never commit `.env` or real credentials.

For local development, `FRONTEND_ORIGINS=http://localhost:5173`. Separate multiple
origins with commas and do not use `*` when credentialed browser requests are
needed.

If you add a new variable, add it to `.env.example` in the same commit and to this table.

## 4. Python Environment

- Managed by **uv**. Dependencies are declared in `pyproject.toml`. `uv.lock` pins exact versions and is committed.
- `package = false`: the project is a set of scripts and an app, not an installable package.
- Add a dependency with `uv add <name>` (or `uv add --dev <name>`). Commit `pyproject.toml` and `uv.lock` together.
- Run everything through `uv run ...`, so the right virtual environment (`.venv`) is used automatically.

### Loading the warehouse

**Fresh clone: one command.** `uv run setup` (add `--full` for green and yellow) shows a spinner per step and a ✓ with the time when it finishes (set `NO_COLOR=1` to turn the colors off): (0) creates `.env` from `.env.example` with local defaults if missing; (1) `docker info`, stopping with "Start Docker Desktop and run this again." if Docker is down; (2) `docker compose up -d --wait`, which waits for the database healthcheck; (3) finds `data/clean/*.csv`, unzips `*.csv.gz` if there is no `.csv`, or builds the CSVs by running `scripts/etl/build_clean.py` (download the 2025 TLC parquet files, clean them with the team's `transform_data.py`, write `data/clean/`; files already downloaded are skipped, and the quick default passes `--green-only`); (4) calls the loader below (`mco1.etl.load.run`; a quick setup loads only `green_taxi.csv`); (5) prints the `fact_trip` row count, builds the indexes and summary tables (`uv run optimize` does only this step) and ends with `Setup complete` and the time taken. It uses only Python, `docker` and `uv` through `subprocess` and `pathlib`, so it behaves the same on Windows, macOS and Linux. It is idempotent because the loader reloads `fact_trip`. The loader alone, described next, is for when the database is already up. `tests/test_setup.py` covers the steps with tiny files and a throwaway database.

One command builds the schema, fills the dimensions and loads the cleaned Green CSV into `warehouse.fact_trip`. It works on a fresh clone:

```bash
docker compose up -d && uv run load --csv data/clean
```

`--csv` is one CSV file or a folder of CSVs (default `data/clean`). **Green and yellow files can sit in the same folder.** The loader tells them apart by the timestamp column (`lpep_pickup_datetime` is green, `tpep_pickup_datetime` is yellow) and sets `fact_trip.taxi_type_key` (1 Yellow, 2 Green). Yellow has no `trip_type`, so those rows get -1 ("Not recorded"); green has no `airport_fee`, so those rows get NULL. `fact_trip` keeps both totals: `total_amount` as charged, and `new_total_amount` rebuilt by the E and T cleaning (NULL when a file has no such column). A column holding a dimension's name (`Credit card`, `Curb Mobility, LLC`) is turned back into its code using the dimension tables, so files with codes or with names both load. `--database-url` overrides `DATABASE_URL` from `.env`. The input uses the original TLC column names, an empty field means NULL, and extra columns (such as `store_and_fwd_flag`) are ignored.

What it does, in order:

1. **Waits for Postgres** (up to 60 seconds), then creates the `warehouse` schema from `schema/initial-schema.sql` only if the tables do not exist. If only some tables exist, it stops and tells you to run `docker compose down -v`.
2. **Fills the dimensions** (safe to repeat): the seeds in `schema/seed.sql` (every insert is `ON CONFLICT DO NOTHING`), and `dim_location` from `taxi_zone_lookup.csv`. The lookup is downloaded to `data/raw/` if it is missing. `dim_date` covers 2025-01-01 to 2026-01-31, so trips picked up in late December that end in January keep a dropoff date.
3. **Copies the CSV into a temporary table**, deletes the staged rows whose dropoff date is outside `dim_date` (the count is printed as `dropped at load`; with `dim_date` ending on 2026-01-31 this is normally 0), then checks the data contract on the rest. **HARD** rules stop the load with a message (rule, bad value, row count, one example row) and a non-zero exit, and nothing is loaded: required columns present, pickup and dropoff dates inside `dim_date`, every vendor, rate code, payment type, trip type and location exists in its dimension (an empty value fails), all 12 pickup months present, and `passenger_count` is a whole number (`1.0` and `2.00` pass, `1.5` fails). **SOFT** rules only warn, with a count and one example row: negative `fare_amount`, `total_amount <= 0`, distance over 100, dropoff before pickup, zero duration, negative extras or fees. The rules are one list, `CHECKS` in `src/mco1/etl/contract.py`; change a rule's level by changing `HARD` or `SOFT` on its line.
4. **Reloads `fact_trip`** in one transaction: `TRUNCATE ... RESTART IDENTITY`, drops the 11 foreign keys, runs one `INSERT ... SELECT`, then adds the keys back (Postgres validates each with one join, much faster than 11 checks per row; this took a 20.8 million row load from 15+ minutes unfinished to 7m48s, and a per-row check also got Postgres killed in a 2 GB Docker VM). The contract has already proved every key exists, and a failed run rolls back to the old rows, so running it twice gives the same count and a failed run keeps the old rows. Source values are copied as they are. The derived columns are the date keys (`yyyymmdd`), the hour keys, and `trip_duration_seconds`, which is NULL when the dropoff is before the pickup. It runs `ANALYZE` at the end.
5. **Prints a summary:** rows in the CSV against rows in `fact_trip`, pickups per month, the pickup date range, and the time taken.

Bad input exits with `ERROR: ...` and no stack trace. A value that cannot be read gives the file line and the CSV column, for example `green_taxi.csv:5 column passenger_count: invalid input syntax for type numeric: "two".`

After a real load, check it with `uv run python tests/sanity_real_data.py`. It is read-only and prints PASS, FAIL or WARN for each check. **FAIL** (exit code 1) is for structural problems: no orphan keys, rows present, not loaded from synthetic data, all 12 pickup months, pickups inside 2025, zone names present, plus a few keep-and-fix rules (no zero fare, no zero distance, Flex trips have NULL fare and distance). **WARN** is for the soft data rules (negative fare, `total_amount <= 0`, distance over 100, dropoff before pickup, zero duration, negative extras): it prints the count and one example row but never changes the exit code.

**Synthetic data (volume testing only).** `uv run python tests/make_synthetic_csv.py --rows 530000 --out data/synthetic` writes a fake CSV plus a `.synthetic` marker file next to it. Loading it works the same, but the summary says `SYNTHETIC DATA`, the table is labelled with a comment, and `tests/bench.py` refuses to run until you reload the real CSV. Reference load time on a laptop: 530,000 rows in about 27 seconds. Most of that is the 10 foreign key checks per row during the insert.

## 5. API Contracts

Start the API with:

```bash
uv run dev
```

It prints a short banner (URL, docs URL, whether the database is online, the active `MCO1_QUERY_VERSION`) and restarts on changes under `src/`. Use `--port 8001` for another port and `--no-reload` to turn the restart off. After a pull that changes `schema/optimizations.sql` or `schema/summary_tables.sql`, run `uv run optimize` to rebuild the indexes and summary tables; a missing summary table makes the `mv` queries fall back to the slow original SQL without any error.

FastAPI also publishes interactive OpenAPI documentation at
<http://localhost:8000/docs>.

### Health

| Endpoint         | Success body       | Behavior                                                   |
| :--------------- | :----------------- | :--------------------------------------------------------- |
| `GET /health`    | `{"status":"ok"}` | Process liveness. Does not access PostgreSQL.               |
| `GET /health/db` | `{"status":"ok"}` | Runs `SELECT 1`; returns 503 if a connection is unavailable. |

Readiness failures return HTTP 503 with `{"detail":"Database is unavailable."}`.
Internal database exceptions and connection details are logged server-side and
are not returned to clients.

### Dimension filters

| Endpoint                    | Response item                                            |
| :-------------------------- | :------------------------------------------------------- |
| `GET /api/filters/boroughs`     | `{"id":"Brooklyn","label":"Brooklyn"}`              |
| `GET /api/filters/zones`        | `{"id":18,"label":"Bedford","borough":"Brooklyn"}` |
| `GET /api/filters/zones?borough=Brooklyn` | Same zone item, limited by exact borough match  |
| `GET /api/filters/vendors`      | `{"id":1,"label":"Creative Mobile Technologies"}`    |
| `GET /api/filters/payment-types`| `{"id":1,"label":"Credit card"}`                      |
| `GET /api/filters/rate-codes`   | `{"id":1,"label":"Standard rate"}`                    |
| `GET /api/filters/trip-types`   | `{"id":1,"label":"Street-hail"}`                      |

Every response is a JSON list. Results are deterministically ordered by readable
label and identifier. Boroughs are distinct and non-null. Dimension labels are
returned unchanged, including explicit `Not recorded` rows. Empty tables return
HTTP 200 with `[]`. User-supplied boroughs are passed as bound SQL parameters.
The `borough` field on a zone item may be `null`, matching the current warehouse
schema. Location rows without a readable `zone` label are omitted.

The filter API reads these interfaces from `schema/schema.sql`:

- `warehouse.dim_location(location_key, zone, borough)`
- `warehouse.dim_vendor(vendor_key, vendor_name)`
- `warehouse.dim_payment_type(payment_type_key, payment_type_name)`
- `warehouse.dim_rate_code(rate_code_key, rate_code_name)`
- `warehouse.dim_trip_type(trip_type_key, trip_type_name)`
- `warehouse.dim_taxi_type(taxi_type_key, taxi_type_name)` (1 Yellow, 2 Green)

The schema and dimension seeds are loaded by the ETL (see
[Loading the warehouse](#loading-the-warehouse)); the API never creates
or seeds tables at startup. Until then, filter requests return HTTP 503 with
`{"detail":"Required warehouse dimension tables are unavailable."}`. Other
database failures return HTTP 503 with `{"detail":"Database is unavailable."}`.

### Backend tests

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

The API tests use an in-process fake connection pool and never access or modify a
developer database.

The report tests (`tests/test_report_*.py`, `tests/test_reports_api.py`, `tests/test_bench.py`; they use the query template as report `example`) need PostgreSQL. They create a throwaway database named `mco1_test_<random>` on the server in `DATABASE_URL`, load the schema, the seeds and `tests/fixtures/sample_trips.sql` into it, and drop it at the end. The dev database is never written to. If `DATABASE_URL` is unset or the server is unreachable, these tests are skipped.

The loader tests (`tests/test_etl_load.py`, `tests/test_sanity_real_data.py`) work the same way but start from an **empty** throwaway database (`mco1_etl_test_<random>`), so they also test that the loader builds the schema. They use tiny hand-made CSVs from `tests/tiny_csv.py` and a 5-row zone file, so nothing is downloaded.

### Benchmarking the reports

```bash
uv run python tests/bench.py --label baseline            # 5 runs each (default)
uv run python tests/bench.py --label after-index --runs 10
uv run python tests/bench.py --label manhattan --filter borough=Manhattan --filter payment_type=1
```

`tests/bench.py` times every registered report at every level, using the same query functions as the API (no HTTP), so it measures the database work. For each report, level and filter set it does one warm-up run that is not recorded, then `--runs` recorded runs. With no `--filter` it times each level twice: with no filter, and with `borough=Manhattan;payment_type=1`. Each report only gets the filters it accepts (its `filters` in `REPORTS`), so the benchmark never times a request the API would refuse: cardtip, which only counts card trips and does not take `payment_type`, is timed with `borough=Manhattan` alone. A filter set that becomes identical to an earlier one is timed once. Reports registered without a query are skipped with a message. It refuses to run, and writes nothing, if `fact_trip` was loaded from synthetic data. With no reports registered, it times nothing. No statement timeout is applied, so slow queries on the full data still get a real time.

It writes two files to `notes/bench/` (change with `--out-dir`), named `<label>-<YYYYMMDD-HHMMSS>`:

| File | Content |
| :-- | :-- |
| `.csv` | One row per recorded run: `report, level, filters, run, milliseconds, row_count` |
| `.json` | Label, start time, runs, machine (CPU, cores, RAM, OS), Postgres version and settings (`shared_buffers`, `work_mem`, `effective_cache_size`, `maintenance_work_mem`, `max_parallel_workers_per_gather`, `jit`), `fact_trip` row count and pickup date range, git commit (and whether there were uncommitted changes), the filter sets, skipped reports, failed queries, and the command line |

Run the baseline on the full data **before** any optimization, and keep the CSV and JSON of every run: the report's timing tables are built from them. Close other heavy programs while it runs, and compare runs only when the JSON shows the same machine, Postgres settings and data size.

### Summary tables

`schema/summary_tables.sql` builds five materialized views that the `mv` query version reads: `mv_trip_a` (date, location, payment type, vendor, taxi type), `mv_trip_b` (A plus the pickup hour), `mv_trip_c` (A plus the rate code) `mv_trip_d` (B without the date, about 52,000 rows) and `mv_trip_e` (C at month grain with the weekend flag, about 96,000 rows). `choose_static` in `src/mco1/api/queries/summary.py` picks the smallest one that covers the report, level and filters: D for drilldown and pivot and E for rate_share and cardtip when no date filter is set, otherwise A, B or C, and the original SQL when none covers it. They are snapshots of `fact_trip`: after a reload, rebuild them with `apply_optimizations` or refresh them with `REFRESH MATERIALIZED VIEW`, and refresh `mv_trip_b` before `mv_trip_d` and `mv_trip_c` before `mv_trip_e`, because D is built from B and E from C.

### work_mem experiment (separate from the benchmark)

**The official benchmark settings stay at the Postgres default `work_mem = 4MB`.** Every table in `notes/bench/` and the final report is measured at 4MB. The work_mem test is a separate experiment and its numbers are never mixed into those tables.

`notes/bench/opt2_workmem.py` asks one question: does a larger `work_mem` stop the sort and hash steps of the `rate_share` and `cardtip` reports from spilling to disk? It changes the setting with `SET work_mem` on its own connection only, so the server, the data, the schema and the queries are not touched and nothing needs a restart. It is read-only. It also runs `EXPLAIN (ANALYZE, BUFFERS)` of the rollup/day query with and without `enable_seqscan`, to show why the planner ignores `ix_fact_trip_rollup`.

```bash
tmux new -s opt2 'uv run python notes/bench/opt2_workmem.py all 2>&1 | tee notes/bench/opt2_workmem.log'
```

| Output | Content |
| :-- | :-- |
| `notes/bench/opt2_workmem.csv` | `query, version, work_mem, run, milliseconds, row_count` for `original` and `rewrite` at 4MB, 64MB and 256MB (1 warm-up, 3 timed runs, versions taking turns) |
| `notes/bench/plans/opt2_workmem_rate_share_*.txt` | `EXPLAIN (ANALYZE, BUFFERS)` of rate_share/month (rewrite) at 4MB and 64MB: Batches, Disk Usage and temp blocks read and written |
| `notes/bench/plans/opt2_rollup_index_*.txt` | The rollup/day plan, normal and with `enable_seqscan = off` |
| `notes/bench/proofs/opt2_workmem_rate_share.txt` | The EXCEPT ALL proof for rate_share at `work_mem = 64MB` |

Run it only on a machine whose Docker memory can hold the largest setting: each sort or hash step of each parallel process can take `work_mem`, so 256MB can use well over 1 GB for one query. A 2 GB Docker Desktop VM can kill Postgres, so use the Linux PC (14.65 GiB). Use the same machine as the baseline, and stop the Vite server, the API and other containers first.

## 6. Frontend Environment

- Managed by **Bun**. `web/bun.lock` is committed.
- Add a dependency with `cd web && bun add <name>`.
- Tailwind v4 is loaded through the `@tailwindcss/vite` plugin and a single `@import "tailwindcss";` in `web/src/app.css`. There is no `tailwind.config.js`.
- **Design tokens and themes** live in `web/src/app.css`. Components use only the semantic roles (`--base`, `--surface`, `--text`, `--iris`, ...), never raw colors. A theme is one `[data-theme="..."]` block of those roles. To add one, add the block, then add it to `THEMES` in `web/src/lib/state/theme.svelte.ts` and to the list in the boot script in `web/index.html`, which sets the theme before the first paint. The chosen theme is saved in `localStorage` and defaults to the system light or dark setting.
- **UI components** come from [shadcn-svelte](https://shadcn-svelte.com) and are copied into `web/src/lib/components/ui/` (`web/components.json` holds the settings). Add one with `cd web && bunx shadcn-svelte@latest add <name>`. The shadcn color names (`primary`, `muted`, `accent`, ...) are mapped onto the design roles at the top of `app.css`.
- **API calls** go through `web/src/lib/api/`: `client.ts` (fetch on relative `/api/...`, errors as `ApiError` with the HTTP status and the API's `detail`), `schemas.ts` (zod schemas for every response) and `queries.ts` (TanStack Query options). The current report, level, filters and drill path are kept in the URL (`web/src/lib/state/view.svelte.ts`), so a reload or a shared link opens the same view.
- **Plain-language labels** for reports, levels, columns and filters are in `web/src/lib/reports/catalog.ts`. The allowed levels and filters always come from `GET /api/reports`.
- **Drill-down and roll-up** in the results table follow `docs/reports.md` section 4. What a click on a row adds is in `web/src/lib/reports/drill.ts`. For example, a borough adds `borough`, a zone adds its `location_key` as `zone`, and a year or month adds that `date_from`/`date_to`, narrowed to any dates already set. Subtotal rows do not drill. Each drill step is saved in the URL, so the breadcrumb (or the browser's back button) rolls back up.
- **The results table** shows every row the API returns. It scrolls inside its card, with the header and totals row fixed. Long tables get a search box and a 25 / 50 / all selector. On reports with subtotal rows, a page holds whole groups, so a subtotal never lands on a different page from the rows it adds up (`web/src/lib/reports/paging.ts`). Sorting is only offered on reports without subtotals.
- **Charts** use Apache ECharts, registered piece by piece in `web/src/lib/charts/echarts.ts`, with one builder per report in `web/src/lib/charts/options.ts`. Colors come from the current theme's tokens. A chart follows the same filters and level as the table, and clicking a bar drills like clicking its row.
- **Exports** (the Export menu on the results): the chart as PNG or SVG in the current theme, and the table as CSV (raw values, plain headers, a "Row" column for subtotals). There is no PDF export (removed: the 24-column pivot table did not fit an A4 page).

## 7. CI Pipeline (GitHub Actions)

| Workflow          | File                                   | Trigger                                  | Responsibility                                          |
| :---------------- | :------------------------------------- | :--------------------------------------- | :------------------------------------------------------ |
| **CI**            | `.github/workflows/ci.yml`             | Push or PR to `master`                   | Backend lint, format check, tests. Frontend type check, build |
| **Sync Project**  | `.github/workflows/sync-project-status.yml` | A lifecycle label is added to an issue | Moves the issue's card to the matching Status column |
| **QA Handoff**    | `.github/workflows/qa-handoff.yml`     | Push to `master` with `#qa` in the message | Labels the issue `qa-pending`, assigns the author, comments, pings Discord, moves the board card |

The CI workflow has two parallel jobs:

| Job        | Steps                                                                 |
| :--------- | :-------------------------------------------------------------------- |
| `backend`  | `uv sync --frozen`, `ruff check`, `ruff format --check`, `pytest`     |
| `frontend` | `bun install --frozen-lockfile`, `bun run check`, `bun run build`     |

| Safety feature      | Mechanism                                  | Benefit                                          |
| :------------------ | :----------------------------------------- | :----------------------------------------------- |
| **Concurrency**     | `cancel-in-progress: true`                 | A newer push cancels the older run               |
| **Frozen installs** | `--frozen` / `--frozen-lockfile`           | CI fails if the lockfile is out of date          |
| **Empty test suite**| Treats pytest exit code 5 as success       | Lets CI pass before the first test exists        |

CI does not run a database. When we add tests that need PostgreSQL, add a `services: postgres` block to the `backend` job. `DATABASE_URL` is already set at the workflow level for that.

## 8. One-Time GitHub Setup (Repo Admin)

Do this once, right after the repo (`Factastic-Four/stadvdb-mco1`) is created and pushed. The QA Handoff workflow only works if the labels exist.

**Labels** (create with the GitHub CLI):

```bash
gh label create to-do        --color 0E8A16 --description "Spec ready"
gh label create in-progress  --color FBCA04 --description "Someone is coding"
gh label create qa-pending   --color 1D76DB --description "On master, waiting for review"
gh label create qa-failed    --color D93F0B --description "Review found problems"
gh label create completed    --color 5319E7 --description "Verified and done"
```

**Branch and Actions settings:**

1. Default branch: `master`.
2. Settings → Actions → General → Workflow permissions: leave the default. The QA Handoff workflow requests `issues: write` itself.
3. Optional: add a branch protection rule on `master` that requires the `backend` and `frontend` checks to pass for pull requests. Trunk-based pushes still go directly to `master`, so CI on `master` is our safety net.

**Discord notifications (optional):** two separate pieces.

1. **Activity feed:** Settings → Webhooks → Add webhook. Payload URL is the Discord webhook URL **plus `/github`**, content type `application/json`. This posts pushes, issues and so on into a channel.
2. **QA role ping:** the `#qa` workflow posts a message that mentions the QA role. Embeds from the feed above show mentions but do not notify anyone, so this is a separate step. Set both:
   - **Secret** `DISCORD_WEBHOOK_URL`: the plain Discord webhook URL, **without** `/github`.
   - **Variable** `DISCORD_QA_ROLE_ID`: in Discord, turn on Settings → Advanced → Developer Mode, then right-click the role → Copy Role ID.

   Set them under repo Settings → Secrets and variables → Actions. If either is missing, the ping step skips itself and nothing breaks. Never commit the webhook URL.

**Project board (kanban):** cards move automatically when the lifecycle label changes. Two workflows do it:

- `qa-handoff.yml` moves the card to **QA Pending** itself (labels set by a workflow do not trigger other workflows).
- `sync-project-status.yml` moves the card when a person sets a lifecycle label by hand.

Both call `.github/scripts/sync-project-status.cjs`, which finds the org Project, adds the issue if it is missing, and sets its **Status**. If the two settings below are missing, the workflows print a warning and skip the board. Nothing else breaks.

One-time setup per repo:

1. **Create the project** under the org (Projects → New project → Board), for example "MCO1". Note the number at the end of its URL.
2. **Set the Status options to exactly these five**, in this order: `To Do`, `In Progress`, `QA Pending`, `QA Failed`, `Completed`. (Project → Status field → edit options.) Matching ignores case and punctuation, but the names must otherwise be the same.
3. **Link the project to the repo** and turn on "Auto-add to project" in the project's Workflows settings, so new issues land on the board.
4. **Create a token** the workflow can use. `GITHUB_TOKEN` cannot write org Projects. Create a personal access token that can read and write the org's Projects (classic token with the `project` scope, or a fine-grained token with Organization projects: Read and write). It belongs to whoever creates it, so use an account that will stay in the org.
5. **Add it to the repo** (Settings → Secrets and variables → Actions): secret `PROJECT_TOKEN` (the token) and variable `PROJECT_NUMBER` (the project number).

Do steps 4 and 5 again for every new repo (for example MCO2), because org-level secrets are not available to private repos on the free plan.

## 9. Troubleshooting

| Symptom                                          | Likely cause and fix                                                        |
| :----------------------------------------------- | :-------------------------------------------------------------------------- |
| `/health/db` returns 503                         | Database is stopped, unreachable, or `DATABASE_URL` is wrong. Run `docker compose ps` |
| A `/api/filters/*` endpoint returns 503              | Load the required dimension schema/seeds, or check database availability     |
| `KeyError: 'DATABASE_URL'`                       | No `.env` file. Run `cp .env.example .env`                                  |
| Container never becomes healthy                  | `docker compose logs db`. Often a port conflict or a stale volume           |
| Changed `.env` credentials and nothing changed   | Volume was already initialized. `docker compose down -v` (deletes data)     |
| `ruff format --check` fails in CI                | Run `uv run ruff format .` and commit                                       |
| CI fails on the lockfile                         | Run `uv sync` or `bun install`, and commit the updated lockfile             |
| `docker exec` fails with a `C:/Program Files/Git/...` path | You are in Git Bash. Use PowerShell, or prefix with `MSYS_NO_PATHCONV=1` |
| `docker` command fails on Windows                | Docker Desktop is not running. Start it and wait for the green status       |
| Frontend `/api` calls fail in dev                | The API is not running on port 8000                                         |
