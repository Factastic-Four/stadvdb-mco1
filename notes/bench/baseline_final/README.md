# Official baseline (original queries)

These are the original report queries, timed interleaved with the rewrite
(original, rewrite, original, ...) so machine drift hits both alike.
They are the baseline for all later optimization stages.

- Date: 2026-10-16T20:10:35+08:00
- fact_trip rows (read live): 44,697,203
- Postgres: PostgreSQL 16.15 (Debian 16.15-1.pgdg13+2) on x86_64-pc-linux-gnu, compiled by gcc (Debian 14.2.0-19) 14.2.0, 64-bit
- Postgres settings: shared_buffers=256MB, work_mem=4MB, effective_cache_size=4GB, maintenance_work_mem=256MB, max_parallel_workers_per_gather=2, jit=on
- OS: CachyOS (kernel 7.2.4-3-cachyos)
- CPU: AMD Ryzen 7 5800HS with Radeon Graphics, 16 logical cores
- RAM: 15.02 GiB
- Disk: nvme ssd (/dev/nvme0n1p2)
- Docker: 29.7.2 (Docker Desktop)
- Docker memory: 14.65 GiB, the Docker Desktop VM memory cap, 16 CPUs
- Container memory limit: none (the container can use all of the memory above)
- Container CPU limit: none
- Timing: 5 timed runs after 1 warm-up per query, milliseconds
- Filter sets: none, borough=Manhattan;payment_type=1
- Git: {'commit': '3dc4411', 'uncommitted_changes': True}

## Environment at the start of the run

- Containers running (docker ps): mco1-db (postgres:16)
- Dev ports 5173, 5174 and 8000 listening: none
- The Vite dev server, the API and the Supabase containers were stopped for the run. run_all.sh checked this before starting.

## Commands

    tests/bench.py --interleave --versions original,rewrite --label opt1_s1_default --out-dir notes/bench/raw
    tests/bench.py --interleave --versions original,rewrite --label opt1_s1_month --out-dir notes/bench/raw --filter date_from=2025-03-01 --filter date_to=2025-03-31 --filter borough=Manhattan

## Comparison with the 2026-10-15 baseline

The 2026-10-15 numbers were taken on a different machine with 20,806,646 rows and are not comparable with this baseline.
