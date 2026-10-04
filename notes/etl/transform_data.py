from os.path import join

import pandas as pd

path = r"./test/"


def concat_and_export(data: list[pd.DataFrame], name, rows=12):
    # months from feb to dec
    result = pd.concat(data)

    print(f"\nExporting {name} data...")
    result.to_csv(f"./loaded/{name}.csv", index=False)
    print(f"Exporting {name} done")


def clean_yellow(df):
    # rename column for airport_fee
    df.rename(
        columns={
            "Airport_fee": "airport_fee",
        },
        inplace=True,
    )

    # filter out
    df = df.query(
        "tpep_dropoff_datetime.dt.year == 2025 and fare_amount > 0 and extra >= 0"
    )

    # imputing for type casts
    df["passenger_count"] = df["passenger_count"].fillna(1)
    df["RatecodeID"] = df["RatecodeID"].fillna(99)
    df["store_and_fwd_flag"] = df["store_and_fwd_flag"].fillna("N")

    # typecasting
    df = df.astype(
        {
            "passenger_count": "int64",
            "RatecodeID": "int32",
        }
    )

    # create reference set from meter trips
    meter_trips = df[
        (df["payment_type"] != 0)
        & (df["payment_type"].notna())
        & (df["congestion_surcharge"] >= 0)
        & (df["airport_fee"] >= 0)
    ]

    # build lookup for congestion_surcharge per (PU, DO) pair
    congestion_lookup = (
        meter_trips.groupby(["PULocationID", "DOLocationID"])["congestion_surcharge"]
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # build lookup map for airport_fee per PU (DO doesnt affect fee)
    airport_lookup = (
        meter_trips.groupby("PULocationID")["airport_fee"]
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # imputation mask
    flex_mask = (df["payment_type"] == 0) | (df["payment_type"].isna())

    # impute congestion surcharge
    df.loc[flex_mask & df["congestion_surcharge"].isna(), "congestion_surcharge"] = (
        df[flex_mask]
        .set_index(["PULocationID", "DOLocationID"])
        .index.map(congestion_lookup)
    )

    # impute airport fee
    df.loc[flex_mask & df["airport_fee"].isna(), "airport_fee"] = df[flex_mask][
        "PULocationID"
    ].map(airport_lookup)

    # fill remaining with 0.0
    df["congestion_surcharge"] = df["congestion_surcharge"].fillna(0.0)
    df["airport_fee"] = df["airport_fee"].fillna(0.0)

    # final drop empty passengers
    df = df.query("passenger_count > 0")

    return df


def yellow_taxi(month: int):
    data = f"yellow/yellow{month:02}.parquet"

    # read dataframe
    print(f"Extracting: {data}...")
    df = pd.read_parquet(join(path, data))
    og_shape = df.shape

    # clean yellow
    print(f"Cleaning: {data}...")
    df = clean_yellow(df)

    # summary data
    print(f"Original Rows: {og_shape[0]:,}")
    print(f"New Rows:      {df.shape[0]:,}")

    dropped = og_shape[0] - df.shape[0]
    pct_retained = (df.shape[0] / og_shape[0]) * 100
    print(f"{dropped:,} rows dropped, {pct_retained:.2f}% of data retained\n")

    return df


def clean_green(df):
    # imputation
    df_fixed = df
    df_fixed["RatecodeID"] = df_fixed["RatecodeID"].fillna(99)
    df_fixed["payment_type"] = df_fixed["payment_type"].fillna(5)

    # typecasting
    df_fixed["RatecodeID"] = df_fixed["RatecodeID"].astype("int32")
    df_fixed["passenger_count"] = df_fixed["passenger_count"].astype("Int32")
    df_fixed["payment_type"] = df_fixed["payment_type"].astype("int32")
    df_fixed["trip_type"] = df_fixed["trip_type"].astype("Int32")

    # drop rows
    df_fixed = df_fixed.drop(columns=["ehail_fee"])
    df_fixed = df_fixed[df_fixed["lpep_pickup_datetime"] >= "2025-03-01"]
    df_fixed = df_fixed[df_fixed["passenger_count"].notnull()]
    df_fixed = df_fixed[df_fixed["total_amount"] >= 0]
    df_fixed = df_fixed[df_fixed["passenger_count"] > 0]

    # typecasting
    df_fixed["passenger_count"] = df_fixed["passenger_count"].astype("int32")

    # create reference set from meter trips
    meter_trips = df_fixed[
        (df["payment_type"] != 0)
        & (df["payment_type"].notna())
        & (df["congestion_surcharge"] >= 0)
    ]

    # build lookup for congestion_surcharge per (PU, DO) pair
    congestion_lookup = (
        meter_trips.groupby(["PULocationID", "DOLocationID"])["congestion_surcharge"]
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # imputation mask
    flex_mask = (df_fixed["payment_type"] == 0) | (df["payment_type"].isna())

    # impute congestion surcharge
    df_fixed.loc[
        flex_mask & df_fixed["congestion_surcharge"].isna(), "congestion_surcharge"
    ] = (
        df_fixed[flex_mask]
        .set_index(["PULocationID", "DOLocationID"])
        .index.map(congestion_lookup)
    ).astype("float64")

    # fill remaining with 0.0
    df_fixed["congestion_surcharge"] = df_fixed["congestion_surcharge"].fillna(0.0)

    return df_fixed


def green_taxi(month: int):
    data = f"green/green{month:02}.parquet"

    # read dataframe
    print(f"Extracting: {data}...")
    df = pd.read_parquet(join(path, data))
    og_shape = df.shape

    # clean green
    print(f"Cleaning: {data}...")
    df = clean_green(df)

    # summary data
    print(f"Original Rows: {og_shape[0]:,}")
    print(f"New Rows:      {df.shape[0]:,}")

    dropped = og_shape[0] - df.shape[0]
    pct_retained = (df.shape[0] / og_shape[0]) * 100
    print(f"{dropped:,} rows dropped, {pct_retained:.2f}% of data retained\n")

    return df
