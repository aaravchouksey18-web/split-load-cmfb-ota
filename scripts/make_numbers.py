#!/usr/bin/env python3
"""Writes paper/numbers.tex and the data tables, so no simulated number is typed by hand."""
import csv, json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
D, P = ROOT / "results" / "data", ROOT / "paper"
J = json.load(open(D / "nominal.json"))
rows = lambda n: list(csv.DictReader(open(D / n)))
pvt, old, mc, sen, lm = (rows(n) for n in ("pvt.csv", "pvt_original.csv", "mc.csv", "sensitivity.csv", "latch_map.csv"))
col = lambda r, k: np.array([float(x[k]) for x in r])
M = {}
N, O = J["nominal"], J["original"]
FMT = dict(A0=1, T0=1, fu=1, PM=1, PM_cm=1, fu_cm=1, CMRR_cm=1, PSRR_cm=1, ts=2, est=3, e10=3, etot10=3, over=1, noise=0, swing=2, P=0, vocm=3)
BAD_LOW = {"A0", "T0", "fu", "PM", "PM_cm", "fu_cm", "CMRR_cm", "PSRR_cm", "swing"}
name = lambda k: "".join(c for c in k.replace("10", "Ten").replace("0", "Z").title() if c.isalpha())
for k, d in FMT.items():
    M["N" + name(k)], M["O" + name(k)] = f"{N[k]:.{d}f}", f"{O[k]:.{d}f}"
    for tag, r in (("W", pvt), ("V", old)):
        x = col(r, k)
        M[tag + name(k)] = f"{(x.min() if k in BAD_LOW else x.max()):.{d}f}"
        M[tag + "Best" + name(k)] = f"{(x.max() if k in BAD_LOW else x.min()):.{d}f}"
M["GBW"], M["Fthree"], M["Cin"] = f"{J['GBW']:.0f}", f"{J['f3db']:.1f}", f"{J['cin_fF']:.0f}"
M["IcmLo"], M["IcmHi"] = f"{J['icmr'][0]:.2f}", f"{J['icmr'][1]:.2f}"
M["NoiseOld"], M["NoiseWhite"] = f"{J['noise_old_bench']:.0f}", f"{J['noise_white_nV']:.1f}"
fl = next(r for r in sen if r["variant"] == "default flicker"); M["NoiseFl"] = f"{float(fl['noise']):.0f}"
stuck = lambda r, k: int((col(r, k) < .2).sum())
M["OLatch"], M["WLatch"], M["OStart"], M["WStart"] = (str(stuck(*a)) for a in ((old, "latch_cm"), (pvt, "latch_cm"), (old, "start_cm"), (pvt, "start_cm")))
M["OSlow"], M["WSlow"] = str(int((col(old, "ts") > 10).sum())), str(int((col(pvt, "ts") > 10).sum()))
for d in ("original", "revised"):
    for c in ("SF", "SS"):
        M[f"Mc{d.title()}{c}"] = str(J[f"latch_mc_{d}_{c}"][0])
wrong = sum(((col(r, "I1_stuck_uA") > col(r, "I5A_stuck_uA")) != (col(r, "latch_cm") > .2)).sum() for r in (old, pvt))
M["CritWrong"] = str(int(wrong)); M["CritN"] = str(len(old) + len(pvt)); M["McN"] = str(len(mc))
rat = lambda r: (col(r, "I1_stuck_uA") / col(r, "I5A_stuck_uA")).min()
M["ORatio"], M["WRatio"] = f"{rat(old):.2f}", f"{rat(pvt):.2f}"
M["OShare"], M["NShare"] = f"{100*float(lm[0]['share']):.0f}", f"{100*float(lm[-1]['share']):.0f}"
M["OVmin"], M["NVmin"] = f"{float(lm[0]['vicm_min_sim']):.2f}", f"{float(lm[-1]['vicm_min_sim']):.2f}"
M["MapWrong"] = str(sum(r["vicm_min_sim"] != r["vicm_min_pred"] for r in lm))
for k, n, d in (("vos_mV", "Vos", 2), ("A0", "A", 1), ("CMRR", "Cmrr", 1), ("PSRR", "Psrr", 1), ("ts", "Ts", 2), ("etot10", "Etot", 3), ("vocm", "Vocm", 3), ("vout_off_mV", "Vout", 1)):
    x = col(mc, k)
    M[f"Mc{n}Mean"], M[f"Mc{n}Sd"], M[f"Mc{n}Min"], M[f"Mc{n}Max"], M[f"Mc{n}Med"] = (f"{v:.{d}f}" for v in (x.mean(), x.std(), x.min(), x.max(), np.median(x)))
M["McVosMeanAbs"] = f"{abs(col(mc,'vos_mV').mean()):.2f}"; M["McVocmSdmV"] = f"{col(mc,'vocm').std()*1e3:.1f}"
M["McCmrrFail"], M["McPsrrFail"] = (f"{100*(col(mc,k) < 60).mean():.0f}" for k in ("CMRR", "PSRR"))
M["McSpecFail"] = str(int(((col(mc, "ts") > 10) | (col(mc, "etot10") > .5) | (col(mc, "A0") < 60.4)).sum()))

# hand analysis from the simulated small-signal values
dev = J["op"]["dev"]; g = lambda d, p: dev[d][p]
CC, RZ, CL, CS, CF, CIN = 260e-15, 1.4e3, 350e-15, 1e-12, 250e-15, J["cin_fF"] * 1e-15
beta = CF / (CF + CS + CIN); gm5 = g("M5AP", "gm") + g("M5BP", "gm")
R1 = 1 / (g("M5AP", "gds") + g("M5BP", "gds") + g("M3P", "gds") * g("M1P", "gds") / (g("M3P", "gm") + g("M3P", "gds") + g("M1P", "gds")))
R2 = 1 / (g("M9P", "gds") + g("M11P", "gds") + 1 / 500e3)
A1, A2 = g("M1P", "gm") * R1, g("M9P", "gm") * R2
CLp = CL + CF * (CS + CIN) / (CF + CS + CIN)
M.update(Beta=f"{beta:.3f}", ROne=f"{R1/1e3:.0f}", RTwo=f"{R2/1e3:.1f}", AOne=f"{A1:.0f}", ATwo=f"{A2:.1f}", AHand=f"{20*math.log10(A1*A2):.1f}",
         GbwHand=f"{g('M1P','gm')/2/math.pi/CC/1e6:.0f}", CLp=f"{CLp*1e15:.0f}", Areq=f"{20*math.log10(199/beta):.1f}",
         Zero=f"{1/(2*math.pi*CC*(RZ-1/g('M9P','gm')))/1e6:.0f}", SrA=f"{g('M0','id')/CC/1e6:.0f}", SrB=f"{g('M11P','id')/(CLp+CC)/1e6:.0f}",
         NHand=f"{1e6*math.sqrt(2*1.380649e-23*300.15*(2/3)*(1+gm5/g('M1P','gm'))/(beta*CC)):.0f}", GmRatio=f"{gm5/g('M1P','gm'):.2f}",
         IntM=f"{g('M9P','gm')/g('M9P','gds'):.0f}", VX=f"{J['op']['vx']:.2f}", VDS=f"{g('M1P','vds')*1e3:.0f}", IZero=f"{g('M0','id')*1e6:.1f}",
         IA=f"{g('M5AP','id')*1e6:.1f}", IB=f"{g('M5BP','id')*1e6:.1f}", INine=f"{g('M11P','id')*1e6:.1f}", Itot=f"{J['op']['idd']*1e6:.1f}",
         Ncorner=str(len(pvt)), LowSat=str(sum(1 for r in pvt if r['unsat'])))
M["VdsLo"], M["VdsHi"] = f"{min(J['vds1_mV']):.0f}", f"{max(J['vds1_mV']):.0f}"
M["OVosSd"], M["OVocmSd"] = f"{J['original_mc']['vos_sd_mV']:.2f}", f"{J['original_mc']['vocm_sd_mV']:.1f}"
od = J["original_op"]["dev"]
for t, d in (("O", od), ("N", dev)):
    M[t + "ShareTT"] = f"{100*d['M5BP']['id']/(d['M5AP']['id']+d['M5BP']['id']):.0f}"
M["CmrrClip"] = str(int((col(mc, "CMRR") > 100).sum()))
M["OverCost"] = f"{N['over']-O['over']:.1f}"
(P / "numbers.tex").write_text("% generated by scripts/make_numbers.py\n" + "".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in M.items()))

sizes = [("M_0", "M0", r"3/0.3$\times$20"), ("M_1", "M1P", r"2.5/0.25$\times$6"), ("M_3", "M3P", r"2.5/0.15$\times$3"), ("M_{5A}", "M5AP", r"0.7/0.6$\times$2"),
         ("M_{5B}", "M5BP", r"2.8/0.3$\times$1"), ("M_9", "M9P", r"2/0.15$\times$7"), ("M_{11}", "M11P", r"3/0.3$\times$18"), ("M_{B3}", "MB3", r"1.2/0.15$\times$1"),
         ("M_{BQ1}", "MBQ1", r"2.5/0.2$\times$4"), ("M_{CA}", "MCA", r"2/0.25$\times$3"), ("M_{CLA}", "MCLA", r"0.91/0.3$\times$1"), ("M_{CT}", "MCT", r"3/0.3$\times$4")]
(P / "tab_op.tex").write_text("".join(f"${a}$ & {s} & {g(n,'id')*1e6:.1f} & {g(n,'gm')*1e3:.3f} & {g(n,'gm')/g(n,'id'):.1f} & {g(n,'gds')*1e6:.2f} & {g(n,'vds')*1e3:.0f} & {g(n,'vdsat')*1e3:.0f} \\\\\n" for a, n, s in sizes))

lab = [("A0", "DC gain (dB)"), ("T0", "DM loop gain (dB)"), ("fu", "DM unity gain (MHz)"), ("PM", r"DM phase margin ($^\circ$)"), ("PM_cm", r"CM phase margin ($^\circ$)"),
       ("ts", "Settling to 0.5\\% (ns)"), ("etot10", "Error at 10 ns (\\%)"), ("over", "Overshoot (\\%)"), ("noise", r"Output noise ($\mu$V)"), ("swing", "Output swing (V$_{pp}$)"), ("P", r"Power ($\mu$W)")]
t = ""
for k, l in lab:
    t += l
    for v in ("0.81", "0.9", "0.99"):
        x = col([r for r in pvt if r["vdd"] == v], k); t += f" & {x.min():.{FMT[k]}f}--{x.max():.{FMT[k]}f}"
    t += " \\\\\n"
(P / "tab_pvt.tex").write_text(t)
t = ""
base = dict(N, variant="As supplied", gmro_M9=g("M9P", "gm") / g("M9P", "gds"))
for r in [base] + [x for x in sen if x["variant"].startswith("gds")]:
    n = r["variant"].replace("gds x", r"$g_{ds}$ terms $\times$")
    ok = float(r["etot10"]) <= .5 and float(r["ts"]) <= 10 and float(r["A0"]) >= 60.4
    t += f"{n} & {float(r['gmro_M9']):.0f} & {float(r['A0']):.1f} & {float(r['ts']):.2f} & {float(r['etot10']):.3f} & {'yes' if ok else 'no'} \\\\\n"
(P / "tab_sens.tex").write_text(t)
print("\n".join(f"{k} = {v}" for k, v in M.items()))
