DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_e;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_d;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_a;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_b;
DROP MATERIALIZED VIEW IF EXISTS warehouse.mv_trip_c;
DROP INDEX IF EXISTS warehouse.ix_fact_trip_pivot;
DROP INDEX IF EXISTS warehouse.ix_fact_trip_rollup;
