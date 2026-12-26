#!/bin/sh
# Когда probe Muse NVFP4 допишет JSON — пересобрать speed-таблицу, закоммитить и отчитаться один раз.
set -u
cd "$(dirname "$0")/.." || exit 1
LOG="results/_speed/Muse-1.5-NVFP4.log"
JSON="results/_speed/Muse-1.5-NVFP4.json"
MARK="results/.muse_speed_reported"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

[ -f "$MARK" ] && exit 0
grep -q "записано" "$LOG" 2>/dev/null || exit 0
[ -f "$JSON" ] || exit 0

python3 scripts/build_speed_table.py >/dev/null 2>&1 || true
python3 scripts/update_speed_doc.py >/dev/null 2>&1 || true
git add -A
git -c user.name="denisdx-assistant" -c user.email="denis.dmitriev.hk@gmail.com" \
  commit -q -m "data: Muse-1.5-NVFP4 speed probe" || true
git push -q || true
touch "$MARK"
row=$(grep -m1 'Muse-1.5-NVFP4' docs/speed.md || true)
"$CLI" message send --channel telegram --target "$TARGET" --message "🧪 Muse-1.5-NVFP4: замер скорости готов.

$row" >/dev/null 2>&1
