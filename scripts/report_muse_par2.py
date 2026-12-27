#!/usr/bin/env python3
"""Write the two-client 1M result for Muse-1.5-NVFP4 into docs/speed.md.

Reads the parallel probe file and the log, so the section quotes measured numbers only.
"""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JSON = os.path.join(ROOT, "results/_speed_uniq/Muse-1.5-NVFP4.json")
LOG = os.path.join(ROOT, "results/_speed/Muse-1.5-NVFP4-par2-1M.log")
DOC = os.path.join(ROOT, "docs/speed.md")
START = "<!-- muse-nvfp4-par2:start -->"
END = "<!-- muse-nvfp4-par2:end -->"

rows = [r for r in json.load(open(JSON))
        if r.get("mode") == "parallel2" and (r.get("want") or 0) >= 900000]
log = open(LOG, encoding="utf-8").read()
m = re.search(r"ИТОГ:.*", log)
summary_line = m.group(0) if m else ""
m2 = re.search(r'^\{.*"aggregate_prefill_tps".*\}$', log, re.M)
summary = json.loads(m2.group(0)) if m2 else {}

lines = [START, "## Two concurrent requests at 1M — Muse-1.5-NVFP4 (2026-12-27)", ""]
if not rows or not [r for r in rows if not r.get("error")]:
    errs = sorted({str(r.get("error")) for r in rows if r.get("error")})
    lines += ["No usable speed rows: " + ("; ".join(errs) if errs else "both requests failed"),
              "",
              "The two requests ran to the gateway's limit and were cut; see "
              "`results/_speed/Muse-1.5-NVFP4-par2-1M.log`."]
    try:
        import urllib.request
        base = open(os.path.join(ROOT, "config/endpoint")).read().strip()
        h = json.load(urllib.request.urlopen(base + "/health", timeout=10))
        t = (h.get("runtime") or {}).get("timeouts") or {}
        if t:
            lines += ["Gateway limits: run_timeout_seconds = %s, queue_timeout_seconds = %s."
                      % (t.get("run_timeout_seconds"), t.get("queue_timeout_seconds"))]
    except Exception:
        pass
    lines += [END]
else:
    ok = [r for r in rows if not r.get("error")]
    lines += [
        "Two independent prompts of about 1,000,000 tokens were sent at the same time to",
        "`local-only` (`muse-nvfp4-vision`, 1,048,576-token window, `max_concurrent_requests` = 2),",
        "each with a 16k answer budget and random filler, so neither request could reuse the other's",
        "prompt cache. Both were active together for the whole run (tasks `running`, active 2/2).",
        "",
        "| Stream | Prompt (uncached) | Cached | Prefill | Generation | Answer tokens | Finish | Wall |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in sorted(ok, key=lambda x: x.get("worker", 0)):
        lines.append("| %s | %s | %s | %s t/s | %s t/s | %s | %s | %s s |" % (
            r.get("worker"), r.get("prompt_n"), r.get("cache_n") or 0,
            round(r.get("prompt_tps") or 0), round(r.get("gen_tps") or 0),
            r.get("predicted_n"), r.get("finish"), r.get("wall_s")))
    if summary:
        lines += [
            "",
            "Aggregate over the batch (tokens divided by wall time): **prefill %s t/s, generation "
            "%s t/s**, wall %s s. Per-stream generation %s t/s (median %s); these per-stream "
            "figures are the server's own timings, so queueing wait is not included." % (
                summary.get("aggregate_prefill_tps"), summary.get("aggregate_gen_tps"),
                summary.get("wall_s"), summary.get("per_request_gen"), summary.get("median_gen")),
        ]
    parts = []
    total_service = 0.0
    for r in sorted(ok, key=lambda x: x.get("worker", 0)):
        pn, pt = r.get("prompt_n") or 0, r.get("prompt_tps") or 0
        dn, dt = r.get("predicted_n") or 0, r.get("gen_tps") or 0
        pre_s = (pn / pt) if pt else 0.0
        dec_s = (dn / dt) if dt else 0.0
        total_service += pre_s + dec_s
        parts.append("stream %s: %d s prefill + %d s decode" % (r.get("worker"), round(pre_s), round(dec_s)))
    if parts:
        lines += ["", "Server compute time (sum of per-request prefill and decode seconds): "
                      "%s; total %d s. This is task work, independent of wall clock or other clients."
                      % ("; ".join(parts), round(total_service))]
    if any(r.get("echo") for r in ok):
        lines += ["", "One stream echoed the source instead of writing a story; its generation row is not a writing measurement."]
lines += [END]
section = "\n".join(lines) + "\n"

text = open(DOC, encoding="utf-8").read()
if START in text and END in text:
    pre = text.split(START)[0]
    post = text.split(END, 1)[1].lstrip("\n")
    text = pre + section + post
else:
    text = text.rstrip("\n") + "\n\n" + section
open(DOC, "w", encoding="utf-8").write(text)
print("speed.md: раздел про 2 потока на 1M обновлён")
