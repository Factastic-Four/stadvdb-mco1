# Optimization results (median ms, lower is better)

Speedup = the same stage's interleaved original / that version, so drift
between stages does not leak in. The original column is from stage 1.

| report | level | filters | original | rewrite | index | mv | rewrite x | index x | mv x |
| :-- | :-- | :-- | --: | --: | --: | --: | --: | --: | --: |
| cardtip | borough_daytype | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 3113 | 2304 | 1308 | 37 | 1.35 | 1.49 | 74.95 |
| cardtip | borough_daytype | borough=Manhattan;payment_type=1 | 20872 | 18194 | 17365 | 16 | 1.15 | 1.19 | 1438.45 |
| cardtip | borough_daytype | none | 15558 | 8573 | 7575 | 20 | 1.81 | 2.01 | 857.02 |
| drilldown | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1737 | 1862 | 886 | 30 | 0.93 | 0.88 | 51.12 |
| drilldown | borough | borough=Manhattan;payment_type=1 | 4029 | 4279 | 3994 | 8 | 0.94 | 0.94 | 512.10 |
| drilldown | borough | none | 6983 | 5606 | 5170 | 15 | 1.25 | 1.30 | 495.08 |
| drilldown | hour | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1793 | 1824 | 864 | 186 | 0.98 | 0.94 | 8.62 |
| drilldown | hour | borough=Manhattan;payment_type=1 | 4526 | 4529 | 4265 | 17 | 1.00 | 0.99 | 279.81 |
| drilldown | hour | none | 6257 | 5184 | 4919 | 16 | 1.21 | 1.20 | 423.30 |
| drilldown | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1853 | 1752 | 772 | 30 | 1.06 | 1.11 | 55.63 |
| drilldown | zone | borough=Manhattan;payment_type=1 | 4912 | 4232 | 3904 | 8 | 1.16 | 1.17 | 621.34 |
| drilldown | zone | none | 6627 | 5443 | 5169 | 16 | 1.22 | 1.22 | 435.41 |
| pivot | borough | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1607 | 1571 | 588 | 140 | 1.02 | 1.02 | 9.93 |
| pivot | borough | borough=Manhattan;payment_type=1 | 2924 | 2434 | 2108 | 9 | 1.20 | 1.26 | 338.71 |
| pivot | borough | none | 4730 | 2810 | 1331 | 14 | 1.68 | 3.04 | 345.24 |
| pivot | zone | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1697 | 1463 | 506 | 141 | 1.16 | 1.39 | 10.59 |
| pivot | zone | borough=Manhattan;payment_type=1 | 3581 | 2332 | 2042 | 9 | 1.54 | 1.61 | 398.77 |
| pivot | zone | none | 4611 | 2704 | 1330 | 19 | 1.71 | 2.80 | 267.66 |
| rate_share | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1945 | 1948 | 918 | 38 | 1.00 | 1.00 | 45.08 |
| rate_share | month | borough=Manhattan;payment_type=1 | 4892 | 7889 | 6923 | 19 | 0.62 | 0.70 | 265.88 |
| rate_share | month | none | 7541 | 11063 | 9548 | 54 | 0.68 | 0.77 | 149.58 |
| rate_share | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1915 | 1927 | 915 | 36 | 0.99 | 0.97 | 47.48 |
| rate_share | year | borough=Manhattan;payment_type=1 | 4652 | 7892 | 6923 | 13 | 0.59 | 0.66 | 374.26 |
| rate_share | year | none | 7175 | 11288 | 9288 | 27 | 0.64 | 0.75 | 286.04 |
| rollup | day | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 2729 | 1848 | 1284 | 37 | 1.48 | 1.86 | 62.68 |
| rollup | day | borough=Manhattan;payment_type=1 | 16603 | 6712 | 6166 | 158 | 2.47 | 2.53 | 107.91 |
| rollup | day | none | 24315 | 3523 | 3290 | 48 | 6.90 | 7.19 | 538.90 |
| rollup | month | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 2388 | 1813 | 1246 | 38 | 1.32 | 1.65 | 50.76 |
| rollup | month | borough=Manhattan;payment_type=1 | 13971 | 6452 | 6119 | 154 | 2.17 | 2.28 | 98.69 |
| rollup | month | none | 19097 | 3525 | 3276 | 51 | 5.42 | 5.86 | 410.83 |
| rollup | year | borough=Manhattan;date_from=2025-03-01;date_to=2025-03-31 | 1893 | 1777 | 1215 | 36 | 1.07 | 1.39 | 46.74 |
| rollup | year | borough=Manhattan;payment_type=1 | 11477 | 6405 | 6130 | 152 | 1.79 | 1.83 | 83.24 |
| rollup | year | none | 15768 | 3499 | 3284 | 49 | 4.51 | 4.50 | 334.90 |
