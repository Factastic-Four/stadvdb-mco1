#!/usr/bin/env bash
set -euo pipefail

LABEL="${LABEL:-baseline44m}"
cd "$(dirname "$0")/../.."

if [ ! -f .env ]; then
  echo ".env not found"
  exit 1
fi
set -a
. ./.env
set +a

if [ "${1:-}" = "--reload" ]; then
  uv run python -m mco1.setup --full
fi

uv run python - <<'EOF'
import os
import psycopg

with psycopg.connect(os.environ["DATABASE_URL"]) as connection:
    rows = connection.execute("SELECT COUNT(*) FROM warehouse.fact_trip").fetchone()
    print(f"fact_trip rows: {rows[0] if rows else 0:,}")
EOF

uv run python tests/bench.py --label "$LABEL-warm-default"

uv run python tests/bench.py --label "$LABEL-warm-month" \
  --filter date_from=2025-03-01 \
  --filter date_to=2025-03-31 \
  --filter borough=Manhattan

uv run python notes/bench/cold_bench.py --label "$LABEL-cold"

mkdir -p notes/bench/plans
LABEL="$LABEL" uv run python - <<'EOF'
import asyncio
import os

import psycopg

from mco1.api.queries import cardtip, rateshare, rollup

LABEL = os.environ["LABEL"]
QUERIES = {
    "cardtip": cardtip.build_cardtip(cardtip.DEFAULT_LEVEL, {}),
    "rollup": rollup.build_rollup(rollup.DEFAULT_LEVEL, {}),
    "rate_share": rateshare.build_rateshare(rateshare.DEFAULT_LEVEL, {}),
}


async def main() -> None:
    async with await psycopg.AsyncConnection.connect(
        os.environ["DATABASE_URL"], autocommit=True
    ) as connection:
        for name, (query, parameters) in QUERIES.items():
            cursor = await connection.execute(
                "EXPLAIN (ANALYZE, BUFFERS) " + query, parameters
            )
            lines = [row[0] for row in await cursor.fetchall()]
            path = f"notes/bench/plans/{LABEL}_{name}.txt"
            with open(path, "w") as file:
                file.write("\n".join(lines) + "\n")
            print(f"wrote {path}")


asyncio.run(main())
EOF

echo "done: results in notes/bench/raw and notes/bench/plans"
