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

ANALYZE warehouse.mv_trip_a;
ANALYZE warehouse.mv_trip_b;
ANALYZE warehouse.mv_trip_c;
