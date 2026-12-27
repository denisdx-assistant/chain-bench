#!/usr/bin/env python3
"""Measured speed per model, bucketed by total prompt size.

Source: server timings stored with every result row. Prefill speed is taken only
from requests with an empty prompt cache (cache_n == 0); a cached request reports
the speed of the few uncached tokens, which is not comparable.
"""
import glob, json, os, statistics
from collections import defaultdict

BUCKETS = [("5k", 0, 8000), ("20k", 8000, 32000), ("60k", 32000, 100000),
           ("150k", 100000, 250000), ("250k+", 250000, 10 ** 9)]


def configs():
    try:
        return json.load(open("results/run-configs.json"))
    except Exception:
        return {}


def note_for(folder, cfg):
    hosts = {v.get("host") or "" for k, v in cfg.items() if k.startswith(folder + "/")}
    hosts = {h for h in hosts if h}
    notes = []
    if hosts:
        notes.append(sorted(hosts)[0])
    if any("1 GPU" in (v.get("note") or "") for k, v in cfg.items() if k.startswith(folder + "/")):
        notes.append("single GPU")
    return ", ".join(notes) or "—"


def main():
    cfg = configs()
    acc = defaultdict(lambda: defaultdict(lambda: {"pre": [], "gen": [], "tok": []}))
    for path in sorted(glob.glob("results/*/*.json")):
        if any(x in path for x in ("_retries", "_archive", "_invalid")):
            continue
        folder = path.split("/")[1]
        try:
            d = json.load(open(path))
        except Exception:
            continue
        rows = d if isinstance(d, list) else (d.get("rows") or [])
        for r in rows:
            if not isinstance(r, dict):
                continue
            st = r.get("server_timings") or {}
            if not isinstance(st, dict):
                continue
            pn = st.get("prompt_n")
            if not pn:
                continue
            total = pn + (st.get("cache_n") or 0)
            for name, lo, hi in BUCKETS:
                if lo <= total < hi:
                    # a tiny cached prefix (a few dozen tokens of prompt header) does not
                    # inflate the prefill speed; only a substantial cache hit does
                    if st.get("prompt_per_second") and (st.get("cache_n") or 0) <= max(64, 0.01 * pn):
                        acc[folder][name]["pre"].append(st["prompt_per_second"])
                    if st.get("predicted_per_second"):
                        acc[folder][name]["gen"].append(st["predicted_per_second"])
                    if st.get("predicted_n"):
                        acc[folder][name]["tok"].append(st["predicted_n"])
                    break

    probes = {}
    for p in glob.glob("results/_speed_uniq/*.json") + glob.glob("results/_speed/*.json"):
        name = os.path.basename(p)[:-5]
        try:
            data = json.load(open(p))
        except Exception:
            continue
        # the same model can appear in both probe folders; merging beats last-file-wins
        probes.setdefault(name, []).extend(data if isinstance(data, list) else [])

    # a model measured only by the speed probe (task speed numbers removed as invalid) still
    # gets a row of its own
    for _folder in probes:
        acc[_folder]

    def probe_vals(folder, want_kind, want):
        """Every comparable run at this size, so repeated passes are averaged, not dropped.

        Prefill is only comparable with an empty cache: a cached request reports the speed
        of the uncached remainder. Generation does not depend on the cache, so all runs of
        the right size count there.
        """
        vals = []
        for rec in probes.get(folder) or []:
            # the 1M column is probed at 900k: a full 1M prompt leaves no room to answer
            ok_want = (rec.get("want") in (900000, 1000000)) if want == 1000000 else rec.get("want") == want
            if not ok_want or rec.get("error"):
                continue
            # a reply that re-quotes the source is not a writing-speed measurement
            if want_kind == "gen" and rec.get("echo"):
                continue
            pn, cache = rec.get("prompt_n") or 0, rec.get("cache_n") or 0
            if pn + cache < min(want, 900000) * 0.95:
                continue
            if want_kind == "pre":
                if cache <= max(64, 0.01 * pn) and rec.get("prompt_tps"):
                    vals.append(rec["prompt_tps"])
            elif rec.get("gen_tps"):
                vals.append(rec["gen_tps"])
        return vals

    def probe_cell(folder, want_kind, want):
        vals = probe_vals(folder, want_kind, want)
        return "%d t/s" % round(sum(vals) / len(vals)) if vals else "—"

    def med(xs):
        return int(round(statistics.median(xs))) if xs else None

    head = ("| Model | Prefill 5k | Prefill 20k | Prefill 60k | Prefill 150k | Prefill 250k | Prefill 500k | "
            "Prefill 1M | Gen 5k | Gen 20k | Gen 60k | Gen 150k | Gen 250k | Gen 500k | Gen 1M | Tokens/task | Notes |")
    sep = "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"
    lines = [head, sep]
    for folder in sorted(acc):
        cells = []
        SMALL = {"5k": 5000, "20k": 20000, "60k": 60000, "150k": 150000}
        for name, _, _ in BUCKETS[:4]:
            v = med(acc[folder][name]["pre"])
            pv = probe_cell(folder, "pre", SMALL[name])
            cells.append(pv if pv != "—" else ("%s t/s" % v if v else "—"))
        for want in (250000, 500000, 1000000):
            cells.append(probe_cell(folder, "pre", want))
        for name, _, _ in BUCKETS[:4]:
            v = med(acc[folder][name]["gen"])
            pv = probe_cell(folder, "gen", SMALL[name])
            cells.append(pv if pv != "—" else ("%s t/s" % v if v else "—"))
        for want in (250000, 500000, 1000000):
            cells.append(probe_cell(folder, "gen", want))
        alltok = [t for name, _, _ in BUCKETS for t in acc[folder][name]["tok"]]
        cells.append(str(med(alltok)) if alltok else "—")
        cells.append(note_for(folder, cfg))
        lines.append("| %s | %s |" % (folder, " | ".join(cells)))
    print("\n".join(lines))
    print()
    print("Columns 250k, 500k and 1M come from `scripts/speed_probe.py`, not from the benchmark "
          "tasks: the prompt is a synthetic stream of English words followed by a story request; "
          "the model must first repeat the last ten words of the prompt, which is how a run "
          "proves it actually read to the end. Generation there is uniform prose, which is "
          "the friendliest case for draft/MTP decoding, so treat those figures as an upper bound "
          "rather than a task-level expectation.")
    print()
    print("Repeated passes at one size are averaged. Prefill only counts runs with an empty "
          "prompt cache; generation counts every run of that size, because a cache hit "
          "affects the prefill and not the writing.")


if __name__ == "__main__":
    main()
