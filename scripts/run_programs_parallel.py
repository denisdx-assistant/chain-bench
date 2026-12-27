#!/usr/bin/env python3
"""Frozen programs replay with several requests in flight.

Same inputs and scoring as `run_frozen_guarded.py`, but keeps `--workers` programs
in flight at once so a server with continuous batching actually batches them.
Each row carries `start_ts`/`end_ts` and `concurrent_peers`, so whether the batch
was real is a fact in the data.

Usage:
  python3 run_programs_parallel.py --dir datasets/programs/v4 --model local-only \
      --workers 2 --max-tokens 64000 --timeout 1800 --temp -1 --fp 0 --pp 0 \
      --out results/Muse-1.5-NVFP4/programs_v4_64k_rerun.json
"""
import argparse
import glob
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard import ask_guarded
from run_frozen_guarded import (QUESTION, REASON_PREFIX, _dump_raw, expected_of,
                                fetch_meta, parse_array, parse_sum, score_program)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    ap.add_argument("--model", default="local-only")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--max-tokens", type=int, default=64000)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--temp", type=float, default=-1)
    ap.add_argument("--fp", type=float, default=0.0)
    ap.add_argument("--pp", type=float, default=0.0)
    ap.add_argument("--top-p", type=float, default=None)
    ap.add_argument("--min-p", type=float, default=None)
    ap.add_argument("--repeat-penalty", type=float, default=None)
    ap.add_argument("--only", default="", help="comma list of program stems")
    ap.add_argument("--force", action="store_true", help="overwrite an existing result file")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    if os.path.exists(a.out) and not a.force:
        raise SystemExit("refusing to overwrite %s (use --force)" % a.out)
    TEMP_DEFAULT = None if a.temp < 0 else a.temp

    meta = fetch_meta(a.model)
    files = sorted(glob.glob(os.path.join(a.dir, "*.py")))
    if a.only:
        want = {x.strip() for x in a.only.split(",") if x.strip()}
        files = [f for f in files if os.path.splitext(os.path.basename(f))[0] in want]
    if a.dry_run:
        for f in files:
            print("  would run %s" % os.path.basename(f))
        print("dry run: %d program(s)" % len(files))
        return
    print("resolved: %s / %s" % (meta.get("resolved_provider"), meta.get("resolved_model")), flush=True)
    print("dir: %s | model: %s | programs: %d | workers: %d | max_tokens: %d | timeout: %d s | temp: %.2f"
          % (a.dir, a.model, len(files), a.workers, a.max_tokens, a.timeout, a.temp), flush=True)

    rows, lock = [], threading.Lock()
    t_zero = time.time()

    def run_program(path):
        stem = os.path.splitext(path)[0]
        code = open(path).read()
        try:
            exp = json.load(open(stem + ".json"))
        except Exception:
            print("  %s | нет ожидаемого json, пропуск" % os.path.basename(path), flush=True)
            return
        if "expected_array" not in exp and "array" not in exp:
            raise SystemExit("schema error in %s: expected_array/array missing; refusing to score"
                             % os.path.basename(stem))
        start = time.time()
        out = {}
        for attempt in range(3):
            prompt = (REASON_PREFIX + "\n\n" + code + QUESTION) if REASON_PREFIX else (code + QUESTION)
            out = ask_guarded(prompt, a.model, max_tokens=a.max_tokens, timeout=a.timeout,
                              temperature=TEMP_DEFAULT, frequency_penalty=a.fp,
                              presence_penalty=a.pp, top_p=a.top_p, min_p=a.min_p,
                              repeat_penalty=a.repeat_penalty, client="chain-bench-frozen")
            if not out.get("stalled") and not out.get("error"):
                break
            print("  stall/error, retrying (%d/3)" % (attempt + 1), flush=True)
            time.sleep(2)
        end = time.time()
        got_arr = parse_array(out.get("content"))
        got_sum = parse_sum(out.get("content"))
        if out.get("error"):
            ok, ok_arr, ok_sum, got_arr, got_sum = False, False, False, None, None
        else:
            ok, ok_arr, ok_sum, got_arr, got_sum = score_program(exp, out.get("content") or "")
        kind = ("ok" if ok else ("loop" if out.get("loop") else
                                 ("timeout" if out.get("timeout") else
                                  ("error" if out.get("error") else
                                   ("no_answer" if got_arr is None and got_sum is None
                                    and out.get("finish") != "length" else "wrong")))))
        row = {"file": os.path.basename(path), "ok": ok, "kind": kind,
               "arr_ok": ok_arr, "sum_ok": ok_sum,
               "latency_s": round(out.get("latency", end - start), 1),
               "start_ts": round(start - t_zero, 2), "end_ts": round(end - t_zero, 2),
               "finish": out.get("finish"),
               "reasoning_chars": out.get("reasoning_chars"),
               "reasoning_tail": out.get("reasoning_tail"),
               "repeat_max": out.get("repeat_max"),
               "raw": (out.get("content") or "")[:20000],
               "raw_tail": (out.get("content") or "")[-800:],
               "server_timings": out.get("timings"),
               "usage": out.get("usage"),
               "expected_array": exp.get("expected_array", exp.get("array")),
               "expected_sum": exp.get("expected_sum", exp.get("sum")),
               "error": out.get("error")}
        with lock:
            rows.append(row)
            _dump_raw(a.out, os.path.basename(path), out.get("content") or "",
                      out.get("reasoning_text") or "")
            st = out.get("timings") or {}
            speed = ""
            if isinstance(st, dict) and st.get("predicted_per_second"):
                speed = " | gen %.1f t/s (%d tok) | prefill %.0f t/s" % (
                    st["predicted_per_second"], st.get("predicted_n", 0),
                    st.get("prompt_per_second") or 0)
            print("  %-22s | %-7s | arr %s | sum %s | %6.1f c%s"
                  % (os.path.basename(path), kind, "ok" if ok_arr else "no",
                     "ok" if ok_sum else "no", row["latency_s"], speed), flush=True)
            tmp = a.out + ".tmp"
            json.dump({"dir": a.dir, "model": a.model,
                       "resolved_provider": meta.get("resolved_provider"),
                       "resolved_model": meta.get("resolved_model"),
                       "max_tokens": a.max_tokens, "temperature": a.temp,
                       "frequency_penalty": a.fp, "presence_penalty": a.pp,
                       "workers": a.workers, "rows": rows},
                      open(tmp, "w"), ensure_ascii=False, indent=1)
            os.replace(tmp, a.out)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(run_program, files))

    for r in rows:
        peers = 0
        for o in rows:
            if o is r:
                continue
            if o["start_ts"] < r["end_ts"] and r["start_ts"] < o["end_ts"]:
                peers += 1
        r["concurrent_peers"] = peers

    wall = max(r["end_ts"] for r in rows) - min(r["start_ts"] for r in rows) if rows else 0
    toks = sum((r.get("server_timings") or {}).get("predicted_n") or 0 for r in rows)
    ok_n = sum(1 for r in rows if r["ok"])
    summary = {"workers": a.workers, "tasks": len(rows), "correct": ok_n,
               "wall_s": round(wall, 1),
               "tasks_per_min": round(60.0 * len(rows) / wall, 2) if wall else None,
               "aggregate_gen_tps": round(toks / wall, 1) if wall else None,
               "solo_rows": sum(1 for r in rows if r["concurrent_peers"] == 0),
               "batched_rows": sum(1 for r in rows if r["concurrent_peers"] > 0)}
    print("\nTOTAL: %d/%d correct | wall %.0f s | %.2f tasks/min | aggregate %.1f tok/s | "
          "rows alone %d, rows batched %d"
          % (ok_n, len(rows), wall, summary["tasks_per_min"], summary["aggregate_gen_tps"],
             summary["solo_rows"], summary["batched_rows"]))
    json.dump({"dir": a.dir, "model": a.model,
               "resolved_provider": meta.get("resolved_provider"),
               "resolved_model": meta.get("resolved_model"),
               "max_tokens": a.max_tokens, "temperature": a.temp,
               "frequency_penalty": a.fp, "presence_penalty": a.pp,
               "workers": a.workers, "summary": summary, "rows": rows},
              open(a.out, "w"), ensure_ascii=False, indent=1)
    print("file:", a.out)


if __name__ == "__main__":
    main()
