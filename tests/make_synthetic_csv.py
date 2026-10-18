"""Make a big fake Green CSV for load-volume tests (random but valid).

    uv run python tests/make_synthetic_csv.py --rows 530000 --out data/synthetic

The shape matches the cleaned CSV: TLC column names, an empty field is NULL, one
extra column (store_and_fwd_flag) that the loader must ignore. A few rows break the
soft rules on purpose (dropoff before pickup, zero duration, odd amounts).
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from mco1.etl.fact import SYNTHETIC_SUFFIX

DEFAULT_ROWS = 530_000
SECONDS_IN_2025 = 365 * 24 * 3600
VENDORS = [1, 2, 6]
RATE_CODES = [1, 2, 3, 4, 5, 6, -1]
RATE_WEIGHTS = [0.90, 0.02, 0.01, 0.01, 0.03, 0.01, 0.02]
PAYMENT_TYPES = [0, 1, 2, 3, 4, 5, 6, -1]
PAYMENT_WEIGHTS = [0.03, 0.60, 0.32, 0.02, 0.01, 0.005, 0.005, 0.01]
LOCATIONS = list(range(1, 266)) + [-1]
FEE_COLUMNS = [
    "extra",
    "mta_tax",
    "tolls_amount",
    "improvement_surcharge",
    "congestion_surcharge",
    "cbd_congestion_fee",
]
NULL_PASSENGER_SHARE = 0.03
NULL_FEE_SHARE = 0.05
ODD_ROWS = 50  # per soft rule


def random_times(rng, rows: int) -> tuple[pd.Series, pd.Series]:
    pickup = pd.Timestamp("2025-01-01") + pd.to_timedelta(
        rng.integers(0, SECONDS_IN_2025, rows), unit="s"
    )
    minutes = rng.integers(1, 90, rows)
    return pd.Series(pickup), pd.Series(pickup + pd.to_timedelta(minutes, unit="m"))


def build_trips(rows: int, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    pickup, dropoff = random_times(rng, rows)
    fare = rng.gamma(2.0, 7.0, rows).round(2)
    tip = (fare * rng.uniform(0, 0.3, rows)).round(2)
    payment = rng.choice(PAYMENT_TYPES, rows, p=PAYMENT_WEIGHTS)
    trips = pd.DataFrame(
        {
            "VendorID": rng.choice(VENDORS, rows),
            "lpep_pickup_datetime": pickup,
            "lpep_dropoff_datetime": dropoff,
            "store_and_fwd_flag": rng.choice(["N", "Y"], rows, p=[0.99, 0.01]),
            "RatecodeID": rng.choice(RATE_CODES, rows, p=RATE_WEIGHTS),
            "PULocationID": rng.choice(LOCATIONS, rows),
            "DOLocationID": rng.choice(LOCATIONS, rows),
            "passenger_count": rng.integers(1, 6, rows).astype("float"),
            "trip_distance": rng.gamma(2.0, 1.5, rows).round(2),
            "fare_amount": fare,
            "tip_amount": tip,
            "payment_type": payment,
            "trip_type": rng.choice([1, 2, -1], rows, p=[0.9, 0.09, 0.01]),
        }
    )
    for column in FEE_COLUMNS:
        trips[column] = rng.choice([0.0, 0.5, 1.0, 2.75], rows)
    trips["total_amount"] = (trips[FEE_COLUMNS].sum(axis=1) + fare + tip).round(2)
    return trips


def add_nulls_and_oddities(trips: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed + 1)
    rows = len(trips)
    trips.loc[rng.random(rows) < NULL_PASSENGER_SHARE, "passenger_count"] = np.nan
    for column in FEE_COLUMNS:
        trips.loc[rng.random(rows) < NULL_FEE_SHARE, column] = np.nan
    flex = trips["payment_type"] == 0  # Flex Fare: no fare or distance, total kept
    trips.loc[flex, ["fare_amount", "trip_distance"]] = np.nan
    oddities = rng.choice(rows, ODD_ROWS * 3, replace=False)
    early, same, negative = np.array_split(oddities, 3)
    trips.loc[early, "lpep_dropoff_datetime"] = trips.loc[early, "lpep_pickup_datetime"]
    trips.loc[early, "lpep_dropoff_datetime"] -= pd.Timedelta(minutes=5)
    trips.loc[same, "lpep_dropoff_datetime"] = trips.loc[same, "lpep_pickup_datetime"]
    trips.loc[negative, "total_amount"] = -1.0
    return trips


def make_csv(rows: int, out_dir: Path, seed: int) -> Path:
    trips = add_nulls_and_oddities(build_trips(rows, seed), seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "green_taxi.csv"
    trips.to_csv(path, index=False)  # NaN is written as an empty field
    # The loader looks for this file and labels the loaded table as synthetic.
    Path(f"{path}{SYNTHETIC_SUFFIX}").write_text(
        "made by tests/make_synthetic_csv.py\n"
    )
    return path


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(__doc__ or "").strip().splitlines()[0]
    )
    parser.add_argument("--rows", type=int, default=DEFAULT_ROWS)
    parser.add_argument("--out", type=Path, default=Path("data/synthetic"))
    parser.add_argument("--seed", type=int, default=42)
    arguments = parser.parse_args()
    path = make_csv(arguments.rows, arguments.out, arguments.seed)
    print(
        f"Wrote {arguments.rows:,} rows to {path} ({path.stat().st_size / 1e6:.0f} MB)"
    )


if __name__ == "__main__":
    main()
