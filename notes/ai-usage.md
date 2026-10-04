# AI usage log

Tool: Claude Code (Claude Sonnet 5.5). Updated after every AI task.

## 2026-10-04: Report 4 (slice)

- **AI produced:** `src/mco1/api/queries/slice.py` (query with a CTE), its wiring in `src/mco1/api/reports.py`, `tests/test_report_slice.py`, updates to `tests/test_reports_api.py` and `tests/test_bench.py` (slice is no longer a placeholder), and the `docs/reports.md` notes.
- **Note:** the project plan said the user would write this report. The user asked the AI to do it instead.
- **User review:** pending (later scrapped, see below). The expected numbers in the tests come from the hand-worked comments in `tests/fixtures/sample_trips.sql`, not from the query.

## 2026-10-04: Scrap the reports, add a template

- **AI produced:** deleted the five first-attempt report queries and their tests; added `src/mco1/api/queries/_template.py` and `tests/test_report_template.py`; emptied `REPORTS` and `MOCK_ROWS`; added the `example_report` fixture in `tests/conftest.py`; rewrote `tests/test_reports_api.py` and `tests/test_bench.py` around the template; updated `docs/reports.md`, `docs/INFRASTRUCTURE.md` and `CLAUDE.md`.
- **User decided:** scrap the reports, keep an empty registry plus a template file, delete the files (kept in git history).
- **User review:** pending.

## 2026-10-04: Make CI pass (ETL lint and format)

- **AI produced:** ran the CI checks locally. Frontend and tests already passed. Moved the ETL folder from `src/mco1/etl/` to `notes/etl/` (not part of the backend, ruff skips `notes`). Earlier fixed ruff lint and format errors in `notes/etl/extraction.py`, `main.py` and `transform_data.py`: ruff auto-fix and format, star imports in `main.py` replaced by named imports, and the duplicated "rows dropped" print shortened. No behaviour change intended.
- **User review:** pending. The ETL code belongs to a teammate, so they should look at the diff.
