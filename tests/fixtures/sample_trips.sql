-- Hand-made sample for the report tests: 34 trips in warehouse.fact_trip.
-- Run after schema/initial-schema.sql and schema/seed.sql, on an empty fact_trip.
--
-- Rules that keep the arithmetic easy:
--   * fares are 10, 20 or 30
--   * credit card tips are 20% of the fare (2, 4, 6); cash tips are 0
--   * total_amount = fare + tip; other fee columns are left NULL
--   * dropoff = pickup (same date, hour and zone) unless a row says otherwise
--   * every trip is street-hail (trip_type 1), 1 passenger, 600 seconds, unless a row says otherwise
--
-- Zones (added below): 4 Alphabet City and 12 Battery Park (Manhattan),
--                      7 Astoria (Queens), 25 Boerum Hill (Brooklyn), -1 Not recorded.
-- Codes: vendor 1 or 2; rate code 1 Standard, 2 JFK; payment 1 Credit card, 2 Cash.
--
-- Awkward cases on purpose:
--   #27, #28  Flex trips (payment 0): fare_amount is NULL, total_amount is not
--   #29       trip_distance is NULL
--   #30, #31  pickup zone -1; #31 also has vendor, rate code and payment type -1
--   #32       picked up 2025-12-31 23:50, dropped off 2026-01-01 (dropoff keys differ)
--   #33       "No charge" trip with total 0 and tip 0 (zero denominator for tip %)
--   #4 #7 #11 #12 #18 #24  cash trips with tip 0
--
-- ============================================================
-- Expected results (worked by hand)
-- Tip % = 100 * SUM(tip) / SUM(total - tip) per group. NULL when the denominator is 0.
-- Averages skip NULL fares. Money columns are rounded to 2 decimals.
-- All reports use pickup keys, so the 2026-01-01 dropoff in #32 never appears.
--
-- Trips per pickup zone: z4 = 11, z12 = 8, z7 = 8, z25 = 5, z-1 = 2. Total 34.
-- Total revenue (SUM total_amount) = 740.
--
-- REPORT 1 drill-down: avg fare, tip %, trips
--   level borough, no filter:
--     Manhattan     trips 19  avg_fare 17.78  tip_pct 16.11   (fares 320 over 18, tips 58, denom 360)
--     Queens        trips  8  avg_fare 21.43  tip_pct 14.12   (fares 150 over 7,  tips 24, denom 170)
--     Brooklyn      trips  5  avg_fare 18.00  tip_pct  6.67   (fares  90 over 5,  tips  6, denom  90)
--     Not recorded  trips  2  avg_fare 15.00  tip_pct  6.67   (fares  30 over 2,  tips  2, denom  30)
--   level zone, borough = Manhattan:
--     Alphabet City trips 11  avg_fare 18.00  tip_pct 16.36   (fares 180 over 10, tips 36, denom 220)
--     Battery Park  trips  8  avg_fare 17.50  tip_pct 15.71   (fares 140 over 8,  tips 22, denom 140)
--   level hour, zone = 4 (only hours that have trips):
--     hour  8  trips 8  avg_fare 17.14  tip_pct 15.00   (fares 120 over 7, tips 24, denom 160)
--     hour  9  trips 2  avg_fare 15.00  tip_pct 20.00   (fares  30 over 2, tips  6, denom  30)
--     hour 23  trips 1  avg_fare 30.00  tip_pct 20.00
--   level borough, date_from = date_to = 2025-02-10 (rows sorted by trips, then name):
--     Manhattan     trips  4  avg_fare 15.00  tip_pct 20.00   (fares 60 over 4, tips 12, denom 60)
--     Brooklyn      trips  2  avg_fare 15.00  tip_pct 20.00   (fares 30 over 2, tips  6, denom 30)
--     Queens        trips  2  avg_fare 30.00  tip_pct 10.00   (fares 60 over 2, tips  6, denom 60)
--     Not recorded  trips  1  avg_fare 20.00  tip_pct  0.00
--
-- REPORT 2 pivot: trips by zone (rows) and hour (columns); hours not listed are 0
--   Rows are sorted by row total (most first), then by name.
--   level zone, no filter:
--     Alphabet City  h08 8, h09 2, h23 1                      total 11
--     Astoria        h08 2, h09 1, h17 5                      total  8
--     Battery Park   h00 2, h08 1, h09 2, h12 1, h22 2        total  8
--     Boerum Hill    h17 4, h22 1                             total  5
--     Not recorded   h08 1, h17 1                             total  2
--     column totals: h00 2, h08 12, h09 5, h12 1, h17 10, h22 3, h23 1; grand total 34
--   level borough, no filter:
--     Manhattan      h00 2, h08 9, h09 4, h12 1, h22 2, h23 1  total 19
--     Queens         h08 2, h09 1, h17 5                      total  8
--     Brooklyn       h17 4, h22 1                             total  5
--     Not recorded   h08 1, h17 1                             total  2
--   level zone, borough = Manhattan:
--     Alphabet City (as above, total 11);  Battery Park (as above, total 8)
--   level zone, payment_type = 2 (Cash: #4 #7 #11 #12 #18 #24):
--     Boerum Hill    h17 2, h22 1      total 3
--     Battery Park   h08 1, h09 1      total 2
--     Astoria        h17 1             total 1
--     column totals: h08 1, h09 1, h17 3, h22 1; grand total 6
--
-- REPORT 3 roll-up: revenue (SUM total_amount) and trips
--     2025-01-15  trips 16  revenue 328
--     2025-01-16  trips  7  revenue 158
--     2025-01 total       trips 23  revenue 486
--     2025-02-10  trips  9  revenue 194
--     2025-02 total       trips  9  revenue 194
--     2025-12-31  trips  2  revenue  60
--     2025-12 total       trips  2  revenue  60
--     2025 total          trips 34  revenue 740
--     grand total         trips 34  revenue 740
--   There is no 2026 row: #32 is picked up on 2025-12-31.
--   level month (no day column):
--     2025-01 trips 23 revenue 486;  2025-02 trips 9 revenue 194;  2025-12 trips 2 revenue 60
--     2025 total trips 34 revenue 740;  grand total trips 34 revenue 740
--   level year:
--     2025 trips 34 revenue 740;  grand total trips 34 revenue 740
--   level day, date_from 2025-01-16, date_to 2025-02-10:
--     2025-01-16 trips 7 revenue 158;  2025-01 total trips 7 revenue 158
--     2025-02-10 trips 9 revenue 194;  2025-02 total trips 9 revenue 194
--     2025 total trips 16 revenue 352;  grand total trips 16 revenue 352
--   level day, borough = Queens (zone 7: #8 #9 #10 #33 on Jan 15, #15 #28 on Jan 16, #21 #24 on Feb 10):
--     2025-01-15 trips 4 revenue 72;  2025-01-16 trips 2 revenue 56;  2025-01 total trips 6 revenue 128
--     2025-02-10 trips 2 revenue 66;  2025-02 total trips 2 revenue 66
--     2025 total trips 8 revenue 194;  grand total trips 8 revenue 194
--   A filter that matches nothing returns no rows at all (not even a grand total).
--
-- REPORT 4 slice: tip % by payment type and vendor
--   level payment_type:
--     Credit card     trips 24  tip_pct 20.00   (every card tip is 20% of the fare)
--     Cash            trips  6  tip_pct  0.00   (tips 0, denom 120)
--     Flex Fare trip  trips  2  tip_pct  0.00   (tips 0, denom 60)
--     No charge       trips  1  tip_pct NULL    (denom 0)
--     Not recorded    trips  1  tip_pct  0.00   (tips 0, denom 20)
--   level vendor:
--     vendor 1        trips 19  tip_pct 14.55   (tips 48, denom 330)
--     vendor 2        trips 14  tip_pct 14.00   (tips 42, denom 300)
--     Not recorded    trips  1  tip_pct  0.00
--   slice payment_type = 1, level vendor:
--     vendor 1 trips 14 tip_pct 20.00;  vendor 2 trips 10 tip_pct 20.00
--   slice payment_type = 2 (Cash), level payment_type_vendor:
--     vendor 1 trips 4 tip_pct 0.00;  vendor 2 trips 2 tip_pct 0.00
--
-- REPORT 5 dice: rate code share (%) and avg fare, by borough and period
--   share = the rate code's trips / ALL trips in the same borough and period (after filters).
--   Rows are sorted by borough, period, then most trips first, then rate code name.
--   no filters, level month:
--     Brooklyn     2025-01  Standard rate  trips  3  share 100.00  avg_fare 20.00
--     Brooklyn     2025-02  JFK            trips  1  share  50.00  avg_fare 20.00
--     Brooklyn     2025-02  Standard rate  trips  1  share  50.00  avg_fare 10.00
--     Manhattan    2025-01  Standard rate  trips 12  share  92.31  avg_fare 16.36
--     Manhattan    2025-01  JFK            trips  1  share   7.69  avg_fare 30.00
--     Manhattan    2025-02  Standard rate  trips  4  share 100.00  avg_fare 15.00
--     Manhattan    2025-12  Standard rate  trips  2  share 100.00  avg_fare 25.00
--     Not recorded 2025-01  Standard rate  trips  1  share 100.00  avg_fare 10.00
--     Not recorded 2025-02  Not recorded   trips  1  share 100.00  avg_fare 20.00
--     Queens       2025-01  Standard rate  trips  5  share  83.33  avg_fare 15.00
--     Queens       2025-01  JFK            trips  1  share  16.67  avg_fare 30.00
--     Queens       2025-02  Standard rate  trips  2  share 100.00  avg_fare 30.00
--   (Manhattan 2025-01 Standard: fares 180 over 11, since Flex #27 has no fare.
--    Queens 2025-01 Standard: fares 60 over 4, since Flex #28 has no fare; #33 has fare 0.)
--   level year, no filters:
--     Brooklyn     2025  Standard rate  trips 4  share  80.00  avg_fare 17.50
--     Brooklyn     2025  JFK            trips 1  share  20.00  avg_fare 20.00
--     Manhattan    2025  Standard rate  trips 18 share  94.74  avg_fare 17.06  (fares 290 over 17)
--     Manhattan    2025  JFK            trips 1  share   5.26  avg_fare 30.00
--     Not recorded 2025  Not recorded   trips 1  share  50.00  avg_fare 20.00
--     Not recorded 2025  Standard rate  trips 1  share  50.00  avg_fare 10.00
--     Queens       2025  Standard rate  trips 7  share  87.50  avg_fare 20.00  (fares 120 over 6)
--     Queens       2025  JFK            trips 1  share  12.50  avg_fare 30.00
--   date_from 2025-02-01, date_to 2025-02-28, level month:
--     Brooklyn     2025-02  JFK            trips 1  share  50.00  avg_fare 20.00
--     Brooklyn     2025-02  Standard rate  trips 1  share  50.00  avg_fare 10.00
--     Manhattan    2025-02  Standard rate  trips 4  share 100.00  avg_fare 15.00
--     Not recorded 2025-02  Not recorded   trips 1  share 100.00  avg_fare 20.00
--     Queens       2025-02  Standard rate  trips 2  share 100.00  avg_fare 30.00
--   payment_type = 2 (Cash: #4 #7 #11 #12 #18 #24), level month (shares are of cash trips only):
--     Brooklyn     2025-01  Standard rate  trips 3  share 100.00  avg_fare 20.00
--     Manhattan    2025-01  Standard rate  trips 2  share 100.00  avg_fare 15.00
--     Queens       2025-02  Standard rate  trips 1  share 100.00  avg_fare 30.00
--   borough = Manhattan, vendor = 1, level month:
--     Manhattan    2025-01  Standard rate  trips 5  share  83.33  avg_fare 16.00
--     Manhattan    2025-01  JFK            trips 1  share  16.67  avg_fare 30.00
--     Manhattan    2025-02  Standard rate  trips 3  share 100.00  avg_fare 13.33
--     Manhattan    2025-12  Standard rate  trips 1  share 100.00  avg_fare 30.00
--   Filters allowed: date range, borough, payment type, vendor. A rate_code or zone
--   filter is rejected, because filtering the rate code would make every share 100%.
-- ============================================================

INSERT INTO warehouse.dim_location (location_key, zone, borough, service_zone) VALUES
    (4,  'Alphabet City', 'Manhattan', 'Yellow Zone'),
    (12, 'Battery Park',  'Manhattan', 'Yellow Zone'),
    (7,  'Astoria',       'Queens',    'Boro Zone'),
    (25, 'Boerum Hill',   'Brooklyn',  'Boro Zone');

INSERT INTO warehouse.fact_trip (
    pickup_date_key, pickup_hour_key, dropoff_date_key, dropoff_hour_key,
    pickup_location_key, dropoff_location_key,
    vendor_key, rate_code_key, payment_type_key, trip_type_key,
    passenger_count, trip_distance, trip_duration_seconds,
    fare_amount, tip_amount, total_amount
) VALUES
    -- 2025-01-15
    (20250115, 8,  20250115, 8,  4,  4,  1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #1
    (20250115, 8,  20250115, 8,  4,  4,  1, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #2
    (20250115, 8,  20250115, 8,  4,  4,  2, 1, 1, 1, 1, 3.00, 600, 30, 6, 36),   -- #3
    (20250115, 8,  20250115, 8,  12, 12, 2, 1, 2, 1, 1, 1.00, 600, 10, 0, 10),   -- #4 cash
    (20250115, 9,  20250115, 9,  4,  4,  1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #5
    (20250115, 9,  20250115, 9,  12, 12, 1, 2, 1, 1, 1, 3.00, 600, 30, 6, 36),   -- #6 JFK
    (20250115, 9,  20250115, 9,  12, 12, 2, 1, 2, 1, 1, 2.00, 600, 20, 0, 20),   -- #7 cash
    (20250115, 17, 20250115, 17, 7,  7,  1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #8
    (20250115, 17, 20250115, 17, 7,  7,  2, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #9
    (20250115, 17, 20250115, 17, 7,  7,  2, 2, 1, 1, 1, 3.00, 600, 30, 6, 36),   -- #10 JFK
    (20250115, 17, 20250115, 17, 25, 25, 1, 1, 2, 1, 1, 1.00, 600, 10, 0, 10),   -- #11 cash
    (20250115, 17, 20250115, 17, 25, 25, 1, 1, 2, 1, 1, 2.00, 600, 20, 0, 20),   -- #12 cash
    -- 2025-01-16
    (20250116, 8,  20250116, 8,  4,  4,  1, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #13
    (20250116, 8,  20250116, 8,  4,  4,  2, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #14
    (20250116, 8,  20250116, 8,  7,  7,  1, 1, 1, 1, 1, 3.00, 600, 30, 6, 36),   -- #15
    (20250116, 22, 20250116, 22, 12, 12, 2, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #16
    (20250116, 22, 20250116, 22, 12, 12, 2, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #17
    (20250116, 22, 20250116, 22, 25, 25, 1, 1, 2, 1, 1, 3.00, 600, 30, 0, 30),   -- #18 cash
    -- 2025-02-10
    (20250210, 8,  20250210, 8,  4,  4,  1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #19
    (20250210, 8,  20250210, 8,  4,  4,  1, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #20
    (20250210, 8,  20250210, 8,  7,  7,  2, 1, 1, 1, 1, 3.00, 600, 30, 6, 36),   -- #21
    (20250210, 17, 20250210, 17, 25, 25, 1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #22
    (20250210, 17, 20250210, 17, 25, 25, 2, 2, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #23 JFK
    (20250210, 17, 20250210, 17, 7,  7,  1, 1, 2, 1, 1, 3.00, 600, 30, 0, 30),   -- #24 cash
    (20250210, 0,  20250210, 0,  12, 12, 1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #25
    (20250210, 0,  20250210, 0,  12, 12, 2, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #26
    -- awkward cases
    (20250115, 8,  20250115, 8,  4,  4,  2, 1, 0, 1, 1, 4.00, 600, NULL, 0, 40), -- #27 Flex, NULL fare
    (20250116, 17, 20250116, 17, 7,  7,  2, 1, 0, 1, 1, 2.00, 600, NULL, 0, 20), -- #28 Flex, NULL fare
    (20250115, 9,  20250115, 9,  4,  4,  1, 1, 1, 1, 1, NULL, 600, 20, 4, 24),   -- #29 NULL distance
    (20250115, 8,  20250115, 8,  -1, 4,  1, 1, 1, 1, 1, 1.00, 600, 10, 2, 12),   -- #30 unknown pickup zone
    (20250210, 17, 20250210, 17, -1, -1, -1, -1, -1, -1, 1, 2.00, 600, 20, 0, 20), -- #31 all codes missing
    (20251231, 23, 20260101, 0,  4,  4,  1, 1, 1, 1, 1, 5.00, 1200, 30, 6, 36),  -- #32 23:50 to 2026-01-01
    (20250115, 9,  20250115, 9,  7,  7,  1, 1, 3, 1, 1, 1.00, 600, 0, 0, 0),     -- #33 no charge, total 0
    (20251231, 12, 20251231, 12, 12, 12, 2, 1, 1, 1, 1, 2.00, 600, 20, 4, 24);   -- #34
