-- Hand-made sample for the report tests: 38 trips in warehouse.fact_trip.
-- Run after schema/initial-schema.sql and schema/seed.sql, on an empty fact_trip.
--
-- Rules that keep the arithmetic easy:
--   * fares are 10, 20 or 30
--   * credit card tips are 20% of the fare (2, 4, 6); cash tips are 0
--     (the weekend card trips #35 to #37 break this on purpose: 10% and 30%, so tip % differs)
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
--   #35 #36  card trips in Manhattan on Saturday 2025-01-18; #37 card trip in Queens on
--            Sunday 2025-01-19; #38 cash trip in Manhattan on Saturday (the card slice must skip it)
--            Every other trip is on a weekday (2025-01-15 Wed, 01-16 Thu, 02-10 Mon, 12-31 Wed)
--
-- ============================================================
-- Expected results (worked by hand)
-- Tip % = 100 * SUM(tip) / SUM(total - tip) per group. NULL when the denominator is 0.
-- Averages skip NULL fares. Money columns are rounded to 2 decimals.
-- All reports use pickup keys, so the 2026-01-01 dropoff in #32 never appears.
--
-- Trips per pickup zone: z4 = 13, z12 = 9, z7 = 9, z25 = 5, z-1 = 2. Total 38.
-- Total revenue (SUM total_amount) = 818.
--
-- REPORT 1 drill-down: avg fare, tip %, trips
--   level borough, no filter:
--     Manhattan     trips 22  avg_fare 18.10  tip_pct 15.00   (fares 380 over 21, tips 63, denom 420)
--     Queens        trips  9  avg_fare 20.00  tip_pct 15.00   (fares 160 over 8,  tips 27, denom 180)
--     Brooklyn      trips  5  avg_fare 18.00  tip_pct  6.67   (fares  90 over 5,  tips  6, denom  90)
--     Not recorded  trips  2  avg_fare 15.00  tip_pct  6.67   (fares  30 over 2,  tips  2, denom  30)
--   level zone, borough = Manhattan:
--     Alphabet City trips 13  avg_fare 19.17  tip_pct 15.19   (fares 230 over 12, tips 41, denom 270)
--     Battery Park  trips  9  avg_fare 16.67  tip_pct 14.67   (fares 150 over 9,  tips 22, denom 150)
--   level hour, zone = 4 (only hours that have trips):
--     hour  8  trips 8  avg_fare 17.14  tip_pct 15.00   (fares 120 over 7, tips 24, denom 160)
--     hour  9  trips 2  avg_fare 15.00  tip_pct 20.00   (fares  30 over 2, tips  6, denom  30)
--     hour 10  trips 2  avg_fare 25.00  tip_pct 10.00   (fares  50 over 2, tips  5, denom  50)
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
--     Alphabet City  h08 8, h09 2, h10 2, h23 1               total 13
--     Astoria        h08 2, h09 1, h14 1, h17 5               total  9
--     Battery Park   h00 2, h08 1, h09 2, h10 1, h12 1, h22 2 total  9
--     Boerum Hill    h17 4, h22 1                             total  5
--     Not recorded   h08 1, h17 1                             total  2
--     column totals: h00 2, h08 12, h09 5, h10 3, h12 1, h14 1, h17 10, h22 3, h23 1; grand total 38
--   level borough, no filter:
--     Manhattan      h00 2, h08 9, h09 4, h10 3, h12 1, h22 2, h23 1  total 22
--     Queens         h08 2, h09 1, h14 1, h17 5               total  9
--     Brooklyn       h17 4, h22 1                             total  5
--     Not recorded   h08 1, h17 1                             total  2
--   level zone, borough = Manhattan:
--     Alphabet City (as above, total 13);  Battery Park (as above, total 9)
--   level zone, payment_type = 2 (Cash: #4 #7 #11 #12 #18 #24 #38):
--     Battery Park   h08 1, h09 1, h10 1  total 3
--     Boerum Hill    h17 2, h22 1      total 3
--     Astoria        h17 1             total 1
--     column totals: h08 1, h09 1, h10 1, h17 3, h22 1; grand total 7
--
-- REPORT 3 roll-up: revenue (SUM total_amount) and trips. Columns: row_type, label, trips, revenue.
--   Subtotal rows follow their detail rows; the grand total is last.
--   level day, no filter:
--     day         2025-01-15  trips 16  revenue 328
--     day         2025-01-16  trips  7  revenue 158
--     day         2025-01-18  trips  3  revenue  65   (#35 22, #36 33, #38 10)
--     day         2025-01-19  trips  1  revenue  13   (#37)
--     month_total 2025-01     trips 27  revenue 564
--     day         2025-02-10  trips  9  revenue 194
--     month_total 2025-02     trips  9  revenue 194
--     day         2025-12-31  trips  2  revenue  60
--     month_total 2025-12     trips  2  revenue  60
--     year_total  2025        trips 38  revenue 818
--     grand_total All years   trips 38  revenue 818
--   There is no 2026 row: #32 is picked up on 2025-12-31.
--   level month (no day rows):
--     month 2025-01 trips 27 revenue 564;  month 2025-02 trips 9 revenue 194;  month 2025-12 trips 2 revenue 60
--     year_total 2025 trips 38 revenue 818;  grand_total All years trips 38 revenue 818
--   level year:
--     year 2025 trips 38 revenue 818;  grand_total All years trips 38 revenue 818
--   level day, date_from 2025-01-16, date_to 2025-02-10:
--     day 2025-01-16 trips 7 revenue 158;  day 2025-01-18 trips 3 revenue 65;  day 2025-01-19 trips 1 revenue 13
--     month_total 2025-01 trips 11 revenue 236
--     day 2025-02-10 trips 9 revenue 194;  month_total 2025-02 trips 9 revenue 194
--     year_total 2025 trips 20 revenue 430;  grand_total All years trips 20 revenue 430
--   level day, borough = Queens (zone 7: #8 #9 #10 #33 on Jan 15, #15 #28 on Jan 16, #37 on Jan 19, #21 #24 on Feb 10):
--     day 2025-01-15 trips 4 revenue 72;  day 2025-01-16 trips 2 revenue 56;  day 2025-01-19 trips 1 revenue 13
--     month_total 2025-01 trips 7 revenue 141
--     day 2025-02-10 trips 2 revenue 66;  month_total 2025-02 trips 2 revenue 66
--     year_total 2025 trips 9 revenue 207;  grand_total All years trips 9 revenue 207
--   A filter that matches nothing returns no rows at all (not even a grand total).
--
-- REPORT 4 card tipping: credit card trips only (24 weekday + 3 weekend = 27), tip % by borough
--   and weekday/weekend. Columns: row_type, borough, day_type, trips, tips, tip_pct.
--   Rows are sorted by borough name (detail rows, then that borough's total), then the
--   all-borough rows. Weekday before Weekend.
--   no filter:
--     borough_daytype  Brooklyn      Weekday  trips  2  tips  6  tip_pct 20.00   (denom 30)
--     borough_total    Brooklyn      All days trips  2  tips  6  tip_pct 20.00
--     borough_daytype  Manhattan     Weekday  trips 16  tips 58  tip_pct 20.00   (denom 290)
--     borough_daytype  Manhattan     Weekend  trips  2  tips  5  tip_pct 10.00   (#35 #36, denom 50)
--     borough_total    Manhattan     All days trips 18  tips 63  tip_pct 18.53   (denom 340)
--     borough_daytype  Not recorded  Weekday  trips  1  tips  2  tip_pct 20.00
--     borough_total    Not recorded  All days trips  1  tips  2  tip_pct 20.00
--     borough_daytype  Queens        Weekday  trips  5  tips 24  tip_pct 20.00   (denom 120)
--     borough_daytype  Queens        Weekend  trips  1  tips  3  tip_pct 30.00   (#37, denom 10)
--     borough_total    Queens        All days trips  6  tips 27  tip_pct 20.77   (denom 130)
--     daytype_total    All boroughs  Weekday  trips 24  tips 90  tip_pct 20.00   (denom 450)
--     daytype_total    All boroughs  Weekend  trips  3  tips  8  tip_pct 13.33   (denom 60)
--     grand_total      All boroughs  All days trips 27  tips 98  tip_pct 19.22   (denom 510)
--   borough = Manhattan: the Manhattan rows above, then
--     daytype_total All boroughs Weekday 16 / 58 / 20.00;  Weekend 2 / 5 / 10.00;
--     grand_total All boroughs All days 18 / 63 / 18.53
--   date_from = date_to = 2025-01-18 (Saturday): only #35 and #36 are in range
--     borough_daytype Manhattan Weekend 2 / 5 / 10.00;  borough_total Manhattan All days 2 / 5 / 10.00
--     daytype_total All boroughs Weekend 2 / 5 / 10.00;  grand_total All boroughs All days 2 / 5 / 10.00
--   date_from 2025-01-18, date_to 2025-01-19 (the weekend):
--     Manhattan Weekend 2 / 5 / 10.00, Manhattan total 2 / 5 / 10.00,
--     Queens Weekend 1 / 3 / 30.00, Queens total 1 / 3 / 30.00,
--     All boroughs Weekend 3 / 8 / 13.33, grand total 3 / 8 / 13.33
--   The cash trip #38 (Manhattan, Saturday) never appears: Manhattan Weekend stays at 2 trips.
--
-- REPORT 5 dice: rate code share (%) and avg fare, by borough and period
--   Columns: borough, period, rate_code, trips, share, avg_fare.
--   share = the rate code's trips / ALL trips in the same borough and period (after filters).
--   Rows are sorted by borough, period, then most trips first, then rate code name.
--   no filters, level month:
--     Brooklyn     2025-01  Standard rate  trips  3  share 100.00  avg_fare 20.00
--     Brooklyn     2025-02  JFK            trips  1  share  50.00  avg_fare 20.00
--     Brooklyn     2025-02  Standard rate  trips  1  share  50.00  avg_fare 10.00
--     Manhattan    2025-01  Standard rate  trips 15  share  93.75  avg_fare 17.14
--     Manhattan    2025-01  JFK            trips  1  share   6.25  avg_fare 30.00
--     Manhattan    2025-02  Standard rate  trips  4  share 100.00  avg_fare 15.00
--     Manhattan    2025-12  Standard rate  trips  2  share 100.00  avg_fare 25.00
--     Not recorded 2025-01  Standard rate  trips  1  share 100.00  avg_fare 10.00
--     Not recorded 2025-02  Not recorded   trips  1  share 100.00  avg_fare 20.00
--     Queens       2025-01  Standard rate  trips  6  share  85.71  avg_fare 14.00
--     Queens       2025-01  JFK            trips  1  share  14.29  avg_fare 30.00
--     Queens       2025-02  Standard rate  trips  2  share 100.00  avg_fare 30.00
--   (Manhattan 2025-01 Standard: fares 240 over 14, since Flex #27 has no fare; 15 of 16 trips.
--    Queens 2025-01 Standard: fares 70 over 5, since Flex #28 has no fare; #33 has fare 0; 6 of 7 trips.)
--   level year, no filters:
--     Brooklyn     2025  Standard rate  trips  4  share  80.00  avg_fare 17.50
--     Brooklyn     2025  JFK            trips  1  share  20.00  avg_fare 20.00
--     Manhattan    2025  Standard rate  trips 21  share  95.45  avg_fare 17.50  (fares 350 over 20)
--     Manhattan    2025  JFK            trips  1  share   4.55  avg_fare 30.00
--     Not recorded 2025  Not recorded   trips  1  share  50.00  avg_fare 20.00
--     Not recorded 2025  Standard rate  trips  1  share  50.00  avg_fare 10.00
--     Queens       2025  Standard rate  trips  8  share  88.89  avg_fare 18.57  (fares 130 over 7)
--     Queens       2025  JFK            trips  1  share  11.11  avg_fare 30.00
--   date_from 2025-02-01, date_to 2025-02-28, level month:
--     Brooklyn     2025-02  JFK            trips 1  share  50.00  avg_fare 20.00
--     Brooklyn     2025-02  Standard rate  trips 1  share  50.00  avg_fare 10.00
--     Manhattan    2025-02  Standard rate  trips 4  share 100.00  avg_fare 15.00
--     Not recorded 2025-02  Not recorded   trips 1  share 100.00  avg_fare 20.00
--     Queens       2025-02  Standard rate  trips 2  share 100.00  avg_fare 30.00
--   payment_type = 2 (Cash: #4 #7 #11 #12 #18 #24 #38), level month (shares are of cash trips only):
--     Brooklyn     2025-01  Standard rate  trips 3  share 100.00  avg_fare 20.00
--     Manhattan    2025-01  Standard rate  trips 3  share 100.00  avg_fare 13.33
--     Queens       2025-02  Standard rate  trips 1  share 100.00  avg_fare 30.00
--   borough = Manhattan, vendor = 1, level month:
--     Manhattan    2025-01  Standard rate  trips 7  share  87.50  avg_fare 15.71
--     Manhattan    2025-01  JFK            trips 1  share  12.50  avg_fare 30.00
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
    (20251231, 12, 20251231, 12, 12, 12, 2, 1, 1, 1, 1, 2.00, 600, 20, 4, 24),   -- #34
    -- weekend trips
    (20250118, 10, 20250118, 10, 4,  4,  1, 1, 1, 1, 1, 1.00, 600, 20, 2, 22),   -- #35 Saturday, card, 10% tip
    (20250118, 10, 20250118, 10, 4,  4,  2, 1, 1, 1, 1, 2.00, 600, 30, 3, 33),   -- #36 Saturday, card, 10% tip
    (20250119, 14, 20250119, 14, 7,  7,  1, 1, 1, 1, 1, 1.00, 600, 10, 3, 13),   -- #37 Sunday, card, 30% tip
    (20250118, 10, 20250118, 10, 12, 12, 1, 1, 2, 1, 1, 1.00, 600, 10, 0, 10);   -- #38 Saturday, cash
