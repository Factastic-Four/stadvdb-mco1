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

## This baseline next to the 2026-10-15 baseline (median ms)

Same data and settings, different day. The difference is run-to-run variance.

| report | level | filters | 2026-10-15 | this run | change |
| :-- | :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 2291 | 3113 | +36% |
| cardtip | borough_daytype | borough=Manhattan;payment_type=1 | 11406 | 20872 | +83% |
| cardtip | borough_daytype | none | 9911 | 15558 | +57% |
| drilldown | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1188 | 1737 | +46% |
| drilldown | borough | borough=Manhattan;payment_type=1 | 2132 | 4029 | +89% |
| drilldown | borough | none | 3130 | 6983 | +123% |
| drilldown | hour | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1251 | 1793 | +43% |
| drilldown | hour | borough=Manhattan;payment_type=1 | 3153 | 4526 | +44% |
| drilldown | hour | none | 3735 | 6257 | +68% |
| drilldown | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1289 | 1853 | +44% |
| drilldown | zone | borough=Manhattan;payment_type=1 | 3444 | 4912 | +43% |
| drilldown | zone | none | 4171 | 6627 | +59% |
| pivot | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1164 | 1607 | +38% |
| pivot | borough | borough=Manhattan;payment_type=1 | 1606 | 2924 | +82% |
| pivot | borough | none | 2315 | 4730 | +104% |
| pivot | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1214 | 1697 | +40% |
| pivot | zone | borough=Manhattan;payment_type=1 | 1985 | 3581 | +80% |
| pivot | zone | none | 2619 | 4611 | +76% |
| rate_share | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1626 | 1945 | +20% |
| rate_share | month | borough=Manhattan;payment_type=1 | 2864 | 4892 | +71% |
| rate_share | month | none | 3545 | 7541 | +113% |
| rate_share | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1504 | 1915 | +27% |
| rate_share | year | borough=Manhattan;payment_type=1 | 2607 | 4652 | +78% |
| rate_share | year | none | 3256 | 7175 | +120% |
| rollup | day | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1583 | 2729 | +72% |
| rollup | day | borough=Manhattan;payment_type=1 | 8166 | 16603 | +103% |
| rollup | day | none | 10118 | 24315 | +140% |
| rollup | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1449 | 2388 | +65% |
| rollup | month | borough=Manhattan;payment_type=1 | 6572 | 13971 | +113% |
| rollup | month | none | 7777 | 19097 | +146% |
| rollup | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1308 | 1893 | +45% |
| rollup | year | borough=Manhattan;payment_type=1 | 5479 | 11477 | +109% |
| rollup | year | none | 6699 | 15768 | +135% |
