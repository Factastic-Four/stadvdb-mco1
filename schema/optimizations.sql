CREATE INDEX IF NOT EXISTS ix_fact_trip_pivot
    ON warehouse.fact_trip (pickup_location_key, pickup_hour_key);

CREATE INDEX IF NOT EXISTS ix_fact_trip_rollup
    ON warehouse.fact_trip (pickup_date_key) INCLUDE (total_amount);

VACUUM (ANALYZE) warehouse.fact_trip;
