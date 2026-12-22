#!/usr/bin/env python3
"""Every figure in the paper, drawn only from results/data."""
import csv, json
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
D, OUT = ROOT / "results" / "data", ROOT / "paper" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
B, R, G, K = "#1f4e79", "#c0392b", "#2e7d32", "#777777"
plt.rcParams.update({"font.family": "serif", "font.serif": ["STIXGeneral"], "mathtext.fontset": "stix", "font.size": 8,
                     "axes.grid": True, "grid.alpha": .3, "lines.linewidth": 1.2, "legend.fontsize": 7,
                     "legend.framealpha": .9, "axes.axisbelow": True, "pdf.fonttype": 42})
R_ = json.load(open(D / "nominal.json"))
rows = lambda n: list(csv.DictReader(open(D / n)))
db = lambda x: 20 * np.log10(np.abs(x))
W = 3.45


def out(fig, name):
    fig.tight_layout(pad=.4)
    fig.savefig(OUT / name)
    plt.close(fig)


# Stuck state: release waveforms and design map
fig, (a, b) = plt.subplots(1, 2, figsize=(7.1, 2.3))
for n, c, l in (("original", R, "original sizing"), ("revised", B, "revised sizing")):
    w = np.load(D / f"release_{n}.npz")["w"]
    a.plot(w[:, 0] * 1e6, w[:, 1], color=c, label=l)
a.axvline(1, color="k", ls=":", lw=.8); a.text(1.07, .25, "outputs released", fontsize=7)
a.set(xlabel="Time (µs)", ylabel="Output common mode (V)", xlim=(0, 4), ylim=(-.03, .6), title="(a)"); a.legend(loc="center right")
m = rows("latch_map.csv")
s = np.array([float(r["share"]) * 100 for r in m]); v = np.array([float(r["vicm_min_sim"]) for r in m]); p = np.array([float(r["vicm_min_pred"]) for r in m])
b.fill_between(s, .46, v, color=R, alpha=.15, lw=0); b.plot(s, v, "o", color=R, ms=5, label="simulated minimum")
b.plot(s, p, "k--", lw=1, label="predicted by (5)")
o = R_["original_op"]["dev"]; n = R_["op"]["dev"]
b.text(18, .485, "can stay stuck at 0 V", color=R); b.text(38, .565, "recovers", color=G)
b.plot(s[0], .56, "s", color=R, mfc="w"); b.annotate("original", (s[0], .56), (16, .537), fontsize=7)
b.plot(s[-1], .53, "s", color=B); b.annotate("revised", (s[-1], .53), (55, .543), fontsize=7)
b.set(xlabel="Share of load current under CMFB control (%)", ylabel=r"Reset level $V_{ICM}$ (V)", ylim=(.46, .645), title="(b)")
b.legend(loc="upper right"); out(fig, "latch.pdf")

# Loop gains
fig, (a, b) = plt.subplots(2, 1, figsize=(W, 2.9), sharex=True)
for n, c in (("dm", B), ("cm", R)):
    z = np.load(D / f"loop_{n}.npz"); f, t = z["f"], z["t"]; L = R_["loop_" + n]
    ph = np.degrees(np.unwrap(np.angle(t)))
    ph -= 360 * np.ceil((np.interp(np.log(L["fu"]), np.log(f), ph) - 180) / 360)
    a.semilogx(f, db(t), color=c, label=f"{n.upper()}: $f_u$ = {L['fu']/1e6:.1f} MHz")
    b.semilogx(f, ph, color=c, label=f"{n.upper()}: PM = {L['pm']:.1f}°")
    b.plot(L["fu"], L["pm"] - 180, "o", color=c, ms=3); a.plot(L["fu"], 0, "o", color=c, ms=3)
a.axhline(0, color="k", lw=.6); a.set(ylabel="|T| (dB)", ylim=(-30, 80)); a.legend()
b.set(ylabel="Phase (deg)", xlabel="Frequency (Hz)", ylim=(-225, 30), xlim=(1e2, 8e8)); b.axhline(-180, color="k", lw=.6); b.legend(loc="lower left", bbox_to_anchor=(0, .12)); out(fig, "loops.pdf")

# Noise
z = np.load(D / "noise.npz"); f = z["f"]
fig, (a, b) = plt.subplots(2, 1, figsize=(W, 2.9), sharex=True)
a.loglog(f, z["s_rdc"] * 1e9, color=K, ls="--", label="10 MΩ bias resistors"); a.loglog(f, z["s"] * 1e9, color=B, label="100 TΩ bias resistors")
a.set(ylabel="PSD (nV/√Hz)", ylim=(.2, 5e5)); a.legend()
b.semilogx(f, z["c_rdc"] * 1e6, color=K, ls="--"); b.semilogx(f, z["c"] * 1e6, color=B)
b.text(2, z["c_rdc"][-1] * 1e6 + 8, f"{R_['noise_old_bench']:.0f} µV", color=K); b.text(2, R_["nominal"]["noise"] - 45, f"{R_['nominal']['noise']:.0f} µV", color=B)
b.set(ylabel="Integrated (µV rms)", xlabel="Frequency (Hz)", xlim=(1, 1e10), ylim=(0, 620)); out(fig, "noise.pdf")

# Steps: PVT and Monte Carlo
fig, ax = plt.subplots(1, 2, figsize=(7.1, 2.4))
for a, files, t in ((ax[0], sorted((D / "pvt_wave").glob("*.npy")), "(a) 45 PVT corners"), (ax[1], sorted((D / "mc_wave").glob("*.npy")), "(b) 200 of 1000 mismatch runs")):
    q = a.inset_axes([.45, .16, .52, .5]); q.axhspan(-2.5, 2.5, color=G, alpha=.15, lw=0)
    for i, w in enumerate(files):
        w = np.load(w); t0 = w[:, 0] * 1e9 - 2; y = w[:, 1] - np.interp(-.01, t0, w[:, 1]); k = (t0 > -1) & (t0 < 29.5); t0, y = t0[k], y[k]; y = y * np.sign(y[-1])
        a.plot(t0, y, color=B, lw=.4, alpha=.5); q.plot(t0, (y - .5) * 1e3, color=B, lw=.4, alpha=.5)
    q.set(xlim=(2, 14), ylim=(-8, 8)); q.tick_params(labelsize=6); q.axvline(10, color=R, ls=":", lw=.9); q.set_title("error from ideal (mV)", fontsize=6.5, pad=2)
    a.set(xlim=(-.5, 16), ylim=(-.06, .62), xlabel="Time after step (ns)", ylabel="Output step (V)", title=t)
print("waveforms:", len(list((D / 'pvt_wave').glob('*.npy'))), len(list((D / 'mc_wave').glob('*.npy'))))
out(fig, "steps.pdf")

# Monte Carlo histograms
m = rows("mc.csv"); g = lambda k: np.array([float(r[k]) for r in m])
fig, ax = plt.subplots(1, 2, figsize=(W, 1.7))
ax[0].hist(g("vos_mV"), 30, color=B); ax[0].set(xlabel="Input offset (mV)", ylabel="Runs"); ax[0].set_title(f"σ = {g('vos_mV').std():.2f} mV", fontsize=8)
ax[1].hist(np.clip(g("CMRR"), 0, 100), 30, color=B); ax[1].axvline(60, color=R, ls="--", lw=1); ax[1].set(xlabel="CMRR (dB)"); ax[1].set_title(f"median {np.median(g('CMRR')):.1f} dB", fontsize=8)
out(fig, "mc.pdf")

# DC ranges
fig, ax = plt.subplots(1, 2, figsize=(W, 1.7), sharey=True)
z = np.load(D / "swing.npz"); ax[0].plot(z["vod"], z["g"], color=B); ax[0].set(xlabel="Differential output (V)", ylabel="Gain (dB)", ylim=(0, 95))
z = np.load(D / "icmr.npz"); ax[1].plot(z["v"], z["g"], color=B); ax[1].set(xlabel="Input common mode (V)")
for a in ax: a.axhline(60.4, color=R, ls="--", lw=1)
out(fig, "ranges.pdf")
