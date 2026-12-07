#!/bin/sh
# Poller for the "deep reasoning" variant of the Qwen4 programs set.
# Rebuilds tables, commits, pushes and reports once when the run is done.
set -u
cd "$(dirname "$0")/.." || exit 1
OUT="results/Qwen4-35B-A3B-UD-Q4_K_XL-xhigh"
MARK="results/.qwen4_xhigh_reported"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

pgrep -f "Qwen4-35B-A3B-UD-Q4_K_XL-xhigh/programs_v4_32k.json" >/dev/null 2>&1 && exit 0
[ -f "$OUT/programs_v4_32k.json" ] || exit 0
if [ -f "$MARK" ] && [ "$MARK" -nt "$OUT/programs_v4_32k.json" ]; then exit 0; fi

python3 scripts/build_model_series.py >/dev/null 2>&1
python3 scripts/build_task_tables.py >/dev/null 2>&1
python3 scripts/build_perf_tables.py >/dev/null 2>&1
python3 scripts/sync_readme.py >/dev/null 2>&1

row=$(grep -m1 'Qwen4-35B-A3B-UD-Q4_K_XL-xhigh' README.md || true)
base=$(grep -m1 '^| Qwen4-35B-A3B-UD-Q4_K_XL ' README.md || true)
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Qwen4 programs with an explicit deep-reasoning prompt (separate row)" || true
git push -q || true
touch "$MARK"

"$CLI" message send --channel telegram --target "$TARGET" --message \
"🧠 Qwen4: прогон программ с усиленным рассуждением закончен.

$row

Для сравнения, обычный режим:
$base" >/dev/null 2>&1
