#!/bin/sh
# Full series for Qwen4-35B-A3B-UD-Q4_K_XL on aidir 110.
# Kept separate from run_series_model.sh because that one talks to the 111 router via
# `local-only`, while this model lives on 110 and must be addressed by its own id.
set -u
cd "$(dirname "$0")/.." || exit 1
MODEL_ID="qwen4-35b-a3b-ud-q4_k_xl"
FOLDER="Qwen4-35B-A3B-UD-Q4_K_XL"
# Serving context is still small; the caller passes the budget that actually fit in the smoke
# run, and file names carry it so rows with different budgets are never mixed.
PBUDGET="${1:-32000}"
TAG="32k"; [ "$PBUDGET" = "16000" ] && TAG="16k"
# Второй прогон для усреднения идёт с суффиксом, файлы не перезаписываются.
SUF="${2:-}"
export CHAIN_BENCH_ENDPOINT="http://192.168.1.110:21434"

LOCK="results/.series.lock"
if ! mkdir "$LOCK" 2>/dev/null; then echo "another series holds $LOCK, exit"; exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM

OUT="results/$FOLDER"
mkdir -p "$OUT"

# Reasoning model: 16k truncates the thinking and would measure the budget, not the model.
# 32k matches the Flash-Next profile so rows stay comparable; timeout is generous because
# every answer also carries reasoning tokens.
COMMON="--model $MODEL_ID --max-tokens $PBUDGET --timeout 900 --temp -1 --fp 0 --pp 0"

run_chains() {
  f="$OUT/$1"
  if [ -f "$f" ]; then echo "skip $1"; return 0; fi
  echo "=== $(date '+%H:%M') start $1 ($3)"
  python3 -u scripts/run_chains_guarded.py --dataset "$2" $COMMON --out "$f" > "${f%.json}.log" 2>&1
  echo "=== $(date '+%H:%M') done  $1 -> $(tail -1 "${f%.json}.log")"
}

run_programs() {
  f="$OUT/programs_v4_${TAG}${SUF}.json"
  if [ -f "$f" ]; then echo "skip programs"; return 0; fi
  echo "=== $(date '+%H:%M') start programs"
  python3 -u scripts/run_frozen_guarded.py --dir datasets/programs/v4 $COMMON --out "$f" > "${f%.json}.log" 2>&1
  echo "=== $(date '+%H:%M') done  programs -> $(tail -1 "${f%.json}.log")"
}

for L in ru en zh; do
  run_chains "chains_${L}_20k_${TAG}${SUF}.json" "datasets/chains/$L/dataset_20k_17tasks.json" "full 17 $L"
done
for L in ru en zh; do
  run_chains "chains_${L}_20k_${TAG}_8tasks${SUF}.json" "datasets/chains/$L/dataset_20k_8tasks.json" "subset 8 $L"
done
run_programs
echo "=== $(date '+%H:%M') series finished"
