#!/bin/sh
# Когда probe Muse NVFP4 (2 потока, 1M) закончится — записать раздел в docs/speed.md,
# закоммитить, запушить, отчитаться в Telegram и сразу запустить повтор серии с 2 потоками.
set -u
cd "$(dirname "$0")/.." || exit 1
LOG="results/_speed/Muse-1.5-NVFP4-par2-1M.log"
JSON="results/_speed_uniq/Muse-1.5-NVFP4.json"
MARK="results/.muse_nvfp4_par2_reported"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"
[ -f "$MARK" ] && exit 0
grep -q "ИТОГ" "$LOG" 2>/dev/null || exit 0
[ -f "$JSON" ] || exit 0
python3 scripts/report_muse_par2.py >/dev/null 2>&1 || exit 1
git add docs/speed.md scripts/report_muse_par2.py scripts/probe_parallel.py \
        scripts/run_programs_parallel.py scripts/run_series_muse_nvfp4_par2.sh \
        scripts/finish_muse_nvfp4_par2_series.sh scripts/update_conclusions_muse_rerun.py
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Muse-1.5-NVFP4 two clients at 1M context" || true
git push -q || true
touch "$MARK"
line=$(grep -E '^Aggregate|^\| [01] ' docs/speed.md | tail -4 || true)
"$CLI" message send --channel telegram --target "$TARGET" --message "🧪 Muse-1.5-NVFP4, два одновременных запроса на 1M:

$line

Следом запускаю повтор полной серии с 2 потоками (результаты усреднятся с первым прогоном)." >/dev/null 2>&1
nohup sh scripts/run_series_muse_nvfp4_par2.sh > results/_speed/muse_nvfp4_par2_series.log 2>&1 &
