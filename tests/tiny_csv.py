"""A tiny hand-made Green CSV (20 rows) in the exact shape the loader expects."""

import csv
from pathlib import Path

# TLC order, plus the one extra column the loader must ignore.
COLUMNS = [
    "VendorID",
    "lpep_pickup_datetime",
    "lpep_dropoff_datetime",
    "store_and_fwd_flag",
    "RatecodeID",
    "PULocationID",
    "DOLocationID",
    "passenger_count",
    "trip_distance",
    "fare_amount",
    "extra",
    "mta_tax",
    "tip_amount",
    "tolls_amount",
    "improvement_surcharge",
    "congestion_surcharge",
    "cbd_congestion_fee",
    "total_amount",
    "payment_type",
    "trip_type",
]


def trip(month=1, day=10, **changes) -> dict:
    """One valid card trip, 15 minutes long. Pass column=value to change it."""
    row = {
        "VendorID": 2,
        "lpep_pickup_datetime": f"2025-{month:02d}-{day:02d} 10:00:00",
        "lpep_dropoff_datetime": f"2025-{month:02d}-{day:02d} 10:15:00",
        "store_and_fwd_flag": "N",
        "RatecodeID": 1,
        "PULocationID": 74,
        "DOLocationID": 75,
        "passenger_count": 1,
        "trip_distance": 2.5,
        "fare_amount": 12.5,
        "extra": 1.0,
        "mta_tax": 0.5,
        "tip_amount": 2.0,
        "tolls_amount": 0.0,
        "improvement_surcharge": 1.0,
        "congestion_surcharge": 2.75,
        "cbd_congestion_fee": 0.0,
        "total_amount": 19.75,
        "payment_type": 1,
        "trip_type": 1,
    }
    row.update(changes)
    return row


def special_rows() -> list[dict]:
    """Five awkward but valid trips. They are rows 13 to 17 of the file."""
    return [
        # crosses midnight into 2026-01-01, which dim_date still covers
        trip(
            12,
            31,
            lpep_pickup_datetime="2025-12-31 23:50:00",
            lpep_dropoff_datetime="2026-01-01 00:20:00",
        ),
        trip(2, 11, passenger_count=None),
        # Flex Fare: no fare, distance or fees, but a real total
        trip(
            3,
            12,
            payment_type=0,
            fare_amount=None,
            trip_distance=None,
            extra=None,
            mta_tax=None,
            tip_amount=None,
            tolls_amount=None,
            improvement_surcharge=None,
            congestion_surcharge=None,
            cbd_congestion_fee=None,
            total_amount=21.0,
        ),
        trip(4, 13, PULocationID=-1, DOLocationID=264),
        trip(5, 14, passenger_count="2.00", trip_type=2),
    ]


def soft_violation_rows() -> list[dict]:
    """Rows 18 to 20 when we want warnings: they still load."""
    return [
        trip(6, 15, lpep_dropoff_datetime="2025-06-15 09:00:00"),  # before pickup
        trip(7, 16, lpep_dropoff_datetime="2025-07-16 10:00:00"),  # zero duration
        trip(8, 17, fare_amount=-3.0),
    ]


def clean_extra_rows() -> list[dict]:
    return [trip(6, 15), trip(7, 16), trip(8, 17)]


def tiny_rows(soft_violations: bool = True) -> list[dict]:
    months = [trip(month, 1) for month in range(1, 13)]
    extra = soft_violation_rows() if soft_violations else clean_extra_rows()
    return months + special_rows() + extra


def write_csv(path: Path, rows: list[dict], drop_columns=(), extra_columns=()) -> Path:
    columns = [c for c in COLUMNS if c not in drop_columns] + list(extra_columns)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)  # None is written as an empty field
    return path


YELLOW_RENAMES = {
    "lpep_pickup_datetime": "tpep_pickup_datetime",
    "lpep_dropoff_datetime": "tpep_dropoff_datetime",
}
AIRPORT_FEE = 1.75


def write_yellow(path: Path, rows: list[dict], **changes) -> Path:
    """The green rows in yellow's shape: tpep names, airport_fee, no trip_type.

    Pass column=value to change that column in every row.
    """
    yellow = []
    for row in rows:
        row = {YELLOW_RENAMES.get(k, k): v for k, v in row.items()}
        row.pop("trip_type")
        row["airport_fee"] = AIRPORT_FEE
        row.update(changes)
        yellow.append(row)
    with path.open("w", newline="") as file:
        writer = csv.DictWriter(file, list(yellow[0]))
        writer.writeheader()
        writer.writerows(yellow)
    return path
