# Coding Standards, Workflow, and Contributing Guidelines

This document defines how we build, test, and hand off work as a team. All team members follow it so CI stays green, tracking stays clear, and anyone can pick up anyone else's work.

The project uses **Trunk-Based Development (TBD)**. Everyone works on the `master` branch. Commits are small, and `master` must always pass CI.

---

## Table of Contents

- [1. Team Workflow](#1-team-workflow)
  - [Issue Lifecycle (Board Progression)](#issue-lifecycle-board-progression)
  - [Chronological Execution](#chronological-execution)
- [2. Getting Started (New Teammate)](#2-getting-started-new-teammate)
  - [Prerequisites](#21-prerequisites)
  - [First-Time Setup](#22-first-time-setup)
  - [Get the Data](#23-get-the-data)
  - [Verify Your Setup](#24-verify-your-setup)
  - [Join the Workflow](#25-join-the-workflow)
  - [Daily Routine](#26-daily-routine)
- [3. Developer Guide](#3-developer-guide)
  - [Pre-Flight Checklist](#pre-flight-checklist)
  - [Code Style and Formatting](#code-style-and-formatting)
  - [Naming Conventions](#naming-conventions)
  - [Database and SQL Conventions](#database-and-sql-conventions)
  - [Writing Tests](#writing-tests)
  - [Commit Message Standards](#commit-message-standards)
- [4. Academic Integrity](#4-academic-integrity)
- [5. Directory Guide](#5-directory-guide)

---

## 1. Team Workflow

### Issue Lifecycle (Board Progression)

An issue has exactly one status label at any time.

| Step  | Label         | Description                                           | Set By           |
| :---- | :------------ | :---------------------------------------------------- | :--------------- |
| **1** | `to-do`       | The specification is ready for development            | Whoever writes it |
| **2** | `in-progress` | Someone is working on the issue                       | Developer        |
| **3** | `qa-pending`  | The code is on `master` and waits for review          | Automation       |
| **4** | `qa-failed`   | The reviewer found problems. Back to the developer    | Reviewer         |
| **5** | `completed`   | The work is verified and complete                     | Reviewer         |

Automation handles step 3. Everything else is set by hand on the GitHub issue.

> **Reviewer.** Nobody verifies their own work. The reviewer is any teammate other than the author, who checks the acceptance criteria and, just as important, can explain the change back.

### Chronological Execution

#### Step 1: Definition

**Action:** Create an issue with the **Task / Feature Request** template.
**Requirement:** Include clear Acceptance Criteria (AC), so a teammate can finish the task without asking you questions.
**Label:** `to-do` (the template sets it).

#### Step 2: Development

**Action:** Pull the latest `master`, assign yourself, and code.
**Label:** Move the issue to `in-progress`.
**Push:** Small commits, often. Never push something that breaks CI.

#### Step 3: QA Handoff

When the AC is met, make the final commit with the magic syntax:

```
feat(etl): load zone lookup into dim_zone #qa refs #12
```

**Automation:** The `QA Handoff` workflow does these actions:

1. It assigns you to the issue
2. It clears old status labels
3. It sets the label to `qa-pending`
4. It posts a comment with your commit link and review instructions

If you use `#qa` without an issue number, or with a number that does not exist, the workflow opens a new `[QA Request]` issue for you instead.

#### Step 4: Verification

**Action:** The reviewer pulls `master`, runs the change locally, and checks it against the AC.

**Result (Pass):** Change the label to `completed` and close the issue.

**Result (Fail):**

1. Change the label to `qa-failed`. This is a high-priority to-do item.
2. Write a comment with the steps to reproduce, expected behavior, actual behavior, and logs.
3. Assign the issue back to the developer.

Bugs found outside a handoff go in a **Bug Report** issue (label `qa-failed`).

#### Step 4.5: The Fix Cycle

`qa-failed` issues have priority over new work. Move the label back to `in-progress`, fix it, and push with `#qa refs #<issue>` to send it back for review.

---

## 2. Getting Started (New Teammate)

Do these in order. Each step has a check, so you know it worked before moving on. If you get stuck, see [Troubleshooting](./INFRASTRUCTURE.md#9-troubleshooting) before asking.

### 2.1 Prerequisites

Install these tools first.

| Tool                                                       | Why we need it                              | Check it worked        |
| :--------------------------------------------------------- | :------------------------------------------ | :--------------------- |
| [Git](https://git-scm.com/downloads)                       | Clone the repo, commit                      | `git --version`        |
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Runs PostgreSQL 16 in a container    | `docker --version` and `docker info` (no error) |
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | Python, virtualenv and dependencies      | `uv --version`         |
| [Bun](https://bun.sh/docs/installation)                    | JavaScript runtime and package manager      | `bun --version`        |
| [GitHub CLI](https://cli.github.com/) (optional)           | Labels and issues from the terminal         | `gh --version`         |

- **Python:** you do not install Python yourself. `uv` downloads the right version (3.11 or newer) when you run `uv sync`.
- **Docker must be running.** Open Docker Desktop and wait until it says it is running. `docker info` fails when it is not.
- **Windows:** see [2.1.1 Windows Setup](#211-windows-setup). Most of the team is on Windows, so this is the main path.
- **Ports:** 5432 (PostgreSQL), 8000 (API) and 5173 (Vite) must be free.

#### 2.1.1 Windows Setup

Everything in this repo runs natively on Windows 10/11. Use **PowerShell** (not Git Bash, not `cmd`) for every command in this document.

Install the tools from a PowerShell window (`winget` ships with Windows 11 and current Windows 10):

```powershell
winget install Git.Git
winget install Docker.DockerDesktop
winget install astral-sh.uv
winget install Oven-sh.Bun
winget install GitHub.cli
```

Then **close and reopen PowerShell** so the new tools are on your `PATH`, and run the checks in the table above.

Docker Desktop on Windows:

1. Run it once after installing and accept the terms. It may ask you to enable WSL 2 or virtualization. Say yes and restart if it asks.
2. If it fails to start, turn on virtualization (VT-x / SVM) in your BIOS.
3. Leave the default settings. Its WSL 2 backend runs the container, you do not have to use WSL yourself.
4. Keep it open while you work. `docker info` fails when Docker Desktop is not running.

Windows gotchas:

- **Use PowerShell, not Git Bash.** Git Bash rewrites paths like `/data` into `C:/Program Files/Git/data` and breaks `docker exec` commands. If you must use Git Bash, prefix the command with `MSYS_NO_PATHCONV=1`.
- **Line endings.** The repo has a `.gitattributes` that forces LF, so files behave the same as on macOS and Linux. Do not turn `core.autocrlf` tricks on top of it. If a file shows every line as changed, re-clone.
- **Redirects.** PowerShell does not support `<` to feed a file into a command. Use `Get-Content file.sql | docker exec -i mco1-db psql -U YOUR_USER -d YOUR_DATABASE` instead of `... < file.sql`, replacing the placeholders with values from `.env`.
- **Local PostgreSQL.** If you installed PostgreSQL on Windows before, its service may already use port 5432. Stop it in `services.msc`, or you get a "port already in use" error.
- **Optional WSL2.** If you prefer Linux tooling, WSL2 (Ubuntu) works too. Turn on Docker Desktop's WSL integration, clone inside the WSL filesystem (`~/`, not `/mnt/c/`), and follow the macOS/Linux commands.

### 2.2 First-Time Setup

```bash
git clone https://github.com/Factastic-Four/stadvdb-mco1.git
cd stadvdb-mco1

uv sync                          # installs Python deps into .venv
uv run python -m mco1.setup      # .env, database, data and warehouse in one go
cd web && bun install            # installs frontend deps
```

Docker Desktop must be running before `mco1.setup`. The commands are the same in PowerShell, macOS and Linux. The default is a quick setup (Green taxis only, a few minutes). Use `uv run python -m mco1.setup --full` for Green and Yellow (about 20.8 million trips); that is the one to use for benchmarks and final numbers. See the README quick setup and [INFRASTRUCTURE.md](./INFRASTRUCTURE.md#loading-the-warehouse) for what each step does.

### 2.3 The Data

The `data/` folder is gitignored, so each teammate builds their own copy, and `mco1.setup` does it: it downloads the 2025 TLC files and cleans them with the pipeline in `scripts/etl/` (the E and T of the ETL; the loader in `src/mco1/etl/` is the L). The cleaned CSVs land in `data/clean/`. If someone gives you ready-made CSVs (`green_taxi.csv`, `yellow_taxi.csv`, or the `.csv.gz` versions), put them in `data/clean/` before running setup and it skips the download. The database container sees the folder read-only at `/data`.

### 2.4 Verify Your Setup

Run each check. All of them must pass.

| # | Check                | Command                                                        | Expected result                                  |
| :- | :------------------ | :------------------------------------------------------------- | :----------------------------------------------- |
| 1 | Database is healthy  | `docker inspect -f '{{.State.Health.Status}}' mco1-db`         | `healthy` (can take about 10 seconds after start) |
| 2 | Can open psql        | `docker exec -it mco1-db psql -U YOUR_USER -d YOUR_DATABASE -c 'select 1'` | A table showing `1`; use values from `.env` |
| 3 | Data is visible      | `docker exec mco1-db ls /data`                                 | `clean`, `green`, `raw` (and `yellow` after a full setup) |
| 4 | API works            | `uv run uvicorn mco1.api.main:app --reload`, then open <http://localhost:8000/health> | `{"status":"ok"}` |
| 5 | Frontend works       | `cd web && bun run dev`, then open <http://localhost:5173>     | The Vite + Svelte starter page                   |
| 6 | Pre-flight passes    | The four commands in the [Pre-Flight Checklist](#pre-flight-checklist) | No errors                                 |

### 2.5 Join the Workflow

1. Accept the GitHub org invite.
2. Read [Section 1](#1-team-workflow) of this document, and [INFRASTRUCTURE.md](./INFRASTRUCTURE.md) so you know what runs where.
3. Pick a `to-do` issue from the board, assign yourself, and move it to `in-progress`.

### 2.6 Daily Routine

```bash
git pull                            # always start from the latest master
docker compose up -d                # if Docker was restarted
uv sync                             # if pyproject.toml or uv.lock changed
cd web && bun install               # if web/package.json or bun.lock changed
```

If setup does not work on your machine, that is a bug in our docs. Fix the docs in the same commit that fixes your setup.

---

## 3. Developer Guide

### Pre-Flight Checklist

Before you push to `master`, run these. They are exactly what CI runs.

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
cd web && bun run check && bun run build
```

**If CI fails on `master`, the person who broke it fixes it immediately.**

### Code Style and Formatting

Formatting and lint rules are enforced by tools. If a tool can fix it, do not discuss it in review.

**Python** (enforced by `ruff`):

- Format with `uv run ruff format .`. Lint with `uv run ruff check .`.
- Type hints on function signatures.
- Maximum 3 to 4 levels of indentation. Extract a function when logic gets deeper.

**Svelte / TypeScript** (enforced by `svelte-check`):

- Keep components small. One component, one job.
- Fetch data through `/api/...` only. Never hardcode `localhost:8000` in the frontend, because the Vite proxy handles it.

**Guard clauses.** Handle edge cases and errors first, and keep the happy path at the lowest indentation level:

```python
if not rows:
    return []

return [to_report_row(row) for row in rows]
```

### Naming Conventions

- **No abbreviations.** `pickup_datetime`, not `pu_dt`. `zone`, not `z`.
- **No single-letter variables** (except SQL table aliases in short queries, and then use readable ones such as `f` for `fact_trip` only when the query fits on a screen).
- **Units in names** when the type does not carry the unit: `trip_distance_miles`, `timeout_seconds`.
- **No `utils.py` or `helpers.py`.** Put functions in a module named for what it does (`zone_lookup.py`, `trip_cleaning.py`).
- **Imports** are absolute from the package (`from mco1.db import get_conn`), never relative paths or `sys.path` edits.
- **SQL objects:** `snake_case`. Tables: `dim_*` for dimensions, `fact_*` for facts, `stg_*` for staging.

### Database and SQL Conventions

- **Schema lives in `schema/`.** Every change to the warehouse is a `.sql` file there, numbered in run order (`001_staging.sql`, `002_dimensions.sql`...). Never change the database by hand without saving the SQL.
- **The schema must be re-runnable.** A teammate must be able to rebuild from zero with `docker compose down -v` and the scripts.
- **Parameterize queries.** Use `%s` placeholders with psycopg. Never build SQL with f-strings from request input, because OLAP endpoints take user parameters.
- **Record every optimization experiment** in `notes/`: the query, the `EXPLAIN ANALYZE` before, the change, the `EXPLAIN ANALYZE` after. The report is built from these notes.

### Writing Tests

Python tests go in `tests/` and use `pytest`. Name tests so they read as a plan, using Given/When/Then:

```python
def test_given_negative_fare_when_cleaning_then_row_is_dropped():
    rows = [{"fare_amount": -5.0}, {"fare_amount": 12.5}]

    cleaned = drop_invalid_fares(rows)

    assert cleaned == [{"fare_amount": 12.5}]
```

- Test cleaning rules and pure logic first. They are cheap and they catch the bugs that matter.
- Do not test against the shared dev database from unit tests. Pass data in.

Run with `uv run pytest`.

### Commit Message Standards

The project uses a lightweight version of **Conventional Commits**.

**Format:**
`<type>(<optional scope>): <description> [#qa] [refs #issue_id]`

| Type       | Use for                                          |
| :--------- | :----------------------------------------------- |
| `feat`     | A new feature                                    |
| `fix`      | A bug fix                                        |
| `chore`    | Maintenance (dependencies, tooling)              |
| `docs`     | Documentation changes                            |
| `refactor` | A change that neither fixes a bug nor adds a feature |
| `perf`     | An optimization (index, query rewrite)           |

**Flags:**

- `#qa`: Triggers the QA Handoff workflow. Must be on the first line of the message.

**Examples:**

```
feat(schema): add fact_trip and dimensions #qa refs #7
perf(app): add composite index on pickup date and zone refs #21
docs(workflow): update contributing guidelines
```

---

## 4. Academic Integrity

This is graded coursework with a strict academic-integrity policy, and every member is graded on understanding and explaining the whole project.

- **You must be able to explain every line you commit.** If you cannot explain it at the defense, it does not belong in `master`.
- **Follow the course policy on AI tools.** Boilerplate and tooling setup is fine. Project logic (schema design, ETL rules, queries, OLAP behavior, the report) is written by us. When in doubt, ask the instructor before, not after.
- **Reviewers ask "why", not only "does it run".** A review that ends with the author explaining their design is a good review.
- **Cite sources.** Copied SQL, snippets, or ideas from the web or a book get a comment with the link, and go in the report's references.

---

## 5. Directory Guide

| Directory  | What goes here                                       | Rule of thumb                                     |
| :--------- | :--------------------------------------------------- | :------------------------------------------------ |
| `data/`    | Raw Parquet and CSV files                            | Never committed. Everyone downloads their own     |
| `schema/`  | Numbered `.sql` files for the warehouse              | Every DB change is a file here                    |
| `src/mco1/`     | The Python package. `db.py` is shared            | `api` and `etl` never import each other. Both import `mco1.db` |
| `src/mco1/api/` | FastAPI routes                                   | Routes stay thin. SQL is parameterized            |
| `scripts/etl/`  | Standalone ETL program, separate from the notebook and the backend | Run from inside the folder: `python main.py`. Steps stay separate and re-runnable |
| `web/`     | Svelte frontend                                      | Talks to the API through `/api` only              |
| `tests/`   | pytest tests                                         | Mirror the module you are testing                 |
| `report/`  | ACM-format report sources                            | Built PDFs are gitignored                         |
| `notes/`   | `EXPLAIN ANALYZE` logs, meeting notes, decisions     | Write it down while it is fresh                   |
| `docs/`    | Team documentation                                   | Update with the change that makes it stale        |
