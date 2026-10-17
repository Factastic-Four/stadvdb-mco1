# OLAP Reports

OLAP reports over the `warehouse` star schema (`fact_trip` plus its dimensions). Reports are listed in section 7; each has its own subsection in section 6. This file is the contract between the SQL, the API and the frontend. If a report changes, change this file in the same commit.

## 1. Conventions

These apply to every report.

- **Revenue is `SUM(total_amount)`**, never `fare_amount`. Flex trips have a NULL fare, so a fare-based sum would leave them out.
- **Revenue means `total_amount`**: the gross amount charged (fare + tips + taxes + fees).
- **Two totals are stored.** `total_amount` is the amount as charged in the TLC file. `new_total_amount` is the sum rebuilt by the E and T cleaning from the fee columns that exist (it adds the imputed surcharges and fees), and it is NULL if a file had no such column. Over the real 2025 data they differ on 10.5% of green and 33.5% of yellow trips, with `new_total_amount` higher by 0.8% (green) and 3.45% (yellow) overall. Reports use `total_amount` unless a report's section says otherwise, and a report that uses `new_total_amount` must say so in its description.
- **Averages skip NULLs.** `AVG()` ignores NULL values, so a trip with no fare or no valid tip % does not count in that average. It still counts in `trips`.
- **Tip %** is `100 * SUM(tip_amount) / SUM(total_amount - tip_amount)` per group, which is the tip as a share of the pre-tip total. It is a ratio of sums, not an average of per-trip percentages. If the denominator is 0 or NULL the value is NULL, not an error.
- **Tip % and cash or Flex trips.** Cash and Flex trips have tip 0 in the data, and their amounts are included in the denominator. This pulls the overall tip % down. For a real tip rate, filter `payment_type` to credit card.
- **`trips`** is `COUNT(*)` of fact rows in the group.
- **Pickup side only.** Date, hour and location filters and groupings use the `pickup_*` keys. Dropoff keys are not used by these reports.
- **Missing codes** appear as their own `Not recorded` group (key `-1`). They are not hidden. A trip in an unknown zone shows up under borough `Not recorded`.
- **Rows with no data are not returned.** A borough with no matching trips has no row.
- **Every parameter is optional.** Omitted means no filter, and the default level is the report's `default_level` (the first one listed unless its section says otherwise).

## 2. Parameters

Every parameter is optional and is sent as a query-string value. `GET /api/reports` lists, for each report, the `levels` and `filters` it accepts.

| Parameter | Type | Meaning | Default | Accepted by |
| :-- | :-- | :-- | :-- | :-- |
| `level` | string | Granularity of the grouping. The allowed values depend on the report (section 6) | first level of the report | all |
| `date_from` | date (`YYYY-MM-DD`) | First pickup date, inclusive | start of data | all |
| `date_to` | date (`YYYY-MM-DD`) | Last pickup date, inclusive | end of data | all |
| `borough` | string | Exact `dim_location.borough` | all | all |
| `zone` | integer | `location_key` of the pickup zone | all | depends on the report |
| `payment_type` | integer | `payment_type_key` | all | all |
| `vendor` | integer | `vendor_key` | all | all |
| `rate_code` | integer | `rate_code_key` | all | depends on the report |
| `version` | `original`, `rewrite`, `index` or `mv` | Which query version runs. It only affects this request: the server default (`MCO1_QUERY_VERSION`, `mv` unless set otherwise) is not changed, so concurrent requests do not affect each other. `mv` falls back to `original` when no summary table covers the request or a table is missing. An empty value is the same as leaving it out | the server default | all |
| `taxi_type` | integer or `all` | `taxi_type_key` (1 Yellow, 2 Green, -1 Not recorded). `all` is the same as leaving it out: no taxi type clause is added | `all` | all |

Filter values come from `/api/filters/*` (boroughs, zones, vendors, payment types, rate codes, taxi types). `GET /api/filters/taxi-types` returns `[{id, label}]` from `dim_taxi_type`; the web app adds the `all` choice itself. `taxi_type` is a bound parameter (`f.taxi_type_key = %(taxi_type)s`), never concatenated into the SQL.

## 3. API

| Endpoint | Returns |
| :-- | :-- |
| `GET /api/reports` | A list of `{id, title, operation, levels, default_level, filters, available}`. `filters` are the parameters that report accepts. `available` is false for a report that is not implemented yet (real mode only) |
| `GET /api/reports/{id}` | The response shape in section 5 for one report. Per-report columns are in section 6 |
| `GET /api/reports/{id}/sql` | `{report, level, version, requested_version, sql, parameters}`: the SQL the report runs for the same parameters (and the same `version`; the database is only asked which summary tables exist), with `%(name)s` placeholders, and the values bound to them. It takes the same parameters and gives the same 400 and 404 errors as the report, and never reads trip data. The web app shows it in its SQL panel |

Errors always have the body `{"detail": "<plain message>"}`. No stack traces.

| Status | When |
| :-- | :-- |
| 400 | Unknown `level`, an unknown `version` (`Unknown version 'x'. Choose one of: original, rewrite, index, mv`), a filter the report does not accept, a date that is not `YYYY-MM-DD`, a non-numeric key, or `date_from` after `date_to` |
| 404 | Unknown report id |
| 501 | The report is registered but has no query yet (`run` is `None`), or, for `/sql`, no `build` function |
| 503 | The database is unavailable |
| 504 | The query ran past the statement timeout (`DATABASE_STATEMENT_TIMEOUT_MILLISECONDS`): `The query took longer than N seconds.` |

Requests are checked before any query runs, so a bad request gets the same 400 in mock mode and in real mode. A filter value that matches nothing is not an error: it returns `rows: []`.

**Mock mode.** With `MCO1_MOCK=1` in `.env`, every report returns fixed fake rows in the real response shape (the numbers of the hand-made sample), and nothing is read from the database. The frontend can build against it.

Floats: money and percentages are JSON numbers, rounded to 2 decimals. NULL is `null`.

## 4. Hierarchies

| Dimension | Levels, coarse to fine | Tables |
| :-- | :-- | :-- |
| Place | borough, then zone | `dim_location` |
| Time | year, then month, then day, then hour | `dim_date`, `dim_hour` |

Drilling down means moving to the next finer level and adding the clicked value as a filter. For example, clicking Manhattan at level `borough` sends `level=zone&borough=Manhattan`.

## 5. Response shape

```json
{
  "report": "example",
  "level": "borough",
  "next_level": "payment_type",
  "columns": ["label", "trips"],
  "rows": [["Manhattan", 1200]],
  "totals": {"trips": 1200},
  "query_ms": 412.7,
  "version": "mv",
  "requested_version": "mv"
}
```

`next_level` is `null` at the finest level. `rows` follow the order of `columns`. `totals` is described per report. `query_ms` is the server-side time to run the SQL and fetch the rows, in milliseconds with one decimal (it does not include waiting for a pooled connection or building the response). It is `0` in mock mode. `version` is the query version that really ran and `requested_version` is the one asked for (the request's `version`, or the server default). They differ when `mv` fell back to `original`, and a report with no faster variants always runs `original`. In mock mode both are the requested version.

## 6. Reports

Five reports, each showing one OLAP operation (table in section 7). All five are built. `src/mco1/api/queries/_template.py` stays as a small working example to copy for the next ones.

- `REPORTS` in `src/mco1/api/reports.py` is the registry. Mock rows are in `api/mock_data.py`.
- `src/mco1/api/queries/common.py` has the shared filters, tip % SQL, level check and date checks.
- `tests/test_report_*.py` test each report with hand-worked numbers from `tests/fixtures/sample_trips.sql`.

### 6.1 `drilldown`: trips, average fare and tip % by place (Drill-down)

- **Question:** where do trips happen, what do they cost, and how well do riders tip, at each place level?
- **Levels:** `borough` (default), then `zone`. `next_level` follows that order, and `zone` has none. Drill down by adding the clicked value as a filter: `level=zone&borough=Manhattan`. Hour belongs to the time hierarchy, so it is not a level here (the `pivot` report shows trips by hour).
- **Parameters:** all shared parameters (section 2).
- **Columns:** `label`, `trips`, `avg_fare`, `tip_pct`. `label` is the borough name, or the zone name. At level `zone` there is an extra `location_key` column right after `label`: the TLC LocationID of the zone (`-1` for `Not recorded`). Zone names are not unique (for example Corona is 56 and 57), so use `location_key` to identify a zone.
- **Order:** most trips first, then label.
- **Totals:** `{"trips": <sum of trips>}`.
- **Notes:** `avg_fare` is `AVG(fare_amount)`, which skips NULL fares (Flex trips), so those trips count in `trips` but not in the average. `tip_pct` is the section 1 formula and is pulled down by cash and Flex trips unless `payment_type` is filtered. Revenue is not shown here.

### 6.2 `pivot`: trips by pickup zone and hour (Pivot)

- **Question:** which zones are busy at which hours?
- **Levels:** `borough` (default) and `zone`. At `borough`, `next_level` is `zone`.
- **Parameters:** all shared parameters (section 2).
- **Columns:** `label`, then at level `zone` only `location_key` (the TLC LocationID, `-1` for `Not recorded`), then `h00` to `h23` (trips picked up in that hour, each `COUNT(*) FILTER (WHERE pickup_hour_key = N)`), `total`. An hour with no trips is 0, not missing. Level `borough` has no `location_key`.
- **Order:** highest `total` first, then label.
- **Totals:** the sum of each column: `{"h00": ..., "h23": ..., "total": ...}`.
- **Notes:** counts only, so NULL fares and tips do not matter. A zone or borough with no matching trips has no row.

### 6.3 `rollup`: revenue and trips by year, month and day (Roll-up)

- **Question:** how much revenue and how many trips per period, with subtotals at each coarser period?
- **Levels:** `year`, `month` (default) and `day`, coarse to fine. `next_level` follows that order, and is `null` at `day`. Each level is `GROUP BY ROLLUP` over the columns down to that level (`d.year`, `d.month`, `d.day` from `dim_date`).
- **Parameters:** all shared parameters (section 2).
- **Columns:** `row_type`, `label`, `trips`, `revenue` (`SUM(total_amount)`).
- **`row_type`**, from `GROUPING()` over the rolled-up columns, and **`label`**:

| Level | `row_type` values, detail first | `label` |
| :-- | :-- | :-- |
| `year` | `year`, `grand_total` | `2025`, `All years` |
| `month` | `month`, `year_total`, `grand_total` | `2025-01`, `2025`, `All years` |
| `day` | `day`, `month_total`, `year_total`, `grand_total` | `2025-01-15`, `2025-01`, `2025`, `All years` |

- **Order:** by year, month, day, so each subtotal follows its detail rows and the grand total is last.
- **Totals:** `{"trips": ..., "revenue": ...}` from the grand total row, or zeros when there are no rows.
- **Notes:** revenue uses `total_amount` (section 1). The grand total differs from the year total only when the data spans several years. A filter that matches nothing returns no rows, not even a grand total.

### 6.4 `cardtip`: card tipping by borough and weekday/weekend (Slice, dice, CUBE)

- **Question:** how well do card riders tip in each borough, on weekdays against weekends, with the subtotals?
- **Slice:** credit-card trips only (`dim_payment_type.payment_type_name = 'Credit card'`, bound as a parameter). Cash tips are not recorded, so only card trips give a real tip %.
- **Dice:** optional `date_from`, `date_to`, `borough` and `taxi_type`. No other filter is accepted (400).
- **Level:** one, `borough_daytype`. `next_level` is `null`.
- **Grouping:** `CUBE (borough, is_weekend)` over a CTE `card_trips` that holds the card-only slice (joins `dim_location` for the borough, `dim_date` for `is_weekend`, `dim_payment_type`). A NULL borough becomes `Not recorded`.
- **Columns:** `row_type`, `borough`, `day_type`, `trips`, `tips` (`SUM(tip_amount)`), `tip_pct`.
- **`row_type`**, from `GROUPING(borough, is_weekend)`:

| `GROUPING` | `row_type` | `borough` | `day_type` |
| :-- | :-- | :-- | :-- |
| 0 | `borough_daytype` | the borough | `Weekday` or `Weekend` |
| 1 | `borough_total` | the borough | `All days` |
| 2 | `daytype_total` | `All boroughs` | `Weekday` or `Weekend` |
| 3 | `grand_total` | `All boroughs` | `All days` |

- **Order:** by borough name (its detail rows, then its `borough_total`), then the `All boroughs` rows. `Weekday` before `Weekend`.
- **Totals:** `{"trips": <trips of the grand_total row>}`, or 0 when there are no rows.
- **Notes:** `tip_pct` is the section 1 formula. A combination with no trips (for example Brooklyn on weekends) has no row. A filter that matches nothing returns no rows, not even a grand total.

### 6.5 `rate_share`: rate code share and average fare by borough and month (Dice, window function)

- **Question:** within each borough and period, what share of trips uses each rate code, and what is the average fare?
- **Dice:** optional `date_from`, `date_to`, `borough`, `payment_type`, `vendor` and `taxi_type`. `rate_code` and `zone` are rejected (400), because filtering the rate code would make every share 100%.
- **Levels:** `year` and `month` (default), coarse to fine. `next_level` is `null` at `month`; at `year` it is `month`.
- **Columns:** `borough`, `period` (`2025` or `2025-01`), `rate_code` (name), `trips`, `share`, `avg_fare`.
- **Share:** `100 * COUNT(*) / SUM(COUNT(*)) OVER (PARTITION BY borough, year, month)` (borough and year at the `year` level), rounded to 2 decimals. It is the rate code's trips over all trips in the same borough and period after the filters, so the shares of one borough and period add up to 100 (give or take rounding).
- **Order:** borough, period, most trips first, then rate code name.
- **Totals:** `{"trips": <sum of trips>}`.
- **Notes:** `avg_fare` is `AVG(fare_amount)`, which skips NULL fares (Flex trips); those trips still count in `trips` and in the share. Rate code `Not recorded` appears as its own group.

### How to add a report

1. Copy `_template.py`, rename it, and write the `LEVELS`, query and async function.
2. Register it in `REPORTS`, and add mock rows in `api/mock_data.py`.
3. Write its tests from hand-worked numbers in the fixture. If a test fails, decide first whether the expected value or the query is wrong.
4. Add a section here for it: id, question, OLAP operation, levels, parameters, columns, order, totals, notes (say that averages skip NULLs).

## 7. Summary

| # | Id | Title | OLAP operation | Measures | Status |
| :-- | :-- | :-- | :-- | :-- | :-- |
| 1 | `drilldown` | Fare and tip by place (borough, zone) | Drill-down | avg fare, tip %, trips | built |
| 2 | `pivot` | Trips by pickup zone and hour (24 hour columns, `COUNT(*) FILTER`) | Pivot | trips | built |
| 3 | `rollup` | Revenue and trips by year, month, day (`ROLLUP` + `GROUPING()`) | Roll-up | revenue, trips | built |
| 4 | `cardtip` | Card tipping by borough and weekday/weekend (credit-card slice, borough and date dice, `CUBE(borough, is_weekend)` + `GROUPING()`, one CTE) | Slice, dice, CUBE | trips, tips, tip % | built |
| 5 | `rate_share` | Rate code share and avg fare by borough and month (`SUM(COUNT(*)) OVER (PARTITION BY borough, year, month)`) | Dice, window function | share %, avg fare, trips | built |

An optional sixth report, airport trips (slice on the airport rate code or service zone), is only built if asked for.

## 8. Safe SQL

User values go to Postgres as bound parameters (`%s`). Level and column names cannot be bound, so each report picks them from a fixed allowlist in code. Anything not on the list is rejected with HTTP 400 before a query runs.
