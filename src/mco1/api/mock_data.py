# Fixed fake rows for MCO1_MOCK=1. MOCK_ROWS[report_id][level] is a list of tuples
# in the column order of that report and level (see "columns" in reports.py).
# Use numbers from the hand-made sample in tests/fixtures/sample_trips.sql, so the
# mock looks like real data. Empty until the reports are chosen. Example:
#
# MOCK_ROWS = {
#     "example": {
#         "borough": [("Manhattan", 19), ("Queens", 8)],
#     },
# }
MOCK_ROWS: dict[str, dict[str, list[tuple]]] = {}
