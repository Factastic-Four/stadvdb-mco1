# Optimization results (median ms, lower is better)

Speedup = the same stage's interleaved original / that version, so drift
between stages does not leak in. The original column is from stage 1.

The rate_share rows of the mv column were measured before the summary-table
query for rate_share was changed to group by integer keys first
(`build_rateshare_summary`), so they are not re-measured.

| report | level | filters | original | rewrite | index | mv | rewrite x | index x | mv x |
| :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | --: |
| cardtip | borough_daytype | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 3113 | 2304 | 1308 | 37 | 1.35 | 1.49 | 71.10 |
| cardtip | borough_daytype | borough=Manhattan;payment_type=1 | 20872 | 18194 | 17365 | 143 | 1.15 | 1.19 | 141.72 |
| cardtip | borough_daytype | none | 15558 | 8573 | 7575 | 202 | 1.81 | 2.01 | 75.04 |
| drilldown | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1737 | 1862 | 886 | 29 | 0.93 | 0.88 | 49.35 |
| drilldown | borough | borough=Manhattan;payment_type=1 | 4029 | 4279 | 3994 | 39 | 0.94 | 0.94 | 95.04 |
| drilldown | borough | none | 6983 | 5606 | 5170 | 62 | 1.25 | 1.30 | 108.10 |
| drilldown | hour | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1793 | 1824 | 864 | 175 | 0.98 | 0.94 | 8.43 |
| drilldown | hour | borough=Manhattan;payment_type=1 | 4526 | 4529 | 4265 | 318 | 1.00 | 0.99 | 13.31 |
| drilldown | hour | none | 6257 | 5184 | 4919 | 414 | 1.21 | 1.20 | 14.37 |
| drilldown | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1853 | 1752 | 772 | 29 | 1.06 | 1.11 | 52.43 |
| drilldown | zone | borough=Manhattan;payment_type=1 | 4912 | 4232 | 3904 | 39 | 1.16 | 1.17 | 117.23 |
| drilldown | zone | none | 6627 | 5443 | 5169 | 62 | 1.22 | 1.22 | 103.38 |
| pivot | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1607 | 1571 | 588 | 131 | 1.02 | 1.02 | 9.76 |
| pivot | borough | borough=Manhattan;payment_type=1 | 2924 | 2434 | 2108 | 195 | 1.20 | 1.26 | 13.41 |
| pivot | borough | none | 4730 | 2810 | 1331 | 282 | 1.68 | 3.04 | 15.81 |
| pivot | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1697 | 1463 | 506 | 134 | 1.16 | 1.39 | 10.22 |
| pivot | zone | borough=Manhattan;payment_type=1 | 3581 | 2332 | 2042 | 196 | 1.54 | 1.61 | 16.95 |
| pivot | zone | none | 4611 | 2704 | 1330 | 286 | 1.71 | 2.80 | 15.15 |
| rate_share | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1945 | 1948 | 918 | 78 | 1.00 | 1.00 | 20.11 |
| rate_share | month | borough=Manhattan;payment_type=1 | 4892 | 7889 | 6923 | 437 | 0.62 | 0.70 | 10.58 |
| rate_share | month | none | 7541 | 11063 | 9548 | 797 | 0.68 | 0.77 | 9.06 |
| rate_share | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1915 | 1927 | 915 | 77 | 0.99 | 0.97 | 20.07 |
| rate_share | year | borough=Manhattan;payment_type=1 | 4652 | 7892 | 6923 | 434 | 0.59 | 0.66 | 10.03 |
| rate_share | year | none | 7175 | 11288 | 9288 | 577 | 0.64 | 0.75 | 11.86 |
| rollup | day | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 2729 | 1848 | 1284 | 38 | 1.48 | 1.86 | 56.80 |
| rollup | day | borough=Manhattan;payment_type=1 | 16603 | 6712 | 6166 | 150 | 2.47 | 2.53 | 103.84 |
| rollup | day | none | 24315 | 3523 | 3290 | 47 | 6.90 | 7.19 | 505.93 |
| rollup | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 2388 | 1813 | 1246 | 39 | 1.32 | 1.65 | 46.48 |
| rollup | month | borough=Manhattan;payment_type=1 | 13971 | 6452 | 6119 | 143 | 2.17 | 2.28 | 93.30 |
| rollup | month | none | 19097 | 3525 | 3276 | 48 | 5.42 | 5.86 | 400.09 |
| rollup | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1893 | 1777 | 1215 | 36 | 1.07 | 1.39 | 42.20 |
| rollup | year | borough=Manhattan;payment_type=1 | 11477 | 6405 | 6130 | 142 | 1.79 | 1.83 | 75.31 |
| rollup | year | none | 15768 | 3499 | 3284 | 47 | 4.51 | 4.50 | 309.60 |
