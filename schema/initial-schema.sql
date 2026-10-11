CREATE SCHEMA IF NOT EXISTS staging;    -- raw import tables live here
CREATE SCHEMA IF NOT EXISTS warehouse;  -- the star schema


CREATE TABLE warehouse.dim_date (
    date_key     INTEGER PRIMARY KEY,          -- e.g. 20250115
    full_date    DATE NOT NULL UNIQUE,
    year         SMALLINT NOT NULL,
    quarter      SMALLINT NOT NULL,
    month        SMALLINT NOT NULL,
    month_name   VARCHAR(12) NOT NULL,
    day          SMALLINT NOT NULL,
    day_of_week  SMALLINT NOT NULL,            -- 1 = Monday ... 7 = Sunday
    day_name     VARCHAR(12) NOT NULL,
    is_weekend   BOOLEAN NOT NULL
);

CREATE TABLE warehouse.dim_hour (
    hour_key    SMALLINT PRIMARY KEY CHECK (hour_key BETWEEN 0 AND 23),
    hour_label  VARCHAR(10) GENERATED ALWAYS AS (lpad(hour_key::text, 2, '0') || ':00') STORED,
    day_part    VARCHAR(20) NOT NULL
);

CREATE TABLE warehouse.dim_location (
    location_key  SMALLINT PRIMARY KEY,        -- TLC LocationID (-1 = not recorded)
    zone          VARCHAR(100),
    borough       VARCHAR(50),
    service_zone  VARCHAR(50)
);

CREATE TABLE warehouse.dim_vendor (
    vendor_key   SMALLINT PRIMARY KEY,         -- -1 = not recorded
    vendor_name  VARCHAR(60) NOT NULL
);

CREATE TABLE warehouse.dim_rate_code (
    rate_code_key   SMALLINT PRIMARY KEY,      -- -1 = not recorded
    rate_code_name  VARCHAR(40) NOT NULL
);

CREATE TABLE warehouse.dim_payment_type (
    payment_type_key   SMALLINT PRIMARY KEY,   -- -1 = not recorded
    payment_type_name  VARCHAR(30) NOT NULL
);

CREATE TABLE warehouse.dim_trip_type (
    trip_type_key   SMALLINT PRIMARY KEY,      -- -1 = not recorded
    trip_type_name  VARCHAR(20) NOT NULL
);

CREATE TABLE warehouse.dim_taxi_type (
    taxi_type_key   SMALLINT PRIMARY KEY,      -- -1 = not recorded
    taxi_type_name  VARCHAR(20) NOT NULL
);

CREATE TABLE warehouse.fact_trip (
    trip_key                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,

    pickup_date_key         INTEGER  NOT NULL REFERENCES warehouse.dim_date (date_key),
    pickup_hour_key         SMALLINT NOT NULL REFERENCES warehouse.dim_hour (hour_key),
    dropoff_date_key        INTEGER  NOT NULL REFERENCES warehouse.dim_date (date_key),
    dropoff_hour_key        SMALLINT NOT NULL REFERENCES warehouse.dim_hour (hour_key),
    pickup_location_key     SMALLINT NOT NULL REFERENCES warehouse.dim_location (location_key),
    dropoff_location_key    SMALLINT NOT NULL REFERENCES warehouse.dim_location (location_key),
    vendor_key              SMALLINT NOT NULL REFERENCES warehouse.dim_vendor (vendor_key),
    rate_code_key           SMALLINT NOT NULL REFERENCES warehouse.dim_rate_code (rate_code_key),
    payment_type_key        SMALLINT NOT NULL REFERENCES warehouse.dim_payment_type (payment_type_key),
    trip_type_key           SMALLINT NOT NULL REFERENCES warehouse.dim_trip_type (trip_type_key),
    taxi_type_key           SMALLINT NOT NULL DEFAULT -1 REFERENCES warehouse.dim_taxi_type (taxi_type_key),

    passenger_count         SMALLINT,
    trip_distance           NUMERIC(10,2),
    trip_duration_seconds   INTEGER,

    fare_amount             NUMERIC(10,2),
    extra                   NUMERIC(10,2),
    mta_tax                 NUMERIC(10,2),
    tip_amount              NUMERIC(10,2),
    tolls_amount            NUMERIC(10,2),
    improvement_surcharge   NUMERIC(10,2),
    congestion_surcharge    NUMERIC(10,2),
    cbd_congestion_fee      NUMERIC(10,2),
    airport_fee             NUMERIC(10,2),         -- yellow only; NULL for green
    total_amount            NUMERIC(10,2),          -- as charged (TLC)
    new_total_amount        NUMERIC(10,2)           -- rebuilt by the E and T cleaning; NULL if the file has none
);

