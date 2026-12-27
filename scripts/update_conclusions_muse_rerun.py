#!/usr/bin/env python3
"""After the 2-worker repeat of the Muse-1.5-NVFP4 series, the tables average it with the
first run. Reflect the averaged numbers in the hand-written prose (conclusions / hardware).

Reads the averaged summary row from README.md (written by sync_readme) and rewrites only
that model's numbers; leaves the prose alone when the row is flagged incomplete (⚠).
"""
import re

README = "README.md"
CONCLUDIONS = "docs/conclusions.md"
HARDWARE = "docs/hardware.md"


def num(x):
    return ("%.0f" % x) if abs(x - round(x)) < 1e-9 else ("%.1f" % x)


def frac(text):
    m = re.search(r"([0-9.]+)/([0-9]+)", text)
    if not m:
        raise ValueError("no fraction in %r" % text)
    return float(m.group(1)), int(m.group(2))


row = None
for line in open(README, encoding="utf-8"):
    if re.match(r"^\| (⚠ )?Muse-1\.5-NVFP4 \|", line):
        row = line.strip()
        break
if not row:
    raise SystemExit("README: no Muse-1.5-NVFP4 row yet")
if row.startswith("| ⚠"):
    raise SystemExit("README row is flagged incomplete; not rewriting prose")

cells = [c.strip() for c in row.strip("|").split("|")]
_label, overall, median, en, ru, zh, subs, prog = cells
m = re.match(r"(.+?)\s*·\s*(\d+)\s*%\s*err", overall)
time_s, err = (m.group(1), m.group(2)) if m else (overall, "?")
en_n = frac(en)[0]; ru_n = frac(ru)[0]; zh_n = frac(zh)[0]
subs_n = frac(subs)[0]; prog_n = frac(prog)[0]
chains = en_n + ru_n + zh_n

text = open(CONCLUDIONS, encoding="utf-8").read()
new_row = ("| Muse-1.5-NVFP4 | %s | %s | %s | %s | %s | %s | %s | %s %% |"
           % (en, ru, zh, subs, prog, time_s, median, err))
text, n = re.subn(r"^\| Muse-1\.5-NVFP4 \|.*$", new_row, text, count=1, flags=re.M)
if not n:
    raise SystemExit("conclusions: Muse row not found")

text = re.sub(r"\(19/20 NVFP4, 17/20 Q8, vs 8/20\)",
              "(%s/20 NVFP4, 17/20 Q8, vs 8/20)" % num(prog_n), text, count=1)
text = re.sub(r"near the noise band \(33/51 and 35/51\)",
              "near the noise band (%s/51 and 35/51)" % num(chains), text, count=1)
note = ("Muse-1.5-NVFP4 is the mean of two full series: the first with one request in flight, "
        "the second with two concurrent requests.")
if note not in text:
    text = text.rstrip("\n") + "\n\n" + note + "\n"
open(CONCLUDIONS, "w", encoding="utf-8").write(text)

hw = open(HARDWARE, encoding="utf-8").read()
series = ("chains %s/51 (en %s, ru %s, zh %s), subsets %s/24, programs %s/20"
          % (num(chains), num(en_n), num(ru_n), num(zh_n), num(subs_n), num(prog_n)))
lines = []
changed = False
for line in hw.split("\n"):
    if line.startswith("| Muse-1.5-NVFP4 |"):
        parts = line.split("|")
        if len(parts) >= 6:
            parts[4] = " " + series + " "
            line = "|".join(parts)
            changed = True
    lines.append(line)
    if line.startswith("| Muse-1.5-Q8 |") and "идёт" in line:
        pass
if changed:
    open(HARDWARE, "w", encoding="utf-8").write("\n".join(lines))
print("conclusions/hardware: Muse-1.5-NVFP4 усреднённые цифры обновлены")
