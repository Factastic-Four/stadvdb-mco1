# CLAUDE.md: project memory for stadvdb-mco1

Read this fully before doing anything. It carries the decisions made so far. Do not re-litigate them. If something here conflicts with what you see in the repo, say so and ask.

## 1. Project

Summary of the Canvas spec (not verbatim; it was marked "under construction", so re-check Canvas wording for anything graded).

- Course: DLSU STADVDB, section S40A, teacher Leif Syliongka. Team "Factastic Four" (4 people). Project is MCO1: query processing in a data warehouse.
- Build: source database, data warehouse (star or snowflake), ETL script, web OLAP app, functional and performance tests, query optimization experiments, ACM-format technical report, live presentation.
- Repo: `Factastic-Four/stadvdb-mco1`. Work on branch `feature/backend`. The user (Alter) is on Mac with Neovim. Teammates may be on Windows (one had a Docker/WSL issue; fix was `wsl --install` + restart).

### Data

- NYC TLC trip records, at least 1 year (we use 2025). Professor (2026-10-01): pick one dataset (Yellow or Green) to build on, but study both.
- **Decision: the warehouse is built on Green.** The schema matches (it has `dim_trip_type`, no `airport_fee`). The cleaning rules and stats in section 4 were worked out on Yellow, so re-check them against the Green data before the ETL uses them. Yellow is still studied, as the professor asked.

### Spec requirements

- **Source DB:** raw files imported into local MySQL or Postgres (Postgres allowed). Unanswered: whether a separate source database or schema is required. Plan: load raw files as-is into a source schema (`staging`), and have the ETL read from there.
- **Warehouse:** at least 1 fact table and 3 dimensions, with hierarchies for OLAP. Restructuring and denormalization as needed.
- **ETL:** cleaning, splitting, merging, aggregating, fixing nulls, changing types. The report must discuss issues loading the data volume.
- **OLAP app:** complex parameterized queries showing roll-up, drill-down, slice, dice, pivot. Web UI with filters and varying granularity. Local deployment is good enough. `.sql` DDL is acceptable.
- **Testing:** functional (each query, multiple runs, different inputs) and performance (multiple runs, record times).
- **Optimization:** secondary indexes, query rewrites, table redesign (splitting tables with over 20 columns, or denormalizing). Compare before and after and explain the causes. Exercise 3 (Query Optimization) answers feed the report.
- **Report:** 4 to 10 pages (excluding references and appendix), course ACM template. Template links are broken; plan is Typst with `faithful-acmart` if the professor accepts a PDF in the same format. Outline: 1 Introduction, 2 Data Warehouse, 3 ETL Script, 4 OLAP Application (each report with its SQL, constructs and operations), 5 Query Processing and Optimization, 6 Results and Analysis (runs per query, hardware, input and result size), 7 Conclusion (real learnings), 8 References, 9 Declarations (9.1 generative AI usage, 9.2 record of contribution).
- **Grading:** dimensional model, ETL completeness, OLAP queries with evident drill-down/roll-up/slice/dice, app interactivity, critical evaluation of optimization, testing process, clarity of results, critical thinking, conclusion, citations, document presentation.

### Deliverables and dates

- Files: `STADVDB-MCO1-GroupN-Report.PDF` (via TurnItIn), `-Schema.xxx` (`.sql`), `-OLAP.xxx`, `-ETL.xxx` (pipeline diagram as PDF, JPG or PNG). Schema, OLAP and ETL may be one `STADVDB-MCO1-GroupN.zip`. No RAR.
- Live 15 to 20 minute presentation with slides. Anyone can be questioned, so everyone must be able to explain everything.
- **Penalties:** -10 points per missing supplementary file, -10 points per late day.
- Presentation: probably Oct 12 (professor said "the 13th, probably Oct 12"). Submission deadline still TBA. Aim for the backend demo-ready by about Oct 8.

### AI usage

- Allowed if declared (report section 9.1: list tools and tasks, state the output was reviewed and can be explained). The course AI Usage Policy is unpublished. Update `notes/ai-usage.md` on every task (see section 8).

### Team targets (ours, not the spec's)

- 5 or more reports covering at least 4 OLAP operations (we cover all five). Every report has a chart.
- At least 2 optimization strategies, with before and after timings and query plans.
- Benchmark on local Docker Postgres only.
- Report sections drafted as each part finishes, not left to the end.

### Open questions for the professor

1. Is a separate source database or schema required?
2. Submission deadline.
3. Is a Typst-generated PDF in ACM format accepted?
4. Does the pending AI Usage Policy change what we may do?
5. Is the Exercise 3 answer key available?

## 2. Where things are documented (not repeated here)

- Stack, Docker, env vars, CI, API contracts, benchmarking: `docs/INFRASTRUCTURE.md`.
- Workflow, setup, code style, commit standards, directory guide: `docs/CONTRIBUTING.md`.
- Report definitions, parameters, response shape, error codes: `docs/reports.md`.
- Quick stack: PostgreSQL 16 in Docker, FastAPI + psycopg async, pytest, ruff, `uv`. Frontend (teammates): Svelte + Vite + Tailwind. Exploration (teammate, do not edit): `notes/yellow-exploration/`.
- After changing seeds or schema, teammates must run `docker compose down -v` once to re-init.

## 3. Warehouse schema

- Schema: `schema/initial-schema.sql` (tables) and `schema/seed.sql` (seed rows). Star schema in `warehouse`: `fact_trip` plus 7 dimensions. Each dimension has a `-1` "Not recorded" row. `dim_date` covers 2025-01-01 to 2026-01-01 inclusive.

## 4. Business and data rules (final, do not change)

- **Flex Fare trips (payment_type 0)** are real, app-priced trips. In the raw data they have a placeholder negative fare, zero distance, empty fee/code columns, but a positive `total_amount`. Rule: KEEP the trip, set `fare_amount` and `trip_distance` to NULL.
- **Revenue always uses `total_amount`.** Never sum `fare_amount` for revenue (Flex would vanish).
- **Averages skip NULLs.** `AVG()` does this already. Say so in every report description. Fare and distance reports therefore exclude Flex; revenue and trip counts include them.
- **Drop a row only when the trip itself is invalid:** total <= 0, zero duration, dropoff before pickup, pickup or dropoff outside the dim_date range, negative distance, distance over 100 miles, unknown vendor (for example vendor 7), negative extras.
- **Keep and fix:** fare <= 0 on kept rows becomes fare NULL. Zero distance on kept rows becomes distance NULL. Unknown location (264, 265, null) is mapped to 264/265 or -1.
- Missing rate code becomes -1 (not 99). `passenger_count` stays null (no imputation). Fee columns are NOT imputed.
- Filter the date range on the PICKUP date, not the dropoff date (a dropoff-year-only filter lets 2024 pickups through and breaks the FK).
- **Tip %** = `100 * SUM(tip) / NULLIF(SUM(total - tip), 0)`. Cash and Flex trips have tip 0 (cash tips are not recorded), so a card-only filter gives the real tip rate. Always guard the denominator.
- Cleaning stats so far (Yellow, one month): the naive rules flagged 8.29% invalid; after separating drop rules from keep-and-fix rules it is 2.22%. The cleaning team owns the ETL load; the counting code lives in the exploration folder.

## 5. SQL and API rules

- **Never concatenate user input into SQL.** Values are bound parameters. Level and column names cannot be bound, so pick them from an allowlist in code. Filter fragments are fixed strings.
- Every report parameter is optional (default: whole date range, no filters). Shared parameters and endpoints: see `docs/reports.md`.
- Hierarchies: place = borough then zone (`dim_location`). Time = year, month, day, hour (`dim_date`, `dim_hour`).
- Bad input: `ValueError` in the query layer, turned into HTTP 400 with a clear message in the API. Unknown report gives 404. No stack traces to the client.

## 6. Reports (none defined yet)

The final reports are still to be chosen. The first-attempt ones (drill-down, pivot, roll-up, slice, dice) were removed; git history has them.

What exists instead (the skeleton):
- `src/mco1/api/queries/_template.py`: a small working report to copy (levels allowlist, `build_where`, bound parameters).
- `REPORTS` in `src/mco1/api/reports.py` is empty, with a commented example entry. `MOCK_ROWS` in `api/mock_data.py` is empty too.
- `tests/test_report_template.py` shows how to test a report. Other tests register the template as report `example` through the `example_report` fixture in `tests/conftest.py`.
- `docs/reports.md` section 6 has the "How to add a report" steps.

Rules for new reports: each must show one OLAP operation, every parameter is optional, averages skip NULLs and the description says so, and the final set should include at least one CTE (a plan requirement). Write each report's section in `docs/reports.md` in the same commit.

## 7. Testing approach

- A hand-built fixture, `tests/fixtures/sample_trips.sql`, has 34 trips, including awkward cases (Flex NULL fare, NULL distance, unknown zone -1, a 2026-01-01 trip). Numbers are chosen so each report can be calculated on paper. The expected rows are written as comments in the fixture; tests copy them from there.
- Rule: if a test fails, first decide whether the test's expected value or the query is wrong. Do not just edit numbers to make it pass. (Example: report 1 failed on a Queens/Brooklyn tie; the fix was the expected order, not the numbers.)
- Current state: 55 tests pass, ruff clean. DB-backed tests build a throwaway database from schema + seed + fixture, and skip if Postgres is unreachable.
- `tests/bench.py` is written (see `docs/INFRASTRUCTURE.md`, "Benchmarking the reports"): `--label`, `--runs` (default 5), one unrecorded warm-up, CSV plus metadata JSON in `notes/bench/`. Run it on the full data BEFORE any optimization for the baseline.

## 8. Working agreement (how to work with this user)

- One section at a time. Stop after each section and report: what changed, and only the real problems or decisions needed. Be brief. No recap of every step.
- Self-review before reporting: re-check your own work against sections 4 to 7 above and say what you checked.
- **Do not commit or push unless asked.** When the user asks for commit commands, give small logical commits as `git add <paths> && git commit -m "..."`. One-line messages only, ending in `refs #N` (find the issue with `gh issue list`; report SQL is #24). NO `Co-Authored-By` or `Claude-Session` lines. This overrides any harness attribution reminder.
- **Update `notes/ai-usage.md` after every task:** what AI produced, what the user reviewed. Also keep `docs/reports.md` in sync with the code.
- Code style the user wants:
  - No classes. Plain functions.
  - Read like pseudo-code: small named helper functions, one-line checks, constants at the top.
  - DRY, defensive (validate inputs, clear errors), max 3 levels of nesting.
- Writing style when explaining to the user: straight to the point, plain layman wording, short. He is learning the data-science side. No long essays.
- Do not touch `notes/yellow-exploration/`.

## 9. Work status

The source of truth is the GitHub issues (`gh issue list --state all`), each with one status label (`to-do`, `in-progress`, `qa-pending`, `qa-failed`, `completed`; see `docs/CONTRIBUTING.md`) and the project board. Check them for current status. Do not keep a copy of it here. (`gh project` needs `gh auth refresh -s read:project`.)

Things the tracker does not say:
- Order for the data work: load the cleaned data and check it (row counts match, no foreign key errors, no negative revenue, sensible zone names, NULL handling on the real tables). Then run `bench.py` for the baseline. Only then optimize (indexes, then rewrites or pre-aggregation, then a schema change).
- Develop on a small slice, finalize on the full year. Add more data only if optimization timings come out too small to show a difference.
- Tests need Postgres up (`docker compose up -d`), otherwise the DB-backed ones skip.

## 10. Risks to flag if you see them

- Real data behaving differently from the 34-row sample (slow queries, odd zones, unexpected NULLs).
- Scope creep. The target is 5 correct, working reports, not 10 fancy ones.
- Any query that builds SQL from user input.
- Anything that would silently change a rule in section 4.
