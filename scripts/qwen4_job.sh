#!/bin/sh
# One-shot preparation+run for Qwen4-35B-A3B-UD-Q4_K_XL (aidir 110).
# Preflight: the model must answer, and one real chain task must finish inside the budget —
# otherwise the series would burn hours measuring a broken route. Then the full series runs
# and sends one short summary. Nothing is sent when the run is skipped at preflight only if
# the model is absent — that is a real blocker and Denis wants to know.
set -u
cd "$(dirname "$0")/.." || exit 1
API="${CHAIN_BENCH_ENDPOINT:-http://192.168.1.110:21434}"
export CHAIN_BENCH_ENDPOINT="$API"
TARGET="telegram:208314133"
CLI="/usr/local/bin/openclaw"

say() {
  "$CLI" message send --channel telegram --target "$TARGET" --message "$1" >/dev/null 2>&1 || true
}

# 110 — рабочая машина, её выключают на ночь. Ждём появления модели до 4 часов,
# и только потом начинаем: иначе серия просто не стартует в 09:00.
waited=0
while :; do
  code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$API/v1/models/qwen4-35b-a3b-ud-q4_k_xl")
  [ "$code" = "200" ] && break
  if [ "$waited" -ge 14400 ]; then
    say "⚠️ Qwen4: модель не появилась на $API за 4 часа (HTTP $code). Прогон не начат."
    exit 2
  fi
  sleep 600
  waited=$((waited + 600))
done

OUT="results/Qwen4-35B-A3B-UD-Q4_K_XL"
mkdir -p "$OUT"

# Smoke: one real chain task at the working budget. A truncated or empty answer here means
# the budget or the route is wrong, and the full series should not start.
smoke_run() {
  python3 -u scripts/run_chains_guarded.py \
    --dataset datasets/chains/ru/dataset_20k_17tasks.json \
    --model qwen4-35b-a3b-ud-q4_k_xl --max-tokens "$1" --timeout 1500 \
    --temp -1 --fp 0 --pp 0 --ids 1 \
    --out "$OUT/smoke_chain_ru_$1.json" > "$OUT/smoke_chain_ru_$1.log" 2>&1
}

BUDGET=32000
smoke_run $BUDGET; smoke=$?
if [ $smoke -ne 0 ]; then
  # Контекст пока маленький: если 32k бюджета не влезли, пробуем 16k, но об этом сообщаем.
  BUDGET=16000
  smoke_run $BUDGET; smoke=$?
  [ $smoke -eq 0 ] && say "ℹ️ Qwen4: 32k не влезли в текущий контекст, серия пойдёт с бюджетом 16k."
fi
if [ $smoke -ne 0 ]; then
  say "⚠️ Qwen4: smoke-задача не прошла ни на 32k, ни на 16k. Полную серию не запускаю, смотри $OUT/smoke_chain_ru_*.log"
  exit 3
fi

sh scripts/run_series_qwen4.sh "$BUDGET" >> "$OUT/series.log" 2>&1
rc=$?

count() { ls "$OUT"/*.json 2>/dev/null | wc -l | tr -d ' '; }
say "🧪 Qwen4-35B-A3B-UD-Q4_K_XL: серия завершена (код $rc). Файлов результатов: $(count). Логи: $OUT/series.log"
exit $rc
