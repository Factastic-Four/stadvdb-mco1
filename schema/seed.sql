-- MCO1 warehouse seed data (PostgreSQL 16)
-- Run after initial-schema.sql. Safe to run again (every insert is ON CONFLICT DO NOTHING). Docker runs the files in schema/ in name order on a fresh volume.
-- Code meanings come from the TLC Green Taxi data dictionary.

INSERT INTO warehouse.dim_vendor VALUES
    (-1, 'Not recorded'),
    (1,  'Creative Mobile Technologies, LLC'),
    (2,  'Curb Mobility, LLC'),
    (6,  'Myle Technologies Inc')
ON CONFLICT DO NOTHING;

INSERT INTO warehouse.dim_rate_code VALUES
    (-1, 'Not recorded'),
    (1,  'Standard rate'),
    (2,  'JFK'),
    (3,  'Newark'),
    (4,  'Nassau or Westchester'),
    (5,  'Negotiated fare'),
    (6,  'Group ride'),
    (99, 'Null/unknown')
ON CONFLICT DO NOTHING;

INSERT INTO warehouse.dim_payment_type VALUES
    (-1, 'Not recorded'),
    (0,  'Flex Fare trip'),
    (1,  'Credit card'),
    (2,  'Cash'),
    (3,  'No charge'),
    (4,  'Dispute'),
    (5,  'Unknown'),
    (6,  'Voided trip')
ON CONFLICT DO NOTHING;

INSERT INTO warehouse.dim_trip_type VALUES
    (-1, 'Not recorded'),
    (1,  'Street-hail'),
    (2,  'Dispatch')
ON CONFLICT DO NOTHING;

INSERT INTO warehouse.dim_taxi_type VALUES
    (-1, 'Not recorded'),
    (1,  'Yellow'),
    (2,  'Green')
ON CONFLICT DO NOTHING;

-- real zones are loaded from taxi_zone_lookup.csv by the ETL
INSERT INTO warehouse.dim_location VALUES (-1, 'Not recorded', 'Not recorded', 'Not recorded')
ON CONFLICT DO NOTHING;

INSERT INTO warehouse.dim_hour (hour_key, day_part)
SELECT h,
       CASE
           WHEN h BETWEEN 0  AND 5  THEN 'Overnight'
           WHEN h BETWEEN 6  AND 9  THEN 'Morning rush'
           WHEN h BETWEEN 10 AND 15 THEN 'Midday'
           WHEN h BETWEEN 16 AND 19 THEN 'Evening rush'
           ELSE 'Night'
       END
FROM generate_series(0, 23) AS h
ON CONFLICT DO NOTHING;

-- 2025, plus January 2026 so trips picked up in late December that end in the new year still have a dropoff date
INSERT INTO warehouse.dim_date
SELECT to_char(d, 'YYYYMMDD')::INTEGER,
       d::DATE,
       EXTRACT(YEAR FROM d)::SMALLINT,
       EXTRACT(QUARTER FROM d)::SMALLINT,
       EXTRACT(MONTH FROM d)::SMALLINT,
       trim(to_char(d, 'Month')),
       EXTRACT(DAY FROM d)::SMALLINT,
       EXTRACT(ISODOW FROM d)::SMALLINT,
       trim(to_char(d, 'Day')),
       EXTRACT(ISODOW FROM d) IN (6, 7)
FROM generate_series('2025-01-01'::DATE, '2026-01-31'::DATE, INTERVAL '1 day') AS d
ON CONFLICT DO NOTHING;
