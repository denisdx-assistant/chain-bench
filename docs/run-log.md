# Run log

Chronological record of runs and calibration. Times are HKT (UTC+8). Model
names are exact. Scored results live in `results/<model>/`; this page keeps
context and conclusions.

| Date (HKT) | What | Model | Conditions | Result | Conclusion |
|---|---|---|---|---|---|
| 2026-11-03 | Stage 1: 24 tasks | Flash-Next IQ3_S | clean tasks, no noise | 24/24 | basic operations hold |
| 2026-11-03 | Stage 1: 24 tasks | Qwen3.8-27B-UD-Q6_K_XL | clean tasks, no noise | 24/24 | parity in accuracy |
| 2026-11-03 | Stage 2: 60 steps | Flash-Next IQ3_S | context ~20k, cache 99% | 60/60, 0 errors, 1.5 min | no degradation |
| 2026-11-03 | Stage 2: 60 steps | Qwen3.8-27B-UD-Q6_K_XL | context ~20k, cache 99% | 59/60, one 502 | possible glitch, needs retest |
| 2026-11-04 18:10 | Calibration (trial) | Qwen3.8-27B-UD-Q6_K_XL | max_tokens 700 and 3000 | almost all answers empty | budget too small: reasoning consumes it |
| 2026-11-04 18:25 | Calibration: dataset_20k | Qwen3.8-27B-UD-Q6_K_XL | max_tokens 6000 + retry | 6/6 without empties, one quality error (10 vs 6) | 6000 still tight, moved to 16k |
| 2026-11-04 18:37 | Calibration: dataset_20k | Qwen3.8-27B-UD-Q6_K_XL | max_tokens 16000, 126 KB, 300 noise lines | 10/17 (41% errors), no empties | close to the 50% target |
| 2026-11-04 18:49 | Batched run: all 17 in one request | Qwen3.8-27B-UD-Q6_K_XL | 129 KB, max_tokens 16000 | 4/17 (76% errors), 90 s | batching sharply reduces accuracy |
| 2026-11-04 18:52 | Test 2: 8 programs (easy) | Qwen3.8-27B-UD-Q6_K_XL | ops=8, comments=300, extras=100, traps=30 | 8/8 (0% errors) | too easy |
| 2026-11-04 19:10 | Test 2: v1 heavy | Qwen3.8-27B-UD-Q6_K_XL | ops=15, comments=800, extras=300, traps=80 | 7/8 (12% errors) | still easy |
| 2026-11-04 19:10 | Test 2: v2 control flow | Qwen3.8-27B-UD-Q6_K_XL | ops=12, comments=600, extras=200, traps=60 | 7/8 (12% errors) | next level needed |
| 2026-11-04 19:30 | Test 2: v3 nested | Qwen3.8-27B-UD-Q6_K_XL | ops=25, comments=1500, extras=500, traps=120 | 7/8 (12% errors) | still easy |
| 2026-11-04 20:00 | Noise sweep: 2 shapes × 3 levels | Qwen3.8-27B-UD-Q6_K_XL | low/mid/high | 6/6 (0% errors) | noise volume is not the lever |
| 2026-11-04 22:05 | Test 2: v4 × 5 programs | Qwen3.8-27B-UD-Q6_K_XL | ~106k tokens, ops=20, array + sum | 2/5 (60% errors) | target reached and exceeded |
| 2026-11-05 01:10 | Language series: test 1 | Qwen3.8-27B-UD-Q6_K_XL | 8 tasks per language, 3 documents | ru 4/8 (50%), en 4/8 (50%), zh 5/8 (38%) | language effect is small |
| 2026-11-05 01:20 | Test 2: v4 seeds 400–404 | Qwen3.8-27B-UD-Q6_K_XL | ~106k tokens, ops=20 | 5/5 (0% errors) | high variance between batches |
| 2026-11-05 01:36 | Test 2: v4 × 20 programs | Qwen3.8-27B-UD-Q6_K_XL | ~106k tokens, ops=20, seeds 300–319 | 11/20 (45% errors) | stable estimate, frozen for replay |
| 2026-11-05 02:20 | Test 1: full 17, one per request | Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S + YaRN 1M | max_tokens 65535, default sampling | 12/17 (29% errors) | comparable to Q6 at large budget |
| 2026-11-05 05:32 | Test 2: v4 × 20 programs | Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S + YaRN 1M | guarded, 32k, temp 0.3, freq/pres 0.3 | 3/20 (85% errors), loops 0, length 3 | failures are confident and wrong, not loops |
| 2026-11-05 12:54 | Test 2: v4 × 20 programs | Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S | guarded, 32k, temp 0.3, freq/pres 0.3, 262k no YaRN | 2/20 (90% errors), loops 0, length 2 | removing YaRN did not recover accuracy |
| 2026-11-06 12:15 | Context prefill, 261k / 512k / 1M | Qwen3.8-Flash-Next-UD-Q4_K_XL | full 1M context, one prompt per size | 1850.6 / 1758.2 / 1583.0 tok/s prefill; 141 / 291 / 631 s; generation 152.5 / 127.5 / 74.2 tok/s | prefill falls slowly with size; the model holds a full 1M prompt; word count not reached within 8192 tokens |
| 2026-11-06 12:46 | Context prefill, 261k / 512k / 1M | Qwen3.8-Flash-Next-UD-IQ4_XS | full 1M context, one prompt per size | 2410.8 / 2295.2 / 1988.9 tok/s prefill; 108 / 223 / 503 s | fastest of the tested models; prefill falls 17% from 261k to 1M |

## Observations

1. **An empty answer is not a wrong answer.** Counted separately.
2. **Routing changes.** Always record the resolved model id; `local-only` has
   pointed at different weights over time.
3. **Prefix cache** makes repeated questions over one document nearly free and
   inflates apparent speed.
4. **Concurrency limit** on the 27B model is 2; a third request waits and
   inflates measured latency.
5. **One loop was observed** before the guard existed: the model repeated a
   single noise block verbatim until the budget was exhausted. The guard,
   penalties and a moderate cap address it.
6. **A length cut without repetition** is a real under-budget case; it is
   retried at 4× budget and reported separately.

## Planned

- Re-run `Qwen3.8-27B-UD-Q6_K_XL` from scratch on host A (2×V100): full three-language
  chains, the 8-task subsets and the 20 programs, with the corrected scoring and the same
  configuration as the other models. Existing Q6 results stay in place until then; runs
  are append-only and will go to new files.

## 2026-11-06 — full series with corrected scoring

| Model | Chains ru / en / zh | Subsets 8 (ru/en/zh) | Programs | Note |
|---|---|---|---|---|
| Qwen3.8-27B-UD-Q8_K_XL | 10 / 11 / 11 | 5 / 4 / 4 | 14/20 | chains 16k, programs 32k; no length cuts |
| Qwen3.8-Flash-Next-UD-Q4_K_XL | 11 / 13 / 14 | 5 / 4 / 6 | 14/20 | YaRN 1M, 32k, temp default, pen 0.2 |
| Qwen3.8-Flash-Next-UD-IQ4_XS | 11 / 12 / 13 | 5 / 5 / 5 | 14/20 | same stack as Q4_K_XL, faster prefill |
| Qwen3.8-Flash-Next-GSQ-RCO-IQ3_S + YaRN 1M | 10 / 12 / 11 | 5 / 5 / 5 | 11/20 | programs re-run after the scoring fix (was 3/20 by the bug) |
| Qwen3.8-27B-UD-Q4_K_M (host B) | in progress | — | — | 200k context, 32k budget; slow host |

Qwen3.8-27B-UD-Q6_K_XL still has only the Russian full set plus the 8-task
subsets and programs; a from-scratch run on host A is planned.
| 2026-12-27 | Full series, 64k budget | Qwen4-35B-A3B-UD-Q8_K_XL | host A, local-only, default sampling | en 9/17, ru 9/17, zh 10/17; subsets 15/24; programs 8/20; 58m45s | same quality as Q4, ~3× faster generation (MTP) |
| 2026-12-27 | Speed probe after prefill fix | Qwen4-35B-A3B-UD-Q8_K_XL | 250k/500k/1M, 16k answer | prefill 4772/4486/3910 t/s, gen 139/127/104 t/s | 250k was 1254 t/s before the fix; old task-level numbers discarded |
| 2026-12-27 | Full series, 64k budget | Muse-1.5-NVFP4 | host A, local-only, default sampling | en 11/17, ru 11/17, zh 10/17; subsets 13/24; programs 19/20; 84m13s | strong on programs, medium on chains; one task loops |
| 2026-12-27 | Speed probe | Muse-1.5-NVFP4 | 250k/500k/1M, 16k answer | prefill 1875/1324/841 t/s, gen 89/75/58 t/s | ~2.5× slower than Qwen4 Q8 |
| 2026-12-27 | Full series, 64k budget | Muse-1.5-Q8 | host A, local-only, default sampling | en 12/17, ru 11/17, zh 10/17; subsets 14/24; programs 17/20; 114m47s | Q8: slightly better chains, 37 % slower than NVFP4 |
| 2026-12-27 | Single-task retry | Muse-1.5-Q8 zh #1 | 64k, same settings | loops again: 20 repeats, 544 tokens, empty answer | loop is a failure, not a budget cut |
| 2026-12-27 | Full series repeat, 2 workers | Muse-1.5-NVFP4 | host A, local-only, 64k, workers=2 | en 12/17, ru 11/17, zh 12/17; subsets 14/24; programs 20/20; wall 64m09s; 103m31s server task time = 51m45s per stream | per stream ~20% slower, aggregate higher; averaged with the first series |
| 2026-12-27 | Retry of 3 empty replies | Muse-1.5-NVFP4 rerun | en#7, zh#12, zh#17, 64k | 2 correct, 1 wrong | resolved; no unresolved left |
