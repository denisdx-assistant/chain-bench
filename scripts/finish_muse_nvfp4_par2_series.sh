#!/bin/sh
# Wait for the 2-worker repeat of the Muse-1.5-NVFP4 series, rebuild the averaged tables,
# commit, push and report once.
set -u
cd "$(dirname "$0")/.." || exit 1
OUT="results/Muse-1.5-NVFP4"
SLOG="results/_speed/muse_nvfp4_par2_series.log"
MARK="results/.muse_nvfp4_par2_series_reported"
LOCK="results/.muse_nvfp4_par2_series_finish.lock"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

[ -f "$MARK" ] && exit 0
if pgrep -f "run_series_muse_nvfp4_par2.sh" >/dev/null 2>&1; then exit 0; fi
[ -f "$OUT/programs_v4_64k_rerun.json" ] || exit 0
grep -q "SERIES COMPLETE" "$SLOG" 2>/dev/null || exit 0
if ! mkdir "$LOCK" 2>/dev/null; then exit 0; fi
trap 'rmdir "$LOCK" 2>/dev/null' EXIT INT TERM

python3 scripts/build_model_series.py >/dev/null 2>&1
python3 scripts/build_task_tables.py >/dev/null 2>&1
python3 scripts/build_perf_tables.py >/dev/null 2>&1
python3 scripts/sync_readme.py >/dev/null 2>&1
python3 scripts/update_conclusions_muse_rerun.py >/dev/null 2>&1 || true
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Muse-1.5-NVFP4 series repeated with 2 workers, averaged with the first" || true
git push -q || true
touch "$MARK"
row=$(grep -m1 'Muse-1.5-NVFP4' README.md || true)
wall=$(python3 - "$SLOG" <<'PY'
import re,sys
t=open(sys.argv[1],encoding='utf-8',errors='replace').read()
a=re.search(r'=== (\d\d):(\d\d) start',t); b=re.search(r'=== (\d\d):(\d\d) SERIES COMPLETE',t)
if a and b:
    x=int(a.group(1))*60+int(a.group(2)); y=int(b.group(1))*60+int(b.group(2))
    if y<x: y+=24*60
    print("%dm%02ds" % ((y-x)//60,(y-x)%60))
PY
)
"$CLI" message send --channel telegram --target "$TARGET" --message "🧪 Muse-1.5-NVFP4: повтор серии с 2 потоками завершён (стена $wall), цифры усреднены с первым прогоном.

$row" >/dev/null 2>&1
