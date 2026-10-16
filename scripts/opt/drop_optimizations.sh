#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

echo "Dropping the covering indexes and summary tables (schema/drop_optimizations.sql)"
uv run python scripts/opt/tools.py drop all
echo "Done. The database is back to the original tables only."
