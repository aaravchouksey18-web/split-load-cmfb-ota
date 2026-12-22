#!/usr/bin/env python3
"""Regenerates every number used in the paper, from nothing. Usage: run_all.py [--mc N]"""
import argparse, csv, itertools, json, os, re
from concurrent.futures import ThreadPoolExecutor
import ota
from ota import *

A_VT = 3.0      # mV.um, assumed Pelgrom threshold coefficient (pair difference)
A_BETA = 1.0    # %.um, assumed current-factor coefficient (pair difference)
CORNERS, SUPPLIES, TEMPS = ["TT", "SS", "FF", "SF", "FS"], [0.81, 0.90, 0.99], [-25, 27, 85]
pool = ThreadPoolExecutor(os.cpu_count())


def save(name, rows):
    with open(DATA / name, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)


def lin10(**k):
    a = ac_bench(f="lin 1 10 10", **k)
    return {n: a[n][0] for n in a}


def summary(**k):
    o, a = op_bench(**k), lin10(**k)
    dm, cm = margins(*loop_dm(**k)), margins(*loop_cm(**k))
    f, s, c = noise_bench(**k)
    t = settle(*tran_bench(**k)[:2])
    vod, g = swing_bench(**k)
    ok = vod[g >= 60.4]
    unsat = [n for n, d in o["dev"].items() if d["vds"] < d["vdsat"]]
    return dict(A0=db(a["adm"]), T0=dm["t0"], fu=dm["fu"] / 1e6, PM=dm["pm"], fu_cm=cm["fu"] / 1e6, PM_cm=cm["pm"],
                CMRR_cm=db(a["adm"] / a["acmcm"]), PSRR_cm=db(a["adm"] / a["apscm"]),
                ts=t["ts"] * 1e9, est=t["est"], e10=t["e10"], etot10=t["etot10"], over=t["over"],
                noise=c[np.searchsorted(f, 1e10 * 0.999)] * 1e6, swing=float(ok.max() - ok.min()) if len(ok) else 0.0,
                vocm=(o["vop"] + o["von"]) / 2, P=o["idd"] * k.get("vdd", 0.9) * 1e6, unsat=" ".join(unsat))


def draw(rng):
    mm = {}
    for n, _, w, l, m in devices():
        rt = np.sqrt(2 * w * l * m)
        mm[n] = (rng.normal(0, A_VT * 1e-3 / rt), 1 + rng.normal(0, A_BETA * 1e-2 / rt))
    return mm


def mc_one(i_mm):
    i, mm = i_mm
    vos, vocm = offset_bench(mismatch=mm)
    a = lin10(mismatch=mm, vos=vos)
    tt, vod, _ = tran_bench(mismatch=mm)
    s = settle(tt, vod)
    if i < 200:
        np.save(DATA / "mc_wave" / f"{i:03d}.npy", np.column_stack([tt, vod])[::10])
    return dict(run=i, vos_mV=vos * 1e3, vocm=vocm, A0=db(a["adm"]), CMRR=db(a["adm"] / a["acmdm"]),
                PSRR=db(a["adm"] / a["apsdm"]), ts=s["ts"] * 1e9, est=s["est"], e10=s["e10"], etot10=s["etot10"],
                vout_off_mV=s["v0"] * 1e3)


def model_variant(name, edit):
    p = DATA / f"lib_{name}.lib"
    p.write_text(edit(LIB.read_text()))
    return p


def scale(keys, k):
    return lambda t: re.sub(rf"\b({'|'.join(keys)}) = ([-\d.e]+)", lambda m: f"{m[1]} = {float(m[2]) * k:g}", t)


PTS = list(itertools.product(CORNERS, SUPPLIES, TEMPS))


def pvt_one(p):
    k = dict(corner=p[0], vdd=p[1], temp=p[2])
    w = tran_bench(**k)
    if ota.VICM == DESIGNS["revised"][1]:
        np.save(DATA / "pvt_wave" / f"{p[0]}_{p[1]}_{p[2]}.npy", np.column_stack(w[:2])[::10])
    st = startup_bench(**k)
    r = summary(**k)
    i1, i5a, i5b = escape_bench(**k)
    return dict(corner=p[0], vdd=p[1], temp=p[2], **r, start_cm=float(st[1][-1]), latch_cm=latch_bench(**k)[1],
                I1_stuck_uA=i1 * 1e6, I5A_stuck_uA=i5a * 1e6)


def latched(cm):
    """Outputs left near ground instead of at the 0.43-0.52 V operating point."""
    return cm < 0.2


def latch_study(n_mc, R):
    """Minimum reset level that escapes the stuck state vs. load split, and Monte Carlo at the worst corners."""
    worst = dict(corner="SF", vdd=0.99, temp=-25)
    original, rows = (ROOT / "netlists" / "ota_original.sp").read_text(), []
    vic = np.round(np.arange(0.44, 0.6201, 0.01), 3)
    for wa, wb in ((1.75, .96), (1.6, 1.2), (1.5, 1.4), (1.3, 1.75), (1.1, 2.1), (.9, 2.45), (.7, 2.8)):
        ota.NETLIST = original.replace("w=1.75u l=0.6u", f"w={wa}u l=0.6u").replace("w=0.96u l=0.3u", f"w={wb}u l=0.3u")
        ota.VICM = 0.53
        d = op_bench(**worst)["dev"]
        share = d["M5BP"]["id"] / (d["M5AP"]["id"] + d["M5BP"]["id"])
        sim, pred = [], []
        for v in vic:                       # VICM is global, so step it serially
            ota.VICM = float(v)
            sim.append(not latched(latch_bench(**worst)[1]))
            i1, i5a, i5b = escape_bench(**worst)
            pred.append(i1 > i5a + i5b)
        rows.append(dict(W5A=wa, W5B=wb, share=share, vicm_min_sim=float(vic[np.argmax(sim)]) if any(sim) else np.nan,
                         vicm_min_pred=float(vic[np.argmax(pred)]) if any(pred) else np.nan))
    save("latch_map.csv", rows)
    for name in DESIGNS:
        use(name)
        rng = np.random.default_rng(7)
        mms = [draw(rng) for _ in range(n_mc)]
        for k in (worst, dict(corner="SS", vdd=0.81, temp=-25)):
            cm = list(pool.map(lambda m: latch_bench(mismatch=m, **k)[1], mms))
            R[f"latch_mc_{name}_{k['corner']}"] = [sum(map(latched, cm)), len(cm)]


def main(n_mc):
    R = {}
    (DATA / "pvt_wave").mkdir(exist_ok=True); (DATA / "mc_wave").mkdir(exist_ok=True)
    use("original")
    print("original design on the corrected benches")
    R["original"] = summary(); R["original_op"] = op_bench()
    save("pvt_original.csv", list(pool.map(pvt_one, PTS)))
    rng = np.random.default_rng(2026)       # same samples as the main Monte Carlo
    o = np.array(list(pool.map(lambda m: offset_bench(mismatch=m), [draw(rng) for _ in range(n_mc)])))
    R["original_mc"] = dict(vos_sd_mV=o[:, 0].std() * 1e3, vocm_sd_mV=o[:, 1].std() * 1e3)
    for d in DESIGNS:
        use(d)
        np.savez(DATA / f"release_{d}.npz", w=release_wave(corner="SF", vdd=0.99, temp=-25))
    use("revised")
    print("nominal"); o = op_bench(); R["op"] = o; R["nominal"] = summary(); R["cin_fF"] = cin_bench() * 1e15
    a = ac_bench()
    R["GBW"] = cross(a["f"], db(a["adm"]), 0, True) / 1e6
    R["f3db"] = cross(a["f"], db(a["adm"]), db(a["adm"])[0] - 10 * np.log10(2), True) / 1e3
    np.savez(DATA / "nominal_ac.npz", **a)
    for n, fn in (("dm", loop_dm), ("cm", loop_cm)):
        f, t = fn(); np.savez(DATA / f"loop_{n}.npz", f=f, t=t); R["loop_" + n] = margins(f, t)
    f, s, c = noise_bench(); f2, s2, c2 = noise_bench(1e7)
    np.savez(DATA / "noise.npz", f=f, s=s, c=c, s_rdc=s2, c_rdc=c2)
    R["noise_old_bench"] = float(c2[np.searchsorted(f2, .999e10)] * 1e6)
    R["noise_white_nV"] = float(np.interp(1e6, f, s) * 1e9)
    t, v, vc = tran_bench(); np.savez(DATA / "tran.npz", t=t, v=v, vc=vc)
    vod, g = swing_bench(); np.savez(DATA / "swing.npz", vod=vod, g=g)
    vi = np.round(np.arange(0.30, 0.811, 0.01), 3)
    gi = np.array([db(x["adm"]) for x in pool.map(lambda v: lin10(vicm=v), vi)])
    np.savez(DATA / "icmr.npz", v=vi, g=gi)
    R["icmr"] = [float(vi[gi >= 60.4].min()), float(vi[gi >= 60.4].max())]

    R["vds1_mV"] = []                       # M1 drain-source voltage across the usable input range
    for v in np.linspace(*R["icmr"], 9):
        ota.VICM = float(v)
        R["vds1_mV"].append(op_bench()["dev"]["M1P"]["vds"] * 1e3)
    use("revised")

    print("45 PVT corners")
    save("pvt.csv", list(pool.map(pvt_one, PTS)))
    st = startup_bench(); np.savez(DATA / "startup.npz", t=st[0], vc=st[1], i=st[3])

    print("model sensitivity")
    gds = ["pclm", "pdiblc1", "pdiblc2"]
    var = {"gds x2": ("g2", scale(gds, 2)), "gds x4": ("g4", scale(gds, 4)), "gds x8": ("g8", scale(gds, 8)),
           "default flicker": ("fl", lambda t: re.sub(r"noia = \S+ noib = \S+ noic = \S+ em = \S+ ef = \S+", "", t))}
    rows = []
    for n, (tag, ed) in var.items():
        lib = model_variant(tag, ed)
        d = op_bench(lib=lib)["dev"]
        rows.append(dict(variant=n, gmro_M9=d["M9P"]["gm"] / d["M9P"]["gds"], gmro_M3=d["M3P"]["gm"] / d["M3P"]["gds"], **summary(lib=lib)))
    save("sensitivity.csv", rows)
    f, s, c = noise_bench(lib=DATA / "lib_fl.lib"); np.savez(DATA / "noise_flicker.npz", f=f, s=s, c=c)
    R["noise_fl_from"] = {str(lo): float(np.sqrt(c[np.searchsorted(f, .999e10)] ** 2 - np.interp(lo, f, c) ** 2) * 1e6) for lo in (1, 1e3, 1e4, 1e5, 1e6)}

    print(f"{n_mc} Monte Carlo runs")
    rng = np.random.default_rng(2026)
    save("mc.csv", list(pool.map(mc_one, [(i, draw(rng)) for i in range(n_mc)])))
    print("latch study"); latch_study(n_mc, R)
    json.dump(R, open(DATA / "nominal.json", "w"), indent=1, default=float)
    print("done")


if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--mc", type=int, default=1000)
    main(p.parse_args().mc)
