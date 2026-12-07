#!/bin/sh
# Poller: when the Qwen4 repeat series is done, rebuild tables, commit, push and report once.
# Runs every 5 minutes; exits immediately while the series is still running, and stays silent
# after it has reported (marker file). No long waits, so runs never stack.
set -u
cd "$(dirname "$0")/.." || exit 1
OUT="results/Qwen4-35B-A3B-UD-Q4_K_XL"
MARK="results/.qwen4_rerun_reported"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

pgrep -f "run_series_qwen4.sh 32000 _rerun" >/dev/null 2>&1 && exit 0
[ -f "$OUT/programs_v4_32k_rerun.json" ] || exit 0
if [ -f "$MARK" ] && [ "$MARK" -nt "$OUT/programs_v4_32k_rerun.json" ]; then exit 0; fi

python3 scripts/build_model_series.py >/dev/null 2>&1
python3 scripts/build_task_tables.py >/dev/null 2>&1
python3 scripts/build_perf_tables.py >/dev/null 2>&1
python3 scripts/sync_readme.py >/dev/null 2>&1

row=$(grep -m1 '^| Qwen4-35B-A3B-UD-Q4_K_XL' README.md || true)
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Qwen4 repeat run; tables averaged over two series" || true
git push -q || true
touch "$MARK"

"$CLI" message send --channel telegram --target "$TARGET" --message \
"🧪 Qwen4: второй прогон закончен, таблицы усреднены по двум сериям.

$row" >/dev/null 2>&1
