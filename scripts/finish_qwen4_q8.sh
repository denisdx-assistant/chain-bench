#!/bin/sh
# Finish the Qwen4-35B-A3B Q8 series: wait for it, build tables, run the speed probe, report once.
# Runs as a command job every 10 minutes; each run continues from where the marker says.
set -u
cd "$(dirname "$0")/.." || exit 1
FOLDER="Qwen4-35B-A3B-UD-Q8_K_XL"
OUT="results/$FOLDER"
MARK="results/.qwen4_q8_reported"
STAGE="results/.qwen4_q8_stage"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

if [ -f "$MARK" ]; then exit 0; fi
LOCK="results/.qwen4_q8_finish.lock"
if ! mkdir "$LOCK" 2>/dev/null; then exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM
if pgrep -f "run_series_qwen4_q8.sh" >/dev/null 2>&1; then exit 0; fi
[ -f "$OUT/programs_v4_32k.json" ] || exit 0

stage=$(cat "$STAGE" 2>/dev/null || echo 0)

if [ "$stage" -lt 1 ]; then
  python3 scripts/build_model_series.py >/dev/null 2>&1
  python3 scripts/build_task_tables.py >/dev/null 2>&1
  python3 scripts/build_perf_tables.py >/dev/null 2>&1
  python3 scripts/sync_readme.py >/dev/null 2>&1
  git add -A
  git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
    commit -q -m "data: Qwen4-35B-A3B-UD-Q8_K_XL full series on the main host" || true
  git push -q || true
  echo 1 > "$STAGE"
fi

if [ "$stage" -lt 2 ]; then
  if [ ! -f "results/_speed/$FOLDER.json" ]; then
    timeout 3600 python3 -u scripts/speed_probe.py --model local-only \
      --sizes 250k,500k,1000k --label "$FOLDER" --max-tokens 16000 \
      > "results/_speed/$FOLDER.log" 2>&1 || true
  fi
  echo 2 > "$STAGE"
fi

# rebuild speed docs and report once
python3 scripts/build_speed_table.py >/dev/null 2>&1 || true
python3 scripts/update_speed_doc.py >/dev/null 2>&1 || true
python3 scripts/build_task_tables.py >/dev/null 2>&1
python3 scripts/sync_readme.py >/dev/null 2>&1
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Qwen4 Q8 speed probe and tables" || true
git push -q || true
touch "$MARK"

row=$(grep -m1 '^| Qwen4-35B-A3B-UD-Q8_K_XL' README.md || true)
"$CLI" message send --channel telegram --target "$TARGET" --message \
"🧪 Qwen4-35B-A3B-UD-Q8_K_XL: серия и замер скоростей готовы.

$row" >/dev/null 2>&1
