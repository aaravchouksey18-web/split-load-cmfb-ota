#!/usr/bin/env python3
"""Checks that the conclusions do not hinge on bench choices."""
import csv
import ota
from ota import *
from run_all import PTS, pool, draw

for d, f in (("original", "pvt_original.csv"), ("revised", "pvt.csv")):
    use(d)
    stuck = [float(r["latch_cm"]) < .2 for r in csv.DictReader(open(DATA / f))]
    for dx in (.15, .20, .25, .30, .35):
        r = list(pool.map(lambda p: escape_bench(dx=dx, corner=p[0], vdd=p[1], temp=p[2]), PTS))
        print(f"{d}: X = VDD-{dx:.2f} V, condition disagrees with transient in", sum((i > a + b) == s for (i, a, b), s in zip(r, stuck)), "of", len(r))
use("revised")
for h in ("10p", "5p", "2p"):
    s = settle(*tran_bench(h=h)[:2]); print("max time step", h, "ts = %.4f ns, error = %.5f %%" % (s["ts"] * 1e9, s["etot10"]))
z = {d[0]: (0, 1.0) for d in devices()}
for lab, m in (("none", z), ("M1P +1 mV Vth", {**z, "M1P": (1e-3, 1)}), ("M1P +1% beta", {**z, "M1P": (0, 1.01)})):
    print("offset with", lab, "= %.4f mV" % (offset_bench(mismatch=m)[0] * 1e3))
