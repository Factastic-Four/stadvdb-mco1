# Fixed fake rows for MCO1_MOCK=1. MOCK_ROWS[report_id][level] is a list of tuples
# in the column order of that report and level (see "columns" in reports.py).
# Use numbers from the hand-made sample in tests/fixtures/sample_trips.sql, so the
# mock looks like real data.
def _pivot_row(label: str, counts: dict[int, int], key: int | None = None) -> tuple:
    hours = [counts.get(hour, 0) for hour in range(24)]
    keys = () if key is None else (key,)
    return (label, *keys, *hours, sum(hours))


MOCK_ROWS: dict[str, dict[str, list[tuple]]] = {
    "drilldown": {
        "borough": [
            ("Manhattan", 22, 18.10, 15.00),
            ("Queens", 9, 20.00, 15.00),
            ("Brooklyn", 5, 18.00, 6.67),
            ("Not recorded", 2, 15.00, 6.67),
        ],
        "zone": [
            ("Alphabet City", 4, 13, 19.17, 15.19),
            ("Battery Park", 12, 9, 16.67, 14.67),
        ],
        "hour": [
            (8, 8, 17.14, 15.00),
            (9, 2, 15.00, 20.00),
            (10, 2, 25.00, 10.00),
            (23, 1, 30.00, 20.00),
        ],
    },
    "pivot": {
        "zone": [
            _pivot_row("Alphabet City", {8: 8, 9: 2, 10: 2, 23: 1}, 4),
            _pivot_row("Astoria", {8: 2, 9: 1, 14: 1, 17: 5}, 7),
            _pivot_row("Battery Park", {0: 2, 8: 1, 9: 2, 10: 1, 12: 1, 22: 2}, 12),
            _pivot_row("Boerum Hill", {17: 4, 22: 1}, 25),
            _pivot_row("Not recorded", {8: 1, 17: 1}, -1),
        ],
        "borough": [
            _pivot_row("Manhattan", {0: 2, 8: 9, 9: 4, 10: 3, 12: 1, 22: 2, 23: 1}),
            _pivot_row("Queens", {8: 2, 9: 1, 14: 1, 17: 5}),
            _pivot_row("Brooklyn", {17: 4, 22: 1}),
            _pivot_row("Not recorded", {8: 1, 17: 1}),
        ],
    },
    "rollup": {
        "year": [
            ("year", "2025", 38, 818.00),
            ("grand_total", "All years", 38, 818.00),
        ],
        "month": [
            ("month", "2025-01", 27, 564.00),
            ("month", "2025-02", 9, 194.00),
            ("month", "2025-12", 2, 60.00),
            ("year_total", "2025", 38, 818.00),
            ("grand_total", "All years", 38, 818.00),
        ],
        "day": [
            ("day", "2025-01-15", 16, 328.00),
            ("day", "2025-01-16", 7, 158.00),
            ("day", "2025-01-18", 3, 65.00),
            ("day", "2025-01-19", 1, 13.00),
            ("month_total", "2025-01", 27, 564.00),
            ("day", "2025-02-10", 9, 194.00),
            ("month_total", "2025-02", 9, 194.00),
            ("day", "2025-12-31", 2, 60.00),
            ("month_total", "2025-12", 2, 60.00),
            ("year_total", "2025", 38, 818.00),
            ("grand_total", "All years", 38, 818.00),
        ],
    },
    "cardtip": {
        "borough_daytype": [
            ("borough_daytype", "Brooklyn", "Weekday", 2, 6.00, 20.00),
            ("borough_total", "Brooklyn", "All days", 2, 6.00, 20.00),
            ("borough_daytype", "Manhattan", "Weekday", 16, 58.00, 20.00),
            ("borough_daytype", "Manhattan", "Weekend", 2, 5.00, 10.00),
            ("borough_total", "Manhattan", "All days", 18, 63.00, 18.53),
            ("borough_daytype", "Not recorded", "Weekday", 1, 2.00, 20.00),
            ("borough_total", "Not recorded", "All days", 1, 2.00, 20.00),
            ("borough_daytype", "Queens", "Weekday", 5, 24.00, 20.00),
            ("borough_daytype", "Queens", "Weekend", 1, 3.00, 30.00),
            ("borough_total", "Queens", "All days", 6, 27.00, 20.77),
            ("daytype_total", "All boroughs", "Weekday", 24, 90.00, 20.00),
            ("daytype_total", "All boroughs", "Weekend", 3, 8.00, 13.33),
            ("grand_total", "All boroughs", "All days", 27, 98.00, 19.22),
        ],
    },
    "rate_share": {
        "month": [
            ("Brooklyn", "2025-01", "Standard rate", 3, 100.00, 20.00),
            ("Brooklyn", "2025-02", "JFK", 1, 50.00, 20.00),
            ("Brooklyn", "2025-02", "Standard rate", 1, 50.00, 10.00),
            ("Manhattan", "2025-01", "Standard rate", 15, 93.75, 17.14),
            ("Manhattan", "2025-01", "JFK", 1, 6.25, 30.00),
            ("Manhattan", "2025-02", "Standard rate", 4, 100.00, 15.00),
            ("Manhattan", "2025-12", "Standard rate", 2, 100.00, 25.00),
            ("Not recorded", "2025-01", "Standard rate", 1, 100.00, 10.00),
            ("Not recorded", "2025-02", "Not recorded", 1, 100.00, 20.00),
            ("Queens", "2025-01", "Standard rate", 6, 85.71, 14.00),
            ("Queens", "2025-01", "JFK", 1, 14.29, 30.00),
            ("Queens", "2025-02", "Standard rate", 2, 100.00, 30.00),
        ],
        "year": [
            ("Brooklyn", "2025", "Standard rate", 4, 80.00, 17.50),
            ("Brooklyn", "2025", "JFK", 1, 20.00, 20.00),
            ("Manhattan", "2025", "Standard rate", 21, 95.45, 17.50),
            ("Manhattan", "2025", "JFK", 1, 4.55, 30.00),
            ("Not recorded", "2025", "Not recorded", 1, 50.00, 20.00),
            ("Not recorded", "2025", "Standard rate", 1, 50.00, 10.00),
            ("Queens", "2025", "Standard rate", 8, 88.89, 18.57),
            ("Queens", "2025", "JFK", 1, 11.11, 30.00),
        ],
    },
}
