# Query Optimization of the Report Workload

## At a glance

All numbers are medians of five warm runs on 44,697,203 trips, and every speedup divides by the original query timed in the same stage. Stages 1 and 2 ran on 2026-10-16 and stage 3 on 2026-10-17, after summary tables D and E were added.

| Technique | Best case | Typical case | Worst case | Extra cost |
| :-- | :-- | :-- | :-- | :-- |
| Query rewrite | rollup by day, 6.90× | 1.2× to 1.7× | rate_share, 0.59× (slower) | none |
| Covering indexes | rollup by day, 7.19× | 1.2× to 3.0× | rate_share, 0.66× (slower) | 1,642 MB, 67.7 s to build |
| Summary tables | cardtip with card payments, 1438× | 100× to 500× | drilldown by hour in March, 8.62× | 495 MB, 87.4 s to build |

Every optimized query returns exactly the same rows as the original (33 of 33 combinations, for all three techniques).

## 1 Experimental Setup

All measurements come from one machine: an AMD Ryzen 7 5800HS (8 cores, 16 threads) with 15 GiB of RAM and a 475 GB NVMe SSD, running CachyOS (kernel 7.2.4-3-cachyos). PostgreSQL 16.15 ran in the container `mco1-db` under Docker 29.7.2 (Docker Desktop, 14.65 GiB VM memory cap, 16 CPUs) with `shared_buffers` 256MB, `work_mem` 4MB, `effective_cache_size` 4GB, `max_parallel_workers_per_gather` 2 and JIT on. The fact table holds 44,697,203 trips, of which 44,168,230 are Yellow and 528,973 are Green, joined to 266 locations and 366 dates. Three Yellow trips whose dropoff date (2 or 5 January 2026) fell outside `dim_date` were dropped at load. `dim_date` was extended to 2026-01-31 after this run, so a fresh setup keeps them (44,697,206 rows); the benchmark was not re-run on that dataset. Before any optimization `fact_trip` occupied 7021 MB, 6062 MB of it the table itself. An earlier run on a different machine with 20,806,646 rows is not comparable and is not used anywhere in this section.

Every report was timed at each of its levels with three filter sets: no filter, borough Manhattan with payment type 1, and borough Manhattan with pickup dates from 1 to 31 March 2025. Each query was run once as a warm-up and then five times, and the original and the optimized version took turns (original, optimized, original, and so on), so that slow drift of the machine affects both alike. We report the median of the five runs. Each stage ran on the same data. For the baseline run the Vite server, the API and the Supabase containers were stopped, and `mco1-db` was the only container running; the run script checked this before starting. Because the original SQL was timed again in every stage, each speedup divides by the original measured in the same stage. Execution plans are single `EXPLAIN (ANALYZE, BUFFERS)` runs taken without filters.

Data sources: `notes/bench/machine_specs.md`, `notes/bench/opt1_env_check.json`, `notes/bench/baseline_final/README.md`, `notes/bench/raw/opt1_s*.json`, `notes/bench/opt1_mv_build.json`.

## 2 Baseline

The original queries join `fact_trip` to the dimensions and aggregate afterwards. Table 1 gives their medians, from 1,607 ms (pivot by borough, March) to 24,315 ms (rollup by day, no filter).

**Table 1.** Median time of the original queries (ms).

| Report | Level | None | Manhattan, payment 1 | Manhattan, March |
| :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | 15558 | 20872 | 3113 |
| drilldown | borough | 6983 | 4029 | 1737 |
| drilldown | hour | 6257 | 4526 | 1793 |
| drilldown | zone | 6627 | 4912 | 1853 |
| pivot | borough | 4730 | 2924 | 1607 |
| pivot | zone | 4611 | 3581 | 1697 |
| rate_share | month | 7541 | 4892 | 1945 |
| rate_share | year | 7175 | 4652 | 1915 |
| rollup | day | 24315 | 16603 | 2729 |
| rollup | month | 19097 | 13971 | 2388 |
| rollup | year | 15768 | 11477 | 1893 |

Data sources: `notes/bench/final_table.md` (column "original"), `notes/bench/raw/opt1_s1_*-original.csv`.

For the plans we saved (cardtip, drilldown by zone, pivot by zone, rate_share by month and rollup by day), four of the five reports run a Parallel Seq Scan of `fact_trip` with two workers, while rollup by day runs a single-process Seq Scan. The scan reads the whole table every time: the rate_share plan reports shared hit=32,500 and read=743,522 buffers and the rollup plan hit=32,494 and read=743,460, about 776,000 pages of 8 kB. The scan is not the largest cost. In the rate_share plan each worker finishes scanning after 1,486 ms, the hash joins have delivered their rows only after 8,275 ms, and the query ends at 11,394 ms, so the joins and the aggregation over about 44.7 million rows dominate. In the rollup plan all 44,697,203 rows pass through two hash joins before the aggregate, and that single run took 31,952 ms against a median of 24,315 ms. The filtered medians are mostly lower than the unfiltered ones but still reach 20,872 ms (cardtip with the payment filter). We did not save a plan for a filtered query, so we make no statement about what those queries scan.

Data sources: `notes/bench/plans/opt1_s1_original_*.txt`, `notes/bench/final_table.md`.

## 3 Technique 1: Query Rewrite

The rewrite applies the heuristic of pushing aggregation below the joins. `fact_trip` is first grouped, in a common table expression, by the keys the report needs, and only the resulting rows are joined to the dimension tables and aggregated again. Sums and counts are kept as sums and counts (sum and count of the fare, sum of the tip, sum of the total minus the tip), so averages and percentages are recomputed exactly after the join. Filters on fact columns move into the grouped query, while the borough filter stays on the dimension join. The grouping keys are the pickup location (drilldown by borough or zone), the pickup hour (drilldown by hour), location and hour (pivot), the pickup date (rollup), date and location restricted to card payments (cardtip) and location, date and rate code (rate_share).

**Table 2.** Median time in ms of the rewritten queries, with the speedup over the original of the same stage in parentheses.

| Report | Level | None | Manhattan, payment 1 | Manhattan, March |
| :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | 8573 (1.81×) | 18194 (1.15×) | 2304 (1.35×) |
| drilldown | borough | 5606 (1.25×) | 4279 (0.94×) | 1862 (0.93×) |
| drilldown | hour | 5184 (1.21×) | 4529 (1.00×) | 1824 (0.98×) |
| drilldown | zone | 5443 (1.22×) | 4232 (1.16×) | 1752 (1.06×) |
| pivot | borough | 2810 (1.68×) | 2434 (1.20×) | 1571 (1.02×) |
| pivot | zone | 2704 (1.71×) | 2332 (1.54×) | 1463 (1.16×) |
| rate_share | month | 11063 (0.68×) | 7889 (0.62×) | 1948 (1.00×) |
| rate_share | year | 11288 (0.64×) | 7892 (0.59×) | 1927 (0.99×) |
| rollup | day | 3523 (6.90×) | 6712 (2.47×) | 1848 (1.48×) |
| rollup | month | 3525 (5.42×) | 6452 (2.17×) | 1813 (1.32×) |
| rollup | year | 3499 (4.51×) | 6405 (1.79×) | 1777 (1.07×) |

Data sources: `notes/bench/final_table.md`, `notes/bench/raw/opt1_s1_*-rewrite.csv`.

Rollup gains most, and the plans show why. The original rollup by day joins all rows before a MixedAggregate and took 31,952 ms in the saved plan. The rewrite aggregates inside the parallel scan, so each worker's Partial HashAggregate holds 365 groups in 285 kB, `dim_date` is joined to those 365 rows, and the plan takes 4,270 ms. The pivot by zone behaves the same way: each worker holds about 6,058 groups in 721 kB, and the plan time falls from 6,524 ms to 3,548 ms. Without a filter the rewrite is 4.51 to 6.90 times faster for rollup and 1.68 to 1.71 times faster for pivot, and it gives 1.21 to 1.25 times for drilldown and 1.81 times for cardtip. With the March filter the gains are small (0.93 to 1.48 times).

The negative result is rate_share, where the rewrite is slower than the original: 0.68 times (month) and 0.64 times (year) without a filter, and 0.62 and 0.59 times with the payment filter. The plan of the rewrite for rate_share by month (13,857 ms) shows a hash aggregate that does not fit in memory. Grouping `fact_trip` by location, date and rate code produces 578,103 partial groups across the three processes, and 258,780 after the final aggregation. The Partial HashAggregate reports Planned Partitions 32, Batches 33, Memory Usage 8,209 kB and Disk Usage 612,456 kB in the leader, with 580,624 kB and 585,760 kB in the two workers. The partial results are then sorted on disk (external merge, 21,560 kB, 20,848 kB and 20,840 kB), and the plan reports temp read=225,884 and written=438,179 blocks. The original instead groups after the joins into 537 rows per worker (570 in total) with Batches 1, 657 kB of memory and no temporary files. The cardtip rewrite also sorts on disk (302,536 kB in the leader) but still wins. We did not test the rewrite with a larger `work_mem`, so the link between the spill and the slowdown is read from the plan and not tested.

Data sources: `notes/bench/plans/opt1_s1_original_*.txt`, `notes/bench/plans/opt1_s1_rewrite_*.txt`.

## 4 Technique 2: Covering Indexes

Two indexes were added. `ix_fact_trip_pivot` is on (`pickup_location_key`, `pickup_hour_key`), and `ix_fact_trip_rollup` is on `pickup_date_key` and includes `total_amount`. Table 3 gives the build costs. The queries run are the rewritten ones, now with the indexes present.

**Table 3.** Cost of the optimizations.

| Object | Build time (s) | Rows | Size |
| :-- | --: | --: | --: |
| `ix_fact_trip_pivot` | 24.36 | – | 297 MB |
| `ix_fact_trip_rollup` | 43.30 | – | 1345 MB |
| `VACUUM (ANALYZE) fact_trip` | 1.26 | – | – |
| `fact_trip` with both indexes | – | – | 8662 MB (7021 MB before) |
| `mv_trip_a` | 21.50 | 483,294 | 43 MB |
| `mv_trip_b` | 37.08 | 4,271,606 | 376 MB |
| `mv_trip_c` | 25.38 | 712,160 | 63 MB |
| `mv_trip_d` | 2.22 | 52,036 | 5.0 MB |
| `mv_trip_e` | 1.22 | 96,479 | 8.2 MB |

Data sources: `notes/bench/opt1_index_build.json`, `notes/bench/opt1_mv_build.json`.

**Table 4.** Median time in ms with the indexes present, with the speedup over the original of the same stage in parentheses.

| Report | Level | None | Manhattan, payment 1 | Manhattan, March |
| :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | 7575 (2.01×) | 17365 (1.19×) | 1308 (1.49×) |
| drilldown | borough | 5170 (1.30×) | 3994 (0.94×) | 886 (0.88×) |
| drilldown | hour | 4919 (1.20×) | 4265 (0.99×) | 864 (0.94×) |
| drilldown | zone | 5169 (1.22×) | 3904 (1.17×) | 772 (1.11×) |
| pivot | borough | 1331 (3.04×) | 2108 (1.26×) | 588 (1.02×) |
| pivot | zone | 1330 (2.80×) | 2042 (1.61×) | 506 (1.39×) |
| rate_share | month | 9548 (0.77×) | 6923 (0.70×) | 918 (1.00×) |
| rate_share | year | 9288 (0.75×) | 6923 (0.66×) | 915 (0.97×) |
| rollup | day | 3290 (7.19×) | 6166 (2.53×) | 1284 (1.86×) |
| rollup | month | 3276 (5.86×) | 6119 (2.28×) | 1246 (1.65×) |
| rollup | year | 3284 (4.50×) | 6130 (1.83×) | 1215 (1.39×) |

Data sources: `notes/bench/final_table.md`, `notes/bench/raw/opt1_s2_*-index.csv`.

The pivot index is the clearest case. The plan for pivot by zone uses a Parallel Index Only Scan on `ix_fact_trip_pivot` with Heap Fetches 0 and reads 189,926 buffers (hit=152,140 and read=37,786), against 775,957 for the rewrite (hit=32,485 and read=743,472), and takes 2,493 ms instead of 3,548 ms. Without a filter the pivot medians fall from 2,704 and 2,810 ms to 1,330 and 1,331 ms. Note that the original SQL can use the same index: in the stage 2 plan it also runs an index-only scan, but its time stays at 6,181 ms because the joins before the aggregation dominate.

With the March filter every report runs faster in stage 2, including the original: drilldown by borough drops from 1,737 ms in the baseline to 781 ms for the original SQL with the indexes present, and pivot by borough from 1,607 to 600 ms. The speedup column therefore shows only 0.88 to 1.86 times in the March column, although the index versions are about 1.6 to 3.4 times faster than the stage 1 baseline (the ratio of Table 1 to Table 4 in the March column). The index `ix_fact_trip_rollup` is the only one that starts with the date, which fits this result, but we saved no plan for a filtered query, so the mechanism is not verified.

For full-year queries the rollup index is not chosen. The plan for rollup by day with the index present still shows a Parallel Seq Scan (read=775,696 buffers) and takes 4,069 ms against 4,270 ms for the rewrite. The medians differ by 6.6 percent (3,290 against 3,523 ms), which is inside the stage-to-stage variation measured in Section 7, so we treat the difference as noise. We did not investigate why the planner prefers the sequential scan.

## 5 Technique 3: Summary Tables

### 5.1 What was built

Five materialized views hold pre-aggregated sums and counts (trips, sum and count of the fare, sum of the tip, sum of the total minus the tip and sum of the total). Counts and sums are stored, never averages, so averages and percentages are recomputed exactly.

| View | Grain | Rows | Serves |
| :-- | :-- | --: | :-- |
| `mv_trip_a` | pickup date, location, payment type, vendor, taxi type | 483,294 | rollup, and any report with a date filter that needs no hour or rate code |
| `mv_trip_b` | A plus the pickup hour | 4,271,606 | drilldown by hour and pivot with a date filter |
| `mv_trip_c` | A plus the rate code | 712,160 | rate_share with a date filter |
| `mv_trip_d` | B without the date | 52,036 | drilldown and pivot with no date filter |
| `mv_trip_e` | C at month grain, with the weekend flag | 96,479 | rate_share and cardtip with no date filter |

Table 3 gives their build times and sizes: 495 MB in total, built in 87.4 s. D is built from B and E from C, so they cost only 2.2 s and 1.2 s. The code picks the smallest view that covers the report, level and filters. If no view covers the query (hour and rate code together, which no current report level needs) or a view is missing or not populated, it falls back to the original SQL. The borough filter works through the location join, and the date, payment type, vendor and taxi type filters are part of the grain.

### 5.2 Results

**Table 5.** Median time in ms with the summary tables, with the speedup over the original of the same stage in parentheses.

| Report | Level | None | Manhattan, payment 1 | Manhattan, March |
| :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | 20 (857.02×) | 16 (1438.45×) | 37 (74.95×) |
| drilldown | borough | 15 (495.08×) | 8 (512.10×) | 30 (51.12×) |
| drilldown | hour | 16 (423.30×) | 17 (279.81×) | 186 (8.62×) |
| drilldown | zone | 16 (435.41×) | 8 (621.34×) | 30 (55.63×) |
| pivot | borough | 14 (345.24×) | 9 (338.71×) | 140 (9.93×) |
| pivot | zone | 19 (267.66×) | 9 (398.77×) | 141 (10.59×) |
| rate_share | month | 54 (149.58×) | 19 (265.88×) | 38 (45.08×) |
| rate_share | year | 27 (286.04×) | 13 (374.26×) | 36 (47.48×) |
| rollup | day | 48 (538.90×) | 158 (107.91×) | 37 (62.68×) |
| rollup | month | 51 (410.83×) | 154 (98.69×) | 38 (50.76×) |
| rollup | year | 49 (334.90×) | 152 (83.24×) | 36 (46.74×) |

Data sources: `notes/bench/final_table.md`, `notes/bench/raw/opt1_s3_*-mv.csv`.

Speedups range from 8.62 times (drilldown by hour, March) to 1,438 times (cardtip with card payments). Three things stand out:

- **Every drilldown, pivot, rate_share and cardtip query without a date filter finishes in 54 ms or less.** Drilldown and pivot read `mv_trip_d` (52,036 rows), and rate_share and cardtip read `mv_trip_e` (96,479 rows). Both tables are small enough that the plans are a single sequential scan.
- **The date-filtered queries are the slowest ones.** Drilldown by hour and pivot take 140 to 186 ms in March because a date filter forces them back onto `mv_trip_b` (4.27 million rows), 82 times larger than D. The smaller views cannot serve them: A and C have no hour, and D and E have no date.
- **Rollup is the only report that always reads the daily table.** It groups by date, so it uses `mv_trip_a` (483,294 rows) and takes about 50 ms with no filter. The card-payment filter raises it to about 155 ms.

The plans show the same picture. Rollup by day reads `mv_trip_a` with a Parallel Seq Scan of 161,098 rows per worker and takes 50.0 ms against 33,957 ms for the original in the same stage. Pivot by zone scans `mv_trip_d` and takes 21.5 ms against 6,766 ms. Rate_share by month scans `mv_trip_e` and takes 60.7 ms against 11,771 ms, and cardtip scans `mv_trip_e` and takes 33.3 ms against 17,901 ms. The slowdown that the rewrite alone caused for rate_share (Section 3) is gone, because the query now groups 96,479 rows instead of 44.7 million. These plans are single runs, so their times differ a little from the medians.

Data sources: `schema/summary_tables.sql`, `src/mco1/api/queries/summary.py`, `notes/bench/opt1_mv_build.json`, `notes/bench/plans/opt1_s3_*.txt`.

### 5.3 What it costs

The views are snapshots of `fact_trip`. After new trips are loaded they are stale until `REFRESH MATERIALIZED VIEW` is run, in the order B before D and C before E, because D is built from B and E from C. The code only checks that a view is populated, it does not check that it is fresh, and we did not measure the refresh time.

## 6 Correctness

For each technique we ran every report level with the three filter sets, which is 33 combinations, on the real data. The original and the optimized result were compared with `EXCEPT ALL` in both directions, so duplicate rows count, and then compared as ordered row lists together with the column names and column types.

All 33 of 33 combinations were identical for the rewrite, the index version and the summary-table version, including the amounts the reports round to two decimals. The summary-table proof covers all five views: the 33 combinations read `mv_trip_a` 12 times, `mv_trip_b` 3 times, `mv_trip_c` 2 times, `mv_trip_d` 10 times and `mv_trip_e` 6 times.

Data sources: `notes/bench/proofs/opt1_rewrite_except.txt`, `notes/bench/proofs/opt1_index_except.txt`, `notes/bench/proofs/opt1_mv_except.txt`.

## 7 Discussion

### 7.1 Which technique helps where

**Table 6.** Range of the speedups over all levels and filter sets of a report.

| Report | Rewrite | Index | Summary tables |
| :-- | --: | --: | --: |
| cardtip | 1.15–1.81 | 1.19–2.01 | 74.95–1438.45 |
| drilldown | 0.93–1.25 | 0.88–1.30 | 8.62–621.34 |
| pivot | 1.02–1.71 | 1.02–3.04 | 9.93–398.77 |
| rate_share | 0.59–1.00 | 0.66–1.00 | 45.08–374.26 |
| rollup | 1.07–6.90 | 1.39–7.19 | 46.74–538.90 |

Data sources: `notes/bench/final_table.md`.

- **Summary tables** give the largest speedup for every report, by one to two orders of magnitude over the other two techniques.
- **The rewrite** is worth 4.5 to 6.9 times for rollup and 1.7 times for pivot without a filter. For rate_share it is slower than the original, because its grouped query spills to disk.
- **The indexes** add a further factor for pivot (3.04 and 2.80 times without a filter). For rate_share they are still slower than the original without the March filter.

### 7.2 What each technique costs

| Technique | Storage | Build time | Other cost |
| :-- | --: | --: | :-- |
| Rewrite | none | none | none |
| Two covering indexes | 1,642 MB (297 MB and 1,345 MB) | 67.7 s | maintained on every insert, which we did not measure |
| Five summary tables | 495 MB | 87.4 s | stale after new loads until refreshed (Section 5.3) |

### 7.3 Threats to validity

- **One machine.** All numbers come from one computer, with Postgres in a container under Docker Desktop, five timed runs per query and three filter sets.
- **Noise.** It can be measured, because stage 3 ran the original SQL again on a different day, and its saved plans use sequential scans. Its medians differ from stage 1 by between -19.0 and +12.5 percent over the 33 cells, with a median absolute difference of 8.7 percent. Interleaving removes drift inside a stage but not between stages, which is why each speedup uses the original of its own stage, and why differences below about 10 to 20 percent should not be interpreted.
- **Single-run plans.** Their times differ from the medians (33,957 ms against 24,315 ms for rollup by day).
- **No filtered plans.** We saved no plans for filtered queries.
- **Dataset.** The benchmark ran on 44,697,203 rows, and a fresh setup now loads 44,697,206 because `dim_date` was extended (Section 1).

### 7.4 Future work

None of this has been done: testing `work_mem` for rate_share, storing money as integer cents, partitioning `fact_trip` by month and changing the number of parallel workers.
