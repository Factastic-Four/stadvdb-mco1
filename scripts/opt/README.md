# Optimization runs (scripts/opt)

Times the original report queries against three optimized versions, with the
versions taking turns (original, X, original, X, ...) so any drift in the machine
hits both alike. Nothing here runs on its own: you start it.

| Stage | Version | What it is |
| :-- | :-- | :-- |
| 1 | `rewrite` | Group `fact_trip` by its keys first, join the dimensions to that small result |
| 2 | `index` | The rewrite plus two covering indexes (`schema/optimizations.sql`) |
| 3 | `mv` | The rewrite reading summary tables A to E (`schema/summary_tables.sql`; D is B without the date and serves drilldown and pivot, E is C at month grain with the weekend flag and serves rate_share and cardtip, both when no date filter is set), falling back to the original when a table is missing or a filter is not covered |

Filter sets (all stages): none; `borough=Manhattan;payment_type=1`;
`borough=Manhattan` with `2025-03-01` to `2025-03-31`. Each query gets 1 warm-up and
5 timed runs per version.

Running on a separate Linux PC: see `scripts/opt/PC_SETUP.md`.

## Before you start

1. Stop everything that is not `mco1-db`: the Supabase containers, the Vite dev
   server (5173) and the API (8000). The script aborts if another container is
   running and warns if a dev port is listening.
2. `mco1-db` must be up with the full data loaded (about 44.7 million rows).
3. Plug the Mac in. Close other heavy apps.

## Commands

Look at the plan first. This runs nothing and writes no log:

```
scripts/opt/run_all.sh --dry-run
```

Run everything (about 1.5 to 2.5 hours). `caffeinate` keeps the Mac awake for the
whole run:

```
caffeinate -dimsu scripts/opt/run_all.sh
```

Quick run (about 45 to 75 minutes for all three stages): 1 warm-up, 3 timed runs
and two filter sets (none, and `borough=Manhattan` with `2025-03-01` to
`2025-03-31`). Everything else stays the same: clean start per stage, the complete
EXCEPT proof on all three filter sets (including Manhattan + card), the
summary-table safeguard, `final_table.md`, and `baseline_final/`, whose README says
it was a quick run.

```
caffeinate -dimsu scripts/opt/run_all.sh --quick
```

Run one stage alone (add `--quick` to any of these for the quick version):

```
caffeinate -dimsu scripts/opt/run_all.sh --stage 1
caffeinate -dimsu scripts/opt/run_all.sh --stage 2
caffeinate -dimsu scripts/opt/run_all.sh --stage 3
```

Watch the log from a second terminal:

```
tail -f notes/bench/run_all.log
```

Back to the original tables only (drops the indexes and summary tables):

```
scripts/opt/drop_optimizations.sh
```

The script also refuses to start if the Postgres settings differ from the baseline
defaults (shared_buffers 256MB, work_mem 4MB, effective_cache_size 4GB,
max_parallel_workers_per_gather 2, jit on). It prints what differs. `--allow-settings`
overrides that, and the run is marked as such in `opt1_env_check.json`.

The environment check records the OS, CPU, RAM, disk type, Docker version (Desktop or
Engine), container memory limit, and the Postgres version and settings. It works on
macOS and Linux. On macOS the Docker memory figure is the Docker Desktop VM cap; on
Linux Docker Engine it is the host RAM and the container limit is reported
separately.

The script stops at the first failure (`set -euo pipefail`). An EXCEPT difference
stops the run before any timing is taken for that stage.

## Time estimates

The script prints them at the start. Basis: the sum of the original medians over the
11 report and level combinations is about 57 s for no filter, 49 s for Manhattan +
card and 18 s for Manhattan + March.

| Part | Quick | Full |
| :-- | :-- | :-- |
| EXCEPT proof (all 3 filter sets, each query run twice per version) | 6 to 8 min | 6 to 8 min |
| Interleaved bench | 7 to 10 min | 17 to 25 min |
| Plans | about 1 min | about 1 min |
| Index build and VACUUM (stage 2) | 3 to 5 min | 3 to 5 min |
| Summary table build (stage 3) | 4 to 10 min | 4 to 10 min |
| Per stage | 12 to 30 min | 30 to 55 min |

These are estimates from the earlier medians, not measurements of this script. The
rewrite, index and mv versions are assumed to be no slower than the original.

## What each stage does

Every stage starts by dropping the indexes and summary tables, so the original is
always timed on bare tables except in stage 2, where the indexes are what is being
measured.

1. Stage 1: EXCEPT proof, interleaved bench (original, rewrite), plans.
2. Stage 2: build the indexes (timed, sizes saved), EXCEPT proof, interleaved bench
   (original, index), plans.
3. Stage 3: build summary tables A to E one at a time (timed, sizes and row counts
   saved), EXCEPT proof, interleaved bench (original, mv), plans. Safeguard: A is
   built first and its row count printed. If B then has more than 15,000,000 rows,
   the run stops with exit code 2 before building C, and prints what to drop from B
   (vendor_key first, then taxi_type_key) and what that costs. B is left built.
4. After the stages: `baseline_final/` from the stage 1 original rows, and
   `final_table.md`.

The script leaves the database with the summary tables present (if stage 3 ran) and
no indexes. Run `scripts/opt/drop_optimizations.sh` to reset.

## Output

| File | Content |
| :-- | :-- |
| `notes/bench/run_all.log` | everything the run printed, with timestamps |
| `notes/bench/opt1_env_check.json` | containers, VM memory and CPUs, live row count, dev ports |
| `notes/bench/proofs/opt1_<version>_except.txt` | the EXCEPT proof, one line per report, level and filter set |
| `notes/bench/opt1_rewrite_<date>.csv`, `opt1_index_<date>.csv`, `opt1_mv_<date>.csv` | timed rows of each version |
| `notes/bench/baseline_final/` | the original rows from stage 1, JSON metadata, `README.md` (row count, Postgres settings, VM memory, containers, commands, and the 2026-10-15 medians next to this run) |
| `notes/bench/opt1_original_s2_<date>.csv`, `opt1_original_s3_<date>.csv` | the original rows timed next to index and mv |
| `notes/bench/opt1_index_build.json`, `opt1_mv_build.json` | build times and sizes |
| `notes/bench/plans/opt1_s<stage>_<version>_<report>_<level>.txt` | EXPLAIN (ANALYZE, BUFFERS) |
| `notes/bench/final_table.md` | medians and speedups, all versions |
| `notes/bench/raw/` | the raw per-version CSV and JSON from `tests/bench.py` (label `opt1_s<stage>_quick` for a quick run) |

Speedups in `final_table.md` divide the same stage's interleaved original by that
version, so drift between stages does not leak in.

## Files

- `scripts/opt/run_all.sh`: the runner, with `--stage` and `--dry-run`
- `scripts/opt/drop_optimizations.sh`: removes the indexes and summary tables
- `scripts/opt/tools.py`: environment check, timed index and view builds, collecting
  rows, `baseline_final/` and the final table
- `schema/optimizations.sql`, `schema/summary_tables.sql`, `schema/drop_optimizations.sql`
- `notes/bench/compare_versions.py`: the EXCEPT proof
- `notes/bench/save_plans.py`: saves EXPLAIN plans
- `tests/bench.py` with `--interleave --versions original,<version>` and `--quick`
