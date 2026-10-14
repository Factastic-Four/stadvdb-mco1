import os
from os.path import join
from pathlib import Path
import pandas as pd

path = Path(__file__).resolve().parent.parent.parent

def concat_and_export(data: list[pd.DataFrame], name, rows=12):
    # months from feb to dec
    result = pd.concat(data)

    filename = f"{name}.csv"
    data = path / "data" / "clean" / filename

    print(f"\nExporting {data} data...")
    os.makedirs(data.parent, exist_ok=True)
    result.to_csv(data, index=False)
    print(f"Exporting {data} done")
    
import pandas as pd

def denom_and_export(name):
    filename = f"{name}.csv"
    data = path / "data" / "clean" / filename

    zone_df = pd.read_csv(path / "data" / "taxi_zone_lookup.csv")
    taxi_df = pd.read_csv(data)
    print(f"\nConverting {data} data...")

    pu_zones = zone_df.rename(columns={
        "LocationID": "PULocationID",
        "Borough": "PUBorough",
        "Zone": "PUZone",
        "service_zone": "PUservice_zone",
    })
    do_zones = zone_df.rename(columns={
        "LocationID": "DOLocationID",
        "Borough": "DOBorough",
        "Zone": "DOZone",
        "service_zone": "DOservice_zone",
    })

    denorm_df = (
        taxi_df
        .merge(pu_zones, on="PULocationID", how="inner")
        .merge(do_zones, on="DOLocationID", how="inner")
    )

    dropped = len(taxi_df) - len(denorm_df)
    if dropped:
        print(f"Dropped {dropped:,} rows with no matching zone")

    out_path = path / "loaded" / f"denom_{name}.csv"
    denorm_df.to_csv(out_path, index=False)
    print(f"Exported {len(denorm_df):,} rows to {out_path}\n")

    return denorm_df
    

def clean_yellow(df):
    # rename column for airport_fee
    df.rename(columns={
        'Airport_fee': 'airport_fee',
    }, inplace=True)

    # filter out
    df = df[df["tpep_pickup_datetime"] < df["tpep_dropoff_datetime"]]
    df = df[df['tpep_pickup_datetime'].dt.year == 2025]

    # Drop complementary duplicates
    df.drop_duplicates(subset=['tpep_pickup_datetime', 'tpep_dropoff_datetime'], keep=False, inplace=True)

    # Filter out negatives
    df = df.query('fare_amount > 0 and extra > 0')

    # imputing for type casts
    df['passenger_count'] = df['passenger_count'].fillna(1)
    df['RatecodeID'] = df['RatecodeID'].fillna(99)
    df['store_and_fwd_flag'] = df['store_and_fwd_flag'].fillna('N')

    # typecasting
    df = df.astype({
        'VendorID': 'string',
        'store_and_fwd_flag': 'string',
        'RatecodeID': 'string',
        'passenger_count': 'int64'
    })

    # Create reference set from meter trips
    meter_trips = df[
        (df['payment_type'] != 0) &
        (df['payment_type'].notna()) &
        (df['congestion_surcharge'] >= 0) &
        (df['airport_fee'] >= 0)
    ]

    # Build lookup for congestion_surcharge per (PU, DO) pair
    congestion_lookup = (
        meter_trips.groupby(['PULocationID', 'DOLocationID'])['congestion_surcharge']
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # Build lookup map for airport_fee per PU (DO doesn't affect fee)
    airport_lookup = (
        meter_trips.groupby('PULocationID')['airport_fee']
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # Imputation mask
    flex_mask = (df['payment_type'] == 0) | (df['payment_type'].isna())

    # Impute congestion surcharge
    df.loc[flex_mask & df['congestion_surcharge'].isna(), 'congestion_surcharge'] = (
        df[flex_mask].set_index(['PULocationID', 'DOLocationID']).index.map(congestion_lookup)
    )

    # Impute airport fee
    df.loc[flex_mask & df['airport_fee'].isna(), 'airport_fee'] = (
        df[flex_mask]['PULocationID'].map(airport_lookup)
    )

    # Fill remaining with 0.0
    df['congestion_surcharge'] = df['congestion_surcharge'].fillna(0.0)
    df['airport_fee'] = df['airport_fee'].fillna(0.0)

    # Final drop empty passengers
    df = df.query("passenger_count > 0")

    target_cols = ['fare_amount', 'extra', 'mta_tax', 'tip_amount',
                'tolls_amount', 'improvement_surcharge', 'congestion_surcharge',
                'airport_fee', 'cbd_congestion_fee']

    df['new_total_amount'] = df[target_cols].sum(axis=1)

    # convert payment_type to string
    df["payment_type"] = df["payment_type"].astype("string")

    # map VendorID, RatecodeID, payment_type
    d = {
        "1": "Creative Mobile Technologies, LLC",
        "2": "Curb Mobility, LLC",
        "6": "Myle Technologies Inc",
        "7": "Helix"
    }
    df["VendorID"] = df["VendorID"].replace(d)

    d = {
        "1": "Standard rate",
        "2": "JFK",
        "3": "Newark",
        "4": "Nassau or Westchester",
        "5": "Negotiated fare",
        "6": "Group ride",
        "99": "Null/unknown"
    }
    df["RatecodeID"] = df["RatecodeID"].replace(d)

    d = {
        "0": "Flex Fare trip",
        "1": "Credit card",
        "2": "Cash",
        "3": "No charge",
        "4": "Dispute",
        "5": "Unknown",
        "6": "Voided trip"
    }
    df["payment_type"] = df["payment_type"].replace(d)

    return df

def yellow_taxi(month: int):
    data = f"data/yellow/yellow{month:02}.parquet"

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
    # copy for cleaning
    df_clean = df.copy()

    # drop duplicated datetimes pickup and dropoff
    df_clean = df_clean.drop_duplicates(subset=["lpep_pickup_datetime", "lpep_dropoff_datetime"], keep=False)

    # drop negative total_amount
    df_clean = df_clean[df_clean["total_amount"] > 0]

    # drop ehail garbage column
    df_clean = df_clean.drop(["ehail_fee"], axis=1)

    # drop missing passenger count and 0 count
    df_clean = df_clean[df_clean["passenger_count"].notnull()]
    df_clean = df_clean[df_clean["passenger_count"] > 0]

    # drop invalid pickup and dropoff dates
    df_clean = df_clean[df_clean["lpep_pickup_datetime"] < df_clean["lpep_dropoff_datetime"]]

    # drop rows whos tpep_pickup_datetime is not in the year 2025
    df_clean = df_clean[df_clean['lpep_pickup_datetime'].dt.year == 2025]

    # impute nulls
    df_clean["RatecodeID"] = df_clean["RatecodeID"].fillna(99)
    df_clean["payment_type"] = df_clean["payment_type"].fillna(5)

    # type cast wrong data types
    df_clean["VendorID"] = df_clean["VendorID"].astype("string")
    df_clean["store_and_fwd_flag"] = df_clean["store_and_fwd_flag"].astype("string")
    df_clean["RatecodeID"] = df_clean["RatecodeID"].astype("string")
    df_clean["passenger_count"] = df_clean["passenger_count"].astype("int32")
    df_clean["payment_type"] = df_clean["payment_type"].astype("int32")
    df_clean["trip_type"] = df_clean["trip_type"].astype("string")

    # create reference set from meter trips
    meter_trips = df_clean[
        (df_clean['payment_type'] != 0) &
        (df_clean['payment_type'].notna()) &
        (df_clean['congestion_surcharge'] >= 0)
    ]    

    # build lookup for congestion_surcharge per (PU, DO) pair
    congestion_lookup = (
        meter_trips.groupby(['PULocationID', 'DOLocationID'])['congestion_surcharge']
        .agg(lambda x: x.mode()[0] if not x.empty else 0.0)
        .to_dict()
    )

    # imputation mask
    flex_mask = (df_clean['payment_type'] == 0) | (df_clean['payment_type'].isna())

    # impute congestion surcharge
    df_clean.loc[flex_mask & df_clean['congestion_surcharge'].isna(), 'congestion_surcharge'] = (
        df_clean[flex_mask].set_index(['PULocationID', 'DOLocationID']).index.map(congestion_lookup)
    ).astype("float64")

    # fill remaining with 0.0
    df_clean['congestion_surcharge'] = df_clean['congestion_surcharge'].fillna(0.0)

    # drop missing cbd_congestion_fee
    df_clean = df_clean.dropna(subset=["cbd_congestion_fee"])

    target_cols = ['fare_amount', 'extra', 'mta_tax', 'tip_amount',
                    'tolls_amount', 'improvement_surcharge', 'congestion_surcharge',
                    'cbd_congestion_fee']

    df_clean['new_total_amount'] = df_clean[target_cols].sum(axis=1)

    # convert payment_type to string
    df_clean["payment_type"] = df_clean["payment_type"].astype("string")

    # map VendorID, RatecodeID, payment_type, trip_type values to their string counter parts
    d = {
        "1": "Creative Mobile Technologies, LLC",
        "2": "Curb Mobility, LLC",
        "6": "Myle Technologies Inc"
    }
    df_clean["VendorID"] = df_clean["VendorID"].replace(d)

    d = {
        "1": "Standard rate",
        "2": "JFK",
        "3": "Newark",
        "4": "Nassau or Westchester",
        "5": "Negotiated fare",
        "6": "Group ride",
        "99": "Null/unknown"
    }
    df_clean["RatecodeID"] = df_clean["RatecodeID"].replace(d)

    d = {
        "0": "Flex Fare trip",
        "1": "Credit card",
        "2": "Cash",
        "3": "No charge",
        "4": "Dispute",
        "5": "Unknown",
        "6": "Voided trip"
    }
    df_clean["payment_type"] = df_clean["payment_type"].replace(d)

    d = {
        "1": "Street-hail",
        "2": "Dispatch"
    }
    df_clean["trip_type"] = df_clean["trip_type"].replace(d)

    # imputate trip_type's null values with mode value
    df_clean["trip_type"] = df_clean["trip_type"].fillna(df_clean["trip_type"].mode()[0])

    return df_clean


def green_taxi(month: int):
    filename = f"green{month:02}.parquet"
    data = path / "data/green" / filename

    # read dataframe
    print(f"Extracting: {data}...")
    df = pd.read_parquet(data)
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
