#!/usr/bin/env python3
"""Refresh the hand-written §11 table (and the NVFP4 hardware line) from README.

Tables are generated from server-reported compute times; the prose in conclusions.md and
docs/hardware.md was typed by hand after the first series. After the 2-worker repeat of the
Muse-1.5-NVFP4 series the averaged numbers must be reflected there. Rows are copied from
the README summary block, which build_task_tables produced; nothing is invented.
"""
import re

README = "README.md"
CONCLUDIONS = "docs/conclusions.md"
HARDWARE = "docs/hardware.md"
MODELS = ["Qwen4-35B-A3B-UD-Q8_K_XL", "Muse-1.5-NVFP4", "Muse-1.5-Q8"]


def num(x):
    return ("%.0f" % x) if abs(x - round(x)) < 1e-9 else ("%.1f" % x)


def frac(text):
    m = re.search(r"([0-9.]+)/([0-9]+)", text)
    if not m:
        raise ValueError("no fraction in %r" % text)
    return float(m.group(1)), int(m.group(2))


readme = open(README, encoding="utf-8").read()
conc = open(CONCLUDIONS, encoding="utf-8").read()
parsed = {}
for label in MODELS:
    line = None
    for cand in readme.split("\n"):
        if re.match(r"^\| (⚠ )?%s \|" % re.escape(label), cand):
            line = cand.strip()
            break
    if not line:
        raise SystemExit("README: no %s row yet" % label)
    if line.startswith("| ⚠"):
        raise SystemExit("README row %s is flagged incomplete; not rewriting prose" % label)
    cells = [c.strip() for c in line.strip("|").split("|")]
    _l, overall, median, en, ru, zh, subs, prog = cells
    m = re.match(r"(.+?)\s*·\s*(\d+)\s*%\s*err", overall)
    time_s, err = (m.group(1), m.group(2)) if m else (overall, "?")
    parsed[label] = dict(time=time_s, err=err, median=median, en=en, ru=ru, zh=zh,
                         subs=subs, prog=prog)
    new_row = ("| %s | %s | %s | %s | %s | %s | %s | %s | %s %% |"
               % (label, en, ru, zh, subs, prog, time_s, median, err))
    conc, n = re.subn(r"^\| %s \|.*$" % re.escape(label), new_row, conc, count=1, flags=re.M)
    if not n:
        raise SystemExit("conclusions: %s row not found" % label)

n = parsed["Muse-1.5-NVFP4"]
en_n = frac(n["en"])[0]; ru_n = frac(n["ru"])[0]; zh_n = frac(n["zh"])[0]
subs_n = frac(n["subs"])[0]; prog_n = frac(n["prog"])[0]
chains = en_n + ru_n + zh_n
conc = re.sub(r"\(19/20 NVFP4, 17/20 Q8, vs 8/20\)",
              "(%s/20 NVFP4, 17/20 Q8, vs 8/20)" % num(prog_n), conc, count=1)
conc = re.sub(r"near the noise band \(33/51 and 35/51\)",
              "near the noise band (%s/51 and 35/51)" % num(chains), conc, count=1)
note = ("Muse-1.5-NVFP4 is the mean of two full series: the first with one request in flight, "
        "the second with two concurrent requests. Times are server-side compute time "
        "(prefill + decode) summed over the tasks, not wall clock.")
if note not in conc:
    conc = conc.rstrip("\n") + "\n\n" + note + "\n"
open(CONCLUDIONS, "w", encoding="utf-8").write(conc)

hw = open(HARDWARE, encoding="utf-8").read()
series = ("chains %s/51 (en %s, ru %s, zh %s), subsets %s/24, programs %s/20"
          % (num(chains), num(en_n), num(ru_n), num(zh_n), num(subs_n), num(prog_n)))
lines, changed = [], False
for line in hw.split("\n"):
    if line.startswith("| Muse-1.5-NVFP4 |"):
        parts = line.split("|")
        if len(parts) >= 6:
            parts[4] = " " + series + " "
            line = "|".join(parts)
            changed = True
    lines.append(line)
if changed:
    open(HARDWARE, "w", encoding="utf-8").write("\n".join(lines))
print("conclusions/hardware: усреднённые цифры Muse-1.5-NVFP4 обновлены")
