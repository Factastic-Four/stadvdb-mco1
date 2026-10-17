DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_e;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_d;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_a;
CREATE MATERIALIZED VIEW warehouse.mv_trip_a AS
SELECT pickup_date_key,
       pickup_location_key,
       payment_type_key,
       vendor_key,
       taxi_type_key,
       COUNT(*)::bigint AS trips,
       SUM(fare_amount) AS fare_sum,
       COUNT(fare_amount)::bigint AS fare_count,
       SUM(tip_amount) AS tip_sum,
       SUM(total_amount - tip_amount) AS base_sum,
       SUM(total_amount) AS total_sum
FROM warehouse.fact_trip
GROUP BY pickup_date_key, pickup_location_key, payment_type_key, vendor_key,
         taxi_type_key;

DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_b;
CREATE MATERIALIZED VIEW warehouse.mv_trip_b AS
SELECT pickup_date_key,
       pickup_hour_key,
       pickup_location_key,
       payment_type_key,
       vendor_key,
       taxi_type_key,
       COUNT(*)::bigint AS trips,
       SUM(fare_amount) AS fare_sum,
       COUNT(fare_amount)::bigint AS fare_count,
       SUM(tip_amount) AS tip_sum,
       SUM(total_amount - tip_amount) AS base_sum,
       SUM(total_amount) AS total_sum
FROM warehouse.fact_trip
GROUP BY pickup_date_key, pickup_hour_key, pickup_location_key, payment_type_key,
         vendor_key, taxi_type_key;

DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_c;
CREATE MATERIALIZED VIEW warehouse.mv_trip_c AS
SELECT pickup_date_key,
       pickup_location_key,
       payment_type_key,
       vendor_key,
       taxi_type_key,
       rate_code_key,
       COUNT(*)::bigint AS trips,
       SUM(fare_amount) AS fare_sum,
       COUNT(fare_amount)::bigint AS fare_count,
       SUM(tip_amount) AS tip_sum,
       SUM(total_amount - tip_amount) AS base_sum,
       SUM(total_amount) AS total_sum
FROM warehouse.fact_trip
GROUP BY pickup_date_key, pickup_location_key, payment_type_key, vendor_key,
         taxi_type_key, rate_code_key;

DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_d;
CREATE MATERIALIZED VIEW warehouse.mv_trip_d AS
SELECT pickup_location_key,
       pickup_hour_key,
       payment_type_key,
       vendor_key,
       taxi_type_key,
       SUM(trips)::bigint AS trips,
       SUM(fare_sum) AS fare_sum,
       SUM(fare_count)::bigint AS fare_count,
       SUM(tip_sum) AS tip_sum,
       SUM(base_sum) AS base_sum,
       SUM(total_sum) AS total_sum
FROM warehouse.mv_trip_b
GROUP BY pickup_location_key, pickup_hour_key, payment_type_key, vendor_key,
         taxi_type_key;

DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_e;
CREATE MATERIALIZED VIEW warehouse.mv_trip_e AS
SELECT d.year AS pickup_year,
       d.month AS pickup_month,
       d.is_weekend,
       c.pickup_location_key,
       c.payment_type_key,
       c.vendor_key,
       c.taxi_type_key,
       c.rate_code_key,
       SUM(c.trips)::bigint AS trips,
       SUM(c.fare_sum) AS fare_sum,
       SUM(c.fare_count)::bigint AS fare_count,
       SUM(c.tip_sum) AS tip_sum,
       SUM(c.base_sum) AS base_sum
FROM warehouse.mv_trip_c AS c
JOIN warehouse.dim_date AS d ON d.date_key = c.pickup_date_key
GROUP BY d.year, d.month, d.is_weekend, c.pickup_location_key, c.payment_type_key,
         c.vendor_key, c.taxi_type_key, c.rate_code_key;

ANALYZE warehouse.mv_trip_a;
ANALYZE warehouse.mv_trip_b;
ANALYZE warehouse.mv_trip_c;
ANALYZE warehouse.mv_trip_d;
ANALYZE warehouse.mv_trip_e;
