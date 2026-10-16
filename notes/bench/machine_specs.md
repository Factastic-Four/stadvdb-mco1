# Machine specs and data summary

Recorded 2026-10-16T19:56:44+08:00 before the full optimization run.

## Machine

| Item | Value |
| :-- | :-- |
| OS | CachyOS (kernel 7.2.4-3-cachyos) |
| CPU | AMD Ryzen 7 5800HS with Radeon Graphics |
| Architecture | x86_64 |
| Cores / threads | 8 cores / 16 threads |
| RAM | 15Gi |
| Disk | NVMe SSD (INTEL SSDPEKNU512GZ), 475G total, 360G free on /home |
| Docker | 29.7.2, Docker Desktop (memory cap 14.65 GiB, 16 CPUs), as reported by `docker info` in the env check |
| Postgres | 16.15 (Debian 16.15-1.pgdg13+2) in container mco1-db |

Postgres settings (benchmark defaults): shared_buffers 256MB, work_mem 4MB, effective_cache_size 4GB, max_parallel_workers_per_gather 2, jit on.

## Data

- Source: NYC TLC 2025 trip-record parquet files (Green and Yellow, months 1 to 12), downloaded and cleaned on this machine by `mco1.setup --full --skip-optimizations` (scripts/etl/build_clean.py), loaded 2026-10-16.
- Loaded with the loader change that drops trips whose dropoff date is outside dim_date: **3 rows dropped at load** (all Yellow, dropoff 2026-01-02 or 2026-01-05).
- Rows in fact_trip: **44,697,203** (Yellow 44,168,230; Green 528,973). This differs from the 20,806,646 in the older baseline notes because the cleaning rules changed; results are not comparable with that baseline.
- Locations: 266. Dates: 366. Pickup months present: 12 (pickups 2025-01-01 to 2025-12-31).
- This is the dataset the benchmark measured. After this run `dim_date` was extended to 2026-01-31 (`schema/seed.sql`), so a fresh `mco1.setup --full` now keeps those 3 trips and loads 3 more rows with 396 dates; the benchmark was not re-run on that dataset.
- fact_trip size: 7021 MB total (6062 MB table, 957 MB indexes).
