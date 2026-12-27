#!/bin/sh
# Second full series for Muse-1.5-NVFP4, now with two tasks in flight (workers=2).
# Each task is slower, aggregate throughput should be higher; results are written as
# *_rerun files so the tables average them with the first series.
# 64k answer budget, same shape as the first series.
set -u
cd "$(dirname "$0")/.." || exit 1
FOLDER="Muse-1.5-NVFP4"
LOCK="results/.series.lock"
if ! mkdir "$LOCK" 2>/dev/null; then echo "another series holds $LOCK, exit"; exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM
OUT="results/$FOLDER"
mkdir -p "$OUT"
COMMON="--model local-only --max-tokens 64000 --timeout 1800 --temp -1 --fp 0 --pp 0"
TAG="64k"
WORKERS=2
run_chains() {
  f="$OUT/$1"
  if [ -f "$f" ]; then echo "skip $1"; return 0; fi
  echo "=== $(date '+%H:%M') start $1 ($3), workers $WORKERS"
  python3 -u scripts/run_chains_parallel.py --dataset "$2" $COMMON --workers "$WORKERS" \
    --out "$f" > "${f%.json}.log" 2>&1
  echo "=== $(date '+%H:%M') done  $1 -> $(tail -2 "${f%.json}.log" | head -1)"
}
run_programs() {
  f="$OUT/programs_v4_${TAG}_rerun.json"
  if [ -f "$f" ]; then echo "skip programs"; return 0; fi
  echo "=== $(date '+%H:%M') start programs, workers $WORKERS"
  python3 -u scripts/run_programs_parallel.py --dir datasets/programs/v4 $COMMON \
    --workers "$WORKERS" --out "$f" > "${f%.json}.log" 2>&1
  echo "=== $(date '+%H:%M') done  programs -> $(tail -2 "${f%.json}.log" | head -1)"
}
for L in ru en zh; do run_chains "chains_${L}_20k_${TAG}_rerun.json" "datasets/chains/$L/dataset_20k_17tasks.json" "full 17 $L"; done
for L in ru en zh; do run_chains "chains_${L}_20k_${TAG}_8tasks_rerun.json" "datasets/chains/$L/dataset_20k_8tasks.json" "subset 8 $L"; done
run_programs
echo "=== $(date '+%H:%M') SERIES COMPLETE $FOLDER (2 workers)"
