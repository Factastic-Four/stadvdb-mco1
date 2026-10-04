# Yellow Taxi exploration (March 2025)

Exploration of the NYC TLC **Yellow Taxi** data, March 2025. 

## What it does

`dataclean.ipynb` profiles the file and counts, without changing anything, how many rows each 
cleaning rule would affect:

- **Dropped** when the trip itself is invalid: total <= 0, zero duration, dropoff before pickup, 
    dates outside 2025, over 100 miles, negative extras, unknown vendor.
- **Kept, with the bad field set to NULL or mapped:** fare <= 0 on Flex trips, zero distance, 
    unknown pickup or dropoff zone.

The same cells run on a Green file by changing the file name.

## Run it

1. Install [uv](https://docs.astral.sh/uv/).
2. Download `yellow_tripdata_2025-03.parquet` from the [NYC TLC Trip Record Data page](
    https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page) into a `data/` folder here. 
    The folder is gitignored.
3. Set up and open the notebook:

```bash
uv sync
uv run jupyter lab
```

## Key findings (March 2025 Yellow, 4,145,257 rows)

- About 2.22% of rows (91,861) are truly invalid.
- Flex Fare trips (`payment_type` 0) are real trips with no usable fare or distance: about 141k 
    have a placeholder negative fare but a positive total, and most zero-distance rows are Flex.
- Vendor 7 (21,481 rows) is junk: every row also has zero duration or zero distance.
- The old filter checked dropoff year only, which lets through pickups before 2025 and would break 
    the foreign key to `dim_date`.

## Notes

- Python 3.11+, pandas 3.x, pyarrow (see `pyproject.toml`).
- Numbers here are for one Yellow month. The Green results are the ones used in the pipeline.
