# NYC Taxi Data Profile: Green & Yellow (2025)

This profile documents the changes applied to the 2025 Green and Yellow taxi data during transformation. Each monthly parquet is cleaned on its own, so every lookup and mode below is computed for each month.

---

# 1. Green Taxi

## 1.1 Dropped Rows and Columns

Applied in this order:

|#|Rule|Reason|
|---|---|---|
|1|Drop rows with duplicated (`lpep_pickup_datetime`, `lpep_dropoff_datetime`) pairs (all copies)|Most such rows have an inverse/negative twin, indicating a refund.|
|2|Keep only `total_amount > 0`|Non-positive rows are disputes or no-charge trips, not used in analysis.|
|3|Drop column `ehail_fee`|Garbage column with no non-null values.|
|4|Drop rows with null or 0 `passenger_count`|Not enough information to impute.|
|5|Keep only `lpep_pickup_datetime < lpep_dropoff_datetime`|Invalid time sequence.|
|6|Keep only pickups in the year 2025|Out of scope.|
|7|Drop rows with null `cbd_congestion_fee` (runs after the congestion imputation)|Not enough information to compute it.|

## 1.2 Imputed Nulls

|Column|Fill value|Reason|
|---|---|---|
|`RatecodeID`|`99` (Null/unknown)|The null code marks these as intentionally unknown, so rows are kept instead of dropped.|
|`payment_type`|`5` (Unknown)|Same reason.|
|`trip_type`|Mode of the column (applied after label mapping)|Remaining nulls.|
|`congestion_surcharge`|See 1.4|Fixed by pickup/dropoff pair.|

## 1.3 Type Casting

|Column|Original type|Final type|
|---|---|---|
|`VendorID`|`int32`|`string`|
|`store_and_fwd_flag`|`object`|`string`|
|`RatecodeID`|`float64`|`string` (via nullable `Int64`)|
|`passenger_count`|`float64`|`int32`|
|`payment_type`|`float64`|`string` (via nullable `Int64`)|
|`trip_type`|`float64`|`string` (via nullable `Int64`)|

`VendorID`, `RatecodeID`, `payment_type` and `trip_type` become strings because their values are replaced with descriptive labels. `PULocationID` and `DOLocationID` stay `int32` because they are used for the denormalization join.

## 1.4 Congestion Surcharge Imputation

- Reference set: trips where `payment_type` is not Flex Fare and `congestion_surcharge >= 0`.
- Lookup: mode of `congestion_surcharge` per (`PULocationID`, `DOLocationID`) pair, since these pairs stay consistent across the dataset.
- Applied to Flex Fare trips with a null surcharge.
- Pairs without a match are set to `0.0`.

## 1.5 Label Mappings

`VendorID`

|Key|Value|
|---|---|
|`1`|Creative Mobile Technologies, LLC|
|`2`|Curb Mobility, LLC|
|`6`|Myle Technologies Inc|

`RatecodeID`

|Key|Value|
|---|---|
|`1`|Standard rate|
|`2`|JFK|
|`3`|Newark|
|`4`|Nassau or Westchester|
|`5`|Negotiated fare|
|`6`|Group ride|
|`99`|Null/unknown|

`payment_type`

|Key|Value|
|---|---|
|`0`|Flex Fare trip|
|`1`|Credit card|
|`2`|Cash|
|`3`|No charge|
|`4`|Dispute|
|`5`|Unknown|
|`6`|Voided trip|

`trip_type`

|Key|Value|
|---|---|
|`1`|Street-hail|
|`2`|Dispatch|

`store_and_fwd_flag` is not mapped; values stay `N` / `Y`.

## 1.6 Engineered Column

`new_total_amount` is the row-wise sum of `fare_amount`, `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`, `congestion_surcharge` and `cbd_congestion_fee`. It serves as the baseline total fee, because the data dictionary does not explain how `total_amount` is computed or how `passenger_count` affects it.

---

# 2. Yellow Taxi

Mostly the same as green. Differences: it has `airport_fee` (renamed from `Airport_fee`), and it has no `trip_type`, `ehail_fee` or `cbd_congestion_fee` null drop.

## 2.1 Dropped Rows

Applied in this order:

|#|Rule|Reason|
|---|---|---|
|1|Keep only `tpep_pickup_datetime < tpep_dropoff_datetime`|Invalid date range.|
|2|Keep only pickups in the year 2025|Out-of-scope outliers.|
|3|Drop rows with duplicated (pickup, dropoff) pairs (all copies)|Refund or error-fixing rows that negate a previous row.|
|4|Keep only `fare_amount > 0` and `extra > 0`|Non-positive fares and extra charges are invalid.|
|5|Final step, after imputation: keep only `passenger_count > 0`|Keep only rides with a customer recorded. Must run after imputation or an error is thrown.|

## 2.2 Imputed Nulls

|Column|Fill value|Reason|
|---|---|---|
|`passenger_count`|`1`|Assume a valid passenger; uses the mode to avoid being affected by outliers.|
|`RatecodeID`|`99`|Dedicated null/unknown value for the field.|
|`store_and_fwd_flag`|`N`|Dedicated value for the field.|
|`payment_type`|`0` (Flex Fare trip)|Dedicated value for the field.|
|`congestion_surcharge`|Value for the (`PULocationID`, `DOLocationID`) pair|Fixed by pickup/dropoff location.|
|`airport_fee`|Value for `PULocationID`|Fixed by pickup location.|

Both fees are discrete fixed values determined by location, so imputation matches each trip back to its location fee. Values without a match are set to `0.0`.

## 2.3 Type Casting

|Column|Final type|
|---|---|
|`passenger_count`|`int64`|
|`VendorID`|`string`|
|`store_and_fwd_flag`|`string`|
|`RatecodeID`|`string` (via nullable `Int64`)|
|`payment_type`|`string` (via nullable `Int64`)|

## 2.4 Label Mappings

Label mappings are applied after all numeric operations. Each column is cast to `string` first, then its codes are replaced with descriptive labels. Any code not listed stays as its original string. `store_and_fwd_flag` is not mapped in either dataset (values stay `N` / `Y`).

### `VendorID`

|Key|Value|Green|Yellow|
|---|---|:-:|:-:|
|`1`|Creative Mobile Technologies, LLC|✓|✓|
|`2`|Curb Mobility, LLC|✓|✓|
|`6`|Myle Technologies Inc|✓|✓|
|`7`|Helix||✓|

### `RatecodeID`

Nulls are filled with `99` before mapping. Same mapping for both datasets.

|Key|Value|
|---|---|
|`1`|Standard rate|
|`2`|JFK|
|`3`|Newark|
|`4`|Nassau or Westchester|
|`5`|Negotiated fare|
|`6`|Group ride|
|`99`|Null/unknown|

### `payment_type`

Nulls are filled before mapping: green uses `5` (Unknown), yellow uses `0` (Flex Fare trip). Same mapping for both datasets.

|Key|Value|
|---|---|
|`0`|Flex Fare trip|
|`1`|Credit card|
|`2`|Cash|
|`3`|No charge|
|`4`|Dispute|
|`5`|Unknown|
|`6`|Voided trip|

### `trip_type` (green only)

Yellow has no `trip_type` column. Nulls that remain after mapping are filled with the mode of the column.

|Key|Value|
|---|---|
|`1`|Street-hail|
|`2`|Dispatch|


## 2.5 Engineered Column

`new_total_amount` is the row-wise sum of `fare_amount`, `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`, `congestion_surcharge`, `airport_fee` and `cbd_congestion_fee`. 
- This as done due to computed inconsistencies with the assumed sum from the `total_amount` column. Statistical analysis has shown that while there is a clear difference in the means of both `total_amount` and `new_total_amount`, the lack of significance in this gap is enough to justify the substitution of this new column compared to the old. This however, does not guarantee complete accuracy as all data recorded in the data should be taken as fact despite clear lack of information on the `total_amount` computation.