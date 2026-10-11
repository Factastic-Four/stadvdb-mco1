# OLAP Reports

OLAP reports over the `warehouse` star schema (`fact_trip` plus its dimensions). No report is defined yet (see section 6). This file is the contract between the SQL, the API and the frontend. If a report changes, change this file in the same commit.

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
- **Every parameter is optional.** Omitted means no filter, and the default level is the first one listed for the report.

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

Filter values come from `/api/filters/*` (boroughs, zones, vendors, payment types, rate codes).

## 3. API

| Endpoint | Returns |
| :-- | :-- |
| `GET /api/reports` | A list of `{id, title, operation, levels, default_level, filters, available}`. `filters` are the parameters that report accepts. `available` is false for a report that is not implemented yet (real mode only) |
| `GET /api/reports/{id}` | The response shape in section 5 for one report. Per-report columns are in section 6 |

Errors always have the body `{"detail": "<plain message>"}`. No stack traces.

| Status | When |
| :-- | :-- |
| 400 | Unknown `level`, a filter the report does not accept, a date that is not `YYYY-MM-DD`, a non-numeric key, or `date_from` after `date_to` |
| 404 | Unknown report id |
| 501 | The report is registered but has no query yet (`run` is `None`) |
| 503 | The database is unavailable |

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
  "totals": {"trips": 1200}
}
```

`next_level` is `null` at the finest level. `rows` follow the order of `columns`. `totals` is described per report.

## 6. Reports

**No reports are defined yet.** The five first-attempt reports (drill-down, pivot, roll-up, slice, dice) were removed from the code and tests; they stay in git history. The final reports are still to be chosen, and each must show one of the OLAP operations.

What is left is the skeleton and a template:

- `src/mco1/api/queries/_template.py` is a small working report (trips by borough or payment type). Copy it for each new report.
- `REPORTS` in `src/mco1/api/reports.py` is the empty registry, with a commented example entry.
- `src/mco1/api/queries/common.py` has the shared filters, tip % SQL, level check and date checks.
- `tests/test_report_template.py` shows how to test a report: hand numbers from the fixture, bound parameters, bad input. The fixture comments in `tests/fixtures/sample_trips.sql` still hold worked numbers for the old reports and are a good starting point.

### How to add a report

1. Copy `_template.py`, rename it, and write the `LEVELS`, query and async function.
2. Register it in `REPORTS`, and add mock rows in `api/mock_data.py`.
3. Write its tests from hand-worked numbers in the fixture. If a test fails, decide first whether the expected value or the query is wrong.
4. Add a section here for it: id, question, OLAP operation, levels, parameters, columns, order, totals, notes (say that averages skip NULLs).

## 7. Summary

| # | Id | Operation | Measures |
| :-- | :-- | :-- | :-- |
| | | | |

## 8. Safe SQL

User values go to Postgres as bound parameters (`%s`). Level and column names cannot be bound, so each report picks them from a fixed allowlist in code. Anything not on the list is rejected with HTTP 400 before a query runs.
