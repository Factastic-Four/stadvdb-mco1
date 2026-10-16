# ETL Pipeline

In order to generate meaningful analysis, the data must be cleaned first from the normalization of the green and yellow taxi parquets. The pipeline for each parquets in the green and yellow taxi, the pipeline cleans them one by one, before concatenating them into 2 CSV file files, one for each color, for denormalization.

![ETL Pipeline](./img/ETL_Pipeline.png)

## Extracting the Dataset
In order to get the necessary data, the extractor downloads all the parquets of the green and yellow taxis in 2025 using its `GET` API call. This is also done for the extract zone, having its own CSV file file, for denormalizing the parquets.

## Transforming the Dataset

The dataset is split into two colors: the Green and Yellow taxis. Each dataset, while almost similar, have different enums in some of the columns they share, and other columns being not present in another dataset. The discussion will be split into these two datasets.

### Green Taxi

**1. Dropping Rows and Columns**

The pipeline first drops rows that have duplicated (`lpep_pickup_datetime`, `lpep_dropoff_datetime`) pairs. This was due to most of its rows having an inverse/negative version of the other rows, indicating that these rows are refunded. Other non-positive rows are also dropped due it being a dispute or having no charge at all which would not be used in the analysis. Additionally, rows with null or 0 passengers are dropped due to not having enough information to imputate this. Rows with `cbd_congestion_fee` having null value are also dropped, as there is not enough information on how to compute for this. Rows with `lpep_dropoff_datetime` being behind `lpep_pickup_datetime` are dropped due to this being an invalid sequence of time. Rows with `lpep_pickup_datetime` being before the year 2025 are dropped because these are out of scope. The `ehail_fee` column was drop due to it being a garbage column with no non-nulls in it.

**2. Imputing Nulls**

The pipeline then imputate nulls in the `RatecodeID` and `payment_type` columns with their respective null codes. This was done instead of dropping these nulls because the null codes indicate that these nulls are intentionally marked as unknown.

**3. Type Casting wrong Data Types**

The pipeline corrected some of the columns' data types:
| Column Name | Old Data Type | New Data Type |
| :--- | :--- | :--- |
| `VendorID` | `int32` | `string` |
| `store_and_fwd_flag` | `object` | `string` |
| `RatecodeID` | `float64` | `Int64` -> `string` |
| `passenger_count` | `float64` | `int32` |
| `payment_type` | `float64` | `Int32` -> `string` |
| `trip_type` | `float64` | `Int64` -> `string` |

The reason why `VendorID` and `store_and_fwd_flag` columns are casted into `string` is because these columns' values will be imputated into their actual values, which are strings. The same reason goes for the `RatecodeID`, `payment_type` and `trip_type` column, but is casted first into `Int32` to prevent decimal places to occur that would prevent it from being mapped properly. After that, they will be casted into `string`. `PULocationID` and `DOLocationID` are left alone as `int32` because these IDs will be used for the denormalization later on instead.

**4. Mapping Values of Columns**

For the `congestion_surcharge` column, the pipeline first gathers a reference set from those rows that does not have a 0 or a null. The pipeline then maps each (`PULocationID`. `DOLocationID`) pair with its respective `congestion_surcharge`, as these pairs remain consistent throughout the dataset. Any rows that were unable to be mapped with this ordered pair are imputed as 0 instead.

The columns `VendorID`, `store_and_fwd_flag`, `RatecodeID` and `trip_type` are mapped to their respective values:

`VendorID`
| Key | Value |
| :--- | :--- |
| `1` | Creative Mobile Technologies, LLC |
| `2` | Curb Mobility, LLC |
| `6` | Myle Technologies Inc |

`RatecodeID`
| Key | Value |
| :--- | :--- |
| `1` | Standard rate |
| `2` | JFK |
| `3` | Newark |
| `4` | Nassau or Westchester |
| `5` | Negotiated fare |
| `6` | Group ride |
| `99` | Null/unknown |

`payment_type`
| Key | Value |
| :--- | :--- |
| `0` | Flex Fare trip |
| `1` | Credit card |
| `2` | Cash |
| `3` | No charge |
| `4` | Dispute |
| `5` | Unknown |
| `6` | Voided trip |

`trip_type`
| Key | Value |
| :--- | :--- |
| `1` | Street-hail |
| `2` | Dispatch |

For the `trip_type` column, there were still some null values, so these were imputated with the mode of the column instead.

**5. Feature Engineering new Columns**

Due to the Data Dictionary of the Green Taxi Parquets not having enough information on how the `total_amount` column is computed and how the `passenger_count` affect its computation, `new_total_amount` was computed from the columns `fare_amount`, `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`, `congestion_surcharge` and `cbd_congestion_fee` to serve as the baseline total fee of the transaction.

### Yellow Taxi

The steps of the pipeline for this dataset are mostly the same as Green Taxi, so it will be discussed briefly except for those that are new.

**1. Dropping Rows**

Outliers row that are not within year 2025 or invalid date ranges are dropped from the dataset. Non-positive fares and negative extra charges are also dropped as these are invalid. Rows that represent refund or error fixing transactions. I.e. rows that negate its previous input row values are also dropped. 

The pipeline also filter rows to contain only rides where there is a customer recorded. Due to the ordering of cleaning operations, this must be done AFTER the final imputation or else an error os thrown.

**2. Imputing Nulls**

- `passenger_count` -> replace null with 1; assume there is valid passenger / mode value
- `RatecodeID` -> use dedicated value for field: 99
- `store_and_fwd_flag` -> use dedicated value for field: N
- `payment_type` -> use dedicated value for field: 5

Some values already have a dedicated null field, for passenger_count we always assume that a passenger exists so we use to mode for passenger count to avoid being affected by outliers


- `congestion_surcharge` -> set it to corresponding value based on PU-DO pair
- `airport_fee` -> set it to corresponding value based on PU

Both columns are discrete fixed values determined by the Pickup or Dropoff locations. Imputation would be simply matching the values back to its corresponding location fee. For values without pairs, we impute using the Mode 0.0

**3. Type Casting**

- `VendorID` -> string
- `store_and_fwd_flag` -> string
- `RatecodeID` -> Int64 -> string
- `payment_type` -> Int64 -> string
- `passenger_count` -> int64

Currently these values are stored as float64 datatypes despite being discrete identifier data. These keeps the display format of the data consistent with the other values.

**4. Mapping Values of Columns**

`congestion_surcharge`

f((`PULocationID`, `DOLocationID`)) -> `congestion_surcharge`

`airport_fee`

f(`PULocationID`) -> `airport_fee`


`VendorID`
| Key | Value |
| :--- | :--- |
| `1` | Creative Mobile Technologies, LLC |
| `2` | Curb Mobility, LLC |
| `6` | Myle Technologies Inc |
| `7` | Helix |

`RatecodeID`
| Key | Value |
| :--- | :--- |
| `1` | Standard rate |
| `2` | JFK |
| `3` | Newark |
| `4` | Nassau or Westchester |
| `5` | Negotiated fare |
| `6` | Group ride |
| `99` | Null/unknown |

`payment_type`
| Key | Value |
| :--- | :--- |
| `0` | Flex Fare trip |
| `1` | Credit card |
| `2` | Cash |
| `3` | No charge |
| `4` | Dispute |
| `5` | Unknown |
| `6` | Voided trip |

**5. Feature Engineering**

`new_total_amount` was computed from the columns `fare_amount`, `extra`, `mta_tax`, `tip_amount`, `tolls_amount`, `improvement_surcharge`, `congestion_surcharge`, `airport_fee` and `cbd_congestion_fee` to serve as the baseline total fee of the transaction.

## Loading the Dataset
The transformation pipeline is ran for each parquet of a color of a taxi. After all parquets of a color of a taxi ran through the transformation, they are all concatenated into one CSV file, which is then denormalized with the Taxi Zone Lookup CSV file. Each column of the lookup table are renamed for both pickup and dropoff locations in order to inner join them into their respective taxi color. Rows are dropped if there are pickup or dropoff zones that are not found in the lookup table. Finally, this is then loaded to the data warehouse for querying.