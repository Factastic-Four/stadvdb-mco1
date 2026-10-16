#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/../.."

STAGE="all"
DRY_RUN=0
QUICK=0
QUICK_FLAG=""
ALLOW_SETTINGS_FLAG=""
LOG="notes/bench/run_all.log"
TOOLS="uv run python scripts/opt/tools.py"
RAW="notes/bench/raw"
PROOFS="notes/bench/proofs"
FILTER_MONTH="--filter date_from=2025-03-01 --filter date_to=2025-03-31 --filter borough=Manhattan"

usage() {
  echo "usage: scripts/opt/run_all.sh [--stage 1|2|3] [--quick] [--allow-settings] [--dry-run]"
  echo "  --allow-settings: run even if Postgres settings differ from the baseline defaults"
  echo "  --quick: 1 warm-up, 3 timed runs, 2 filter sets (none, Manhattan + March)"
  echo "  no --stage runs stages 1, 2 and 3 in order"
}

while [ $# -gt 0 ]; do
  case "$1" in
    --stage)
      STAGE="${2:-}"
      case "$STAGE" in 1 | 2 | 3) ;; *) usage; exit 2 ;; esac
      shift 2
      ;;
    --quick)
      QUICK=1
      QUICK_FLAG="--quick"
      shift
      ;;
    --allow-settings)
      ALLOW_SETTINGS_FLAG="--allow-settings"
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      usage
      exit 2
      ;;
  esac
done

estimate() {
  local low=0
  local high=0
  local stage
  for stage in 1 2 3; do
    if wants "$stage"; then
      if [ "$QUICK" = 1 ]; then
        case "$stage" in 1) low=$((low + 12)); high=$((high + 20)) ;; 2) low=$((low + 15)); high=$((high + 25)) ;; 3) low=$((low + 15)); high=$((high + 30)) ;; esac
      else
        case "$stage" in 1) low=$((low + 30)); high=$((high + 45)) ;; 2) low=$((low + 35)); high=$((high + 55)) ;; 3) low=$((low + 35)); high=$((high + 55)) ;; esac
      fi
    fi
  done
  echo "Estimated time: ${low} to ${high} minutes (see scripts/opt/README.md for the basis)"
}

wants() {
  [ "$STAGE" = "all" ] || [ "$STAGE" = "$1" ]
}

stamp() {
  date '+%Y-%m-%d %H:%M:%S'
}

step() {
  echo
  echo "[$(stamp)] $*"
}

run() {
  if [ "$DRY_RUN" = 1 ]; then
    echo "    would run: $*"
  else
    "$@"
  fi
}

if [ "$DRY_RUN" = 0 ]; then
  mkdir -p notes/bench "$RAW" "$PROOFS" notes/bench/plans
  exec > >(tee -a "$LOG") 2>&1
fi

if [ "$DRY_RUN" = 0 ]; then
  for tool in uv docker; do
    if ! command -v "$tool" >/dev/null 2>&1; then
      echo "ERROR: $tool is not on PATH. See scripts/opt/PC_SETUP.md." >&2
      exit 1
    fi
  done
fi

SECONDS=0
if [ "$DRY_RUN" = 1 ]; then
  echo "DRY RUN: nothing below is executed, no log is written"
fi
MODE="full (5 timed runs, 3 filter sets)"
if [ "$QUICK" = 1 ]; then
  MODE="QUICK (3 timed runs, 2 filter sets: none, Manhattan + March)"
fi
echo "run_all.sh: stage=$STAGE, mode=$MODE, started $(stamp)"
echo "EXCEPT proofs always cover all 3 filter sets (none, Manhattan + card, Manhattan + March)"
estimate

step "Step a: environment check (only mco1-db may be running)"
run $TOOLS check-env $ALLOW_SETTINGS_FLAG

bench() {
  local stage="$1"
  local version="$2"
  if [ "$QUICK" = 1 ]; then
    step "Stage $stage bench (quick): original vs $version, none and Manhattan + March, 1 warm-up, 3 runs"
    run uv run python -u tests/bench.py --quick --interleave --versions "original,$version" \
      --label "opt1_s${stage}_quick" --out-dir "$RAW"
    return
  fi
  step "Stage $stage bench: original vs $version, default sets (none, Manhattan+card)"
  run uv run python -u tests/bench.py --interleave --versions "original,$version" \
    --label "opt1_s${stage}_default" --out-dir "$RAW"
  step "Stage $stage bench: original vs $version, Manhattan + March"
  # shellcheck disable=SC2086
  run uv run python -u tests/bench.py --interleave --versions "original,$version" \
    --label "opt1_s${stage}_month" --out-dir "$RAW" $FILTER_MONTH
}

proof() {
  local version="$1"
  step "EXCEPT proof: original vs $version, every report, level and filter set"
  if [ "$DRY_RUN" = 1 ]; then
    echo "    would run: uv run python -u notes/bench/compare_versions.py $version | tee $PROOFS/opt1_${version}_except.txt"
  else
    uv run python -u notes/bench/compare_versions.py "$version" | tee "$PROOFS/opt1_${version}_except.txt"
  fi
}

plans() {
  local stage="$1"
  shift
  step "Stage $stage plans: EXPLAIN (ANALYZE, BUFFERS) for original and $*"
  for version in original "$@"; do
    run uv run python notes/bench/save_plans.py "$version" --tag "s${stage}"
  done
}

if wants 1; then
  step "Stage 1 setup: remove indexes and summary tables so the tables are bare"
  run $TOOLS drop all
  proof rewrite
  bench 1 rewrite
  plans 1 rewrite
  step "Stage 1: collect the rows"
  run $TOOLS collect 1 $QUICK_FLAG
fi

if wants 2; then
  step "Stage 2 setup: build covering indexes from schema/optimizations.sql (timed, sized)"
  run $TOOLS drop all
  run $TOOLS apply-indexes
  proof index
  bench 2 index
  plans 2 index
  step "Stage 2: collect the rows"
  run $TOOLS collect 2 $QUICK_FLAG
fi

if wants 3; then
  step "Stage 3 setup: drop the indexes, build summary tables A, then B and C (stops if B > 15M rows)"
  run $TOOLS drop all
  run $TOOLS build-views
  proof mv
  bench 3 mv
  plans 3 mv
  step "Stage 3: collect the rows"
  run $TOOLS collect 3 $QUICK_FLAG
fi

if wants 1; then
  step "Step e: write notes/bench/baseline_final/ from the original rows"
  run $TOOLS baseline-final $QUICK_FLAG
fi

step "Step f: build notes/bench/final_table.md"
run $TOOLS final-table

step "Done in ${SECONDS}s"
estimate
if [ "$DRY_RUN" = 0 ]; then
  echo "State left behind: summary tables present if stage 3 ran, no indexes."
  echo "Reset with: scripts/opt/drop_optimizations.sh"
fi
