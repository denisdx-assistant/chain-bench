#!/bin/sh
# Wait for the Muse-1.5-NVFP4 series, then build tables, commit, push and report once.
set -u
cd "$(dirname "$0")/.." || exit 1
FOLDER="Muse-1.5-NVFP4"
OUT="results/$FOLDER"
MARK="results/.muse_series_reported"
LOCK="results/.muse_series_finish.lock"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

[ -f "$MARK" ] && exit 0
if pgrep -f "run_series_muse_nvfp4.sh" >/dev/null 2>&1; then exit 0; fi
[ -f "$OUT/programs_v4_64k.json" ] || exit 0
if ! mkdir "$LOCK" 2>/dev/null; then exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM

python3 scripts/build_model_series.py >/dev/null 2>&1
python3 scripts/build_task_tables.py >/dev/null 2>&1
python3 scripts/build_perf_tables.py >/dev/null 2>&1
python3 scripts/sync_readme.py >/dev/null 2>&1
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Muse-1.5-NVFP4 full series on the main host" || true
git push -q || true
touch "$MARK"
row=$(grep -m1 '^| Muse-1.5-NVFP4' README.md || true)
"$CLI" message send --channel telegram --target "$TARGET" --message \
"🧪 Muse-1.5-NVFP4: полный прогон завершён.

$row" >/dev/null 2>&1
