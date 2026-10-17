# Query Optimization of the Report Workload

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
| `mv_trip_a` | 26.82 | 483,294 | 43 MB |
| `mv_trip_b` | 29.08 | 4,271,606 | 376 MB |
| `mv_trip_c` | 19.10 | 712,160 | 63 MB |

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

Three materialized views hold pre-aggregated sums and counts (trips, sum and count of the fare, sum of the tip, sum of the total minus the tip, sum of the total). `mv_trip_a` is grouped by pickup date, pickup location, payment type, vendor and taxi type. `mv_trip_b` adds the pickup hour, and `mv_trip_c` adds the rate code to the grain of A. Table 3 gives their sizes and build times: 483,294, 4,271,606 and 712,160 rows, 43, 376 and 63 MB in total 482 MB, built in 75.0 s. The rewritten SQL is run on the view in place of `fact_trip`. Cardtip, rollup and drilldown by borough or zone read A, drilldown by hour and pivot read B, and rate_share reads C. If a query would need both the hour and the rate code, which no current report level does, or if the view is missing or not populated, the code falls back to the original SQL on `fact_trip`. The borough filter works through the location join, and the date, payment type, vendor and taxi type filters are part of the grain.

**Table 5.** Median time in ms with the summary tables, with the speedup over the original of the same stage in parentheses.

| Report | Level | None | Manhattan, payment 1 | Manhattan, March |
| :-- | :-- | --: | --: | --: |
| cardtip | borough_daytype | 202 (75.04×) | 143 (141.72×) | 37 (71.10×) |
| drilldown | borough | 62 (108.10×) | 39 (95.04×) | 29 (49.35×) |
| drilldown | hour | 414 (14.37×) | 318 (13.31×) | 175 (8.43×) |
| drilldown | zone | 62 (103.38×) | 39 (117.23×) | 29 (52.43×) |
| pivot | borough | 282 (15.81×) | 195 (13.41×) | 131 (9.76×) |
| pivot | zone | 286 (15.15×) | 196 (16.95×) | 134 (10.22×) |
| rate_share | month | 797 (9.06×) | 437 (10.58×) | 78 (20.11×) |
| rate_share | year | 577 (11.86×) | 434 (10.03×) | 77 (20.07×) |
| rollup | day | 47 (505.93×) | 150 (103.84×) | 38 (56.80×) |
| rollup | month | 48 (400.09×) | 143 (93.30×) | 39 (46.48×) |
| rollup | year | 47 (309.60×) | 142 (75.31×) | 36 (42.20×) |

Data sources: `notes/bench/final_table.md`, `notes/bench/raw/opt1_s3_*-mv.csv`.

Speedups range from 8.43 times (drilldown by hour, March) to 505.93 times (rollup by day, no filter). In the saved plan, rollup by day reads `mv_trip_a` with a Parallel Seq Scan of 161,098 rows per worker and takes 47 ms, against 31,558 ms for the original in the same stage, and pivot by zone takes 351 ms against 6,083 ms. The rate_share rows of Table 5 were measured before the rate_share summary-table query was changed to group by integer keys first, so they are not re-measured here. A fourth table, `mv_trip_d` (`mv_trip_b` without the date), was added after the benchmark run and has not been benchmarked on the PC. The cost is storage and freshness. The views are snapshots, so they are stale after new trips are loaded until `REFRESH MATERIALIZED VIEW` is run, the code only checks that a view is populated, and we did not measure the refresh time.

Data sources: `schema/summary_tables.sql`, `src/mco1/api/queries/summary.py`, `notes/bench/opt1_mv_build.json`, `notes/bench/plans/opt1_s3_*.txt`.

## 6 Correctness

For each technique we ran every report level with the three filter sets, 33 combinations, on the real data. The original and the optimized result were compared with `EXCEPT ALL` in both directions, so duplicate rows count, and then compared as ordered row lists together with the column names and column types. All 33 of 33 combinations were identical for the rewrite, the index and the summary-table version, including the amounts the reports round to two decimals.

Data sources: `notes/bench/proofs/opt1_rewrite_except.txt`, `notes/bench/proofs/opt1_index_except.txt`, `notes/bench/proofs/opt1_mv_except.txt`.

## 7 Discussion

**Table 6.** Range of the speedups over all levels and filter sets of a report.

| Report | Rewrite | Index | Summary tables |
| :-- | --: | --: | --: |
| cardtip | 1.15–1.81 | 1.19–2.01 | 71.10–141.72 |
| drilldown | 0.93–1.25 | 0.88–1.30 | 8.43–117.23 |
| pivot | 1.02–1.71 | 1.02–3.04 | 9.76–16.95 |
| rate_share | 0.59–1.00 | 0.66–1.00 | 9.06–20.11 |
| rollup | 1.07–6.90 | 1.39–7.19 | 42.20–505.93 |

Data sources: `notes/bench/final_table.md`.

The summary tables give the largest speedup for every report. The two cheaper techniques help unevenly: the rewrite alone is worth 4.5 to 6.9 times for rollup and 1.7 times for pivot without a filter, the indexes add a further factor for pivot (3.04 and 2.80 times without a filter), and for rate_share both are slower than the original without the March filter. The cost side is different for each technique. The two indexes take 1,642 MB (297 MB and 1345 MB) and 67.7 s to build, and they must be maintained on every insert, which we did not measure. The summary tables take 482 MB and 75.0 s to build, and they go stale as described in Section 5.

Several threats limit these results. All numbers come from one machine, with Postgres in a container under Docker Desktop, five timed runs per query and three filter sets. The noise can be measured because stage 3 ran the original SQL again, and its saved plans use sequential scans: its medians differ from stage 1 by between -23.4 and 0.0 percent over the 33 cells, with a median absolute difference of 6.7 percent. Interleaving removes drift inside a stage but not between stages, which is why each speedup uses the original of its own stage, and why differences below about 10 to 20 percent should not be interpreted. The plans are single runs, whose times differ from the medians (31,952 ms against 24,315 ms for rollup by day). We saved no plans for filtered queries.

Future work, none of which has been done: testing `work_mem` for rate_share, storing money as integer cents, partitioning `fact_trip` by month and changing the number of parallel workers.
