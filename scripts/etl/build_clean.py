"""Download the 2025 TLC files and write the cleaned CSVs to data/clean/.

The same steps as main.py (extract, clean, export) without the denormalize step,
which the warehouse does not use. Parquet files already downloaded are skipped.
Run it from this folder:

    uv run python build_clean.py                # green and yellow
    uv run python build_clean.py --green-only   # about 530,000 rows, fast
"""

import argparse
import sys

import requests

import extraction
import transform_data as transform

MONTHS = range(1, 13)
TIMEOUT_SECONDS = 120


def parquet_path(color: str, month: int):
    return extraction.base_dir / "data" / color / f"{color}{month:02d}.parquet"


def download_month(color: str, month: int) -> None:
    target = parquet_path(color, month)
    if target.exists():
        return
    base = extraction.green_base if color == "green" else extraction.yellow_base
    url = f"{base}{month:02d}.parquet"
    print(f"Downloading {url}", flush=True)
    response = requests.get(url, timeout=TIMEOUT_SECONDS)
    if response.status_code != 200:
        raise SystemExit(f"Download failed ({response.status_code}): {url}")
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")  # no half files on a crash
    partial.write_bytes(response.content)
    partial.replace(target)


def build(color: str) -> None:
    cleaner = transform.green_taxi if color == "green" else transform.yellow_taxi
    for month in MONTHS:
        download_month(color, month)
    frames = [cleaner(month) for month in MONTHS]
    transform.concat_and_export(frames, f"{color}_taxi")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    parser.add_argument("--green-only", action="store_true")
    arguments = parser.parse_args(argv)
    for color in ["green"] if arguments.green_only else ["green", "yellow"]:
        build(color)
    return 0


if __name__ == "__main__":
    sys.exit(main())
