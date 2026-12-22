"""Shared bench code: one netlist, strict parsing, no default values on failure."""
import os, re, subprocess, tempfile
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
LIB = ROOT / "models" / "cmos28nm_bsim4.lib"
DATA = ROOT / "results" / "data"
DATA.mkdir(parents=True, exist_ok=True)

CS, CF, CL = 1e-12, 250e-15, 350e-15
DESIGNS = {"original": ("ota_original.sp", 0.56), "revised": ("ota_revised.sp", 0.53)}
STEP = 0.5                      # ideal differential output step (V)
DEV = re.compile(r"^(M\w+) (\S+) (\S+) (\S+) (\S+) (\w+) w=([\d.]+)u l=([\d.]+)u m=(\S+)", re.M)
MULT = {"{M_M9}": 7, "{M_M11}": 18}


def use(name):
    """Select the design under test (call only while no simulations are running)."""
    global NETLIST, VICM
    f, VICM = DESIGNS[name]
    NETLIST = (ROOT / "netlists" / f).read_text()


use("revised")


class SimError(RuntimeError):
    pass


def devices():
    """(name, model, W_um, L_um, m) for every transistor in the netlist."""
    out = []
    for m in DEV.finditer(NETLIST):
        mult = MULT.get(m[9]) or int(m[9])
        out.append((m[1], m[6], float(m[7]), float(m[8]), mult))
    return out


def netlist(mismatch=None, probe_cm=False):
    """Subcircuit text, optionally with per-device (dVth, beta ratio) or a CMFB loop probe."""
    txt = NETLIST
    if mismatch:
        txt = DEV.sub(lambda m: f"{m[0]} delvto={mismatch[m[1]][0]:.6e} mulu0={mismatch[m[1]][1]:.6f}", txt)
    if probe_cm:
        txt, n = re.subn(r"^MCA vcmc vcms ", "Vprobe vcms_g vcms DC 0 AC 1\nMCA vcmc vcms_g ", txt, flags=re.M)
        assert n == 1
    return txt


def head(corner="TT", vdd=0.9, temp=27, mismatch=None, probe_cm=False, lib=None):
    lib = lib or LIB
    return f"""* generated deck
.lib "{lib}" {corner}
.lib "{lib}" MODELS
{netlist(mismatch, probe_cm)}
.temp {temp}
.options reltol=1e-5 abstol=1e-14 vntol=1e-8
VDD vdd 0 {vdd}
VSS vss 0 0
Vref vcm 0 {VICM}
"""


def feedback(vip="vip", vin="vin"):
    """Gain-of-4 capacitor network around an OTA whose outputs are vop/von."""
    return f"""CSp sp {vip} {CS}
CSn sn {vin} {CS}
CFp von {vip} {CF}
CFn vop {vin} {CF}
CLp vop 0 {CL}
CLn von 0 {CL}
"""


def run(deck, control, vectors=None):
    """Run ngspice. Returns (dict of printed scalars, ndarray of `vectors`)."""
    with tempfile.TemporaryDirectory() as d:
        dat = os.path.join(d, "o.dat")
        wr = f"set wr_singlescale\nset numdgt=12\nwrdata {dat} {vectors}\n" if vectors else ""
        f = os.path.join(d, "d.sp")
        Path(f).write_text(f"{deck}.control\nset numdgt=12\n{control}\n{wr}quit\n.endc\n.end\n")
        r = subprocess.run(["ngspice", "-b", f], capture_output=True, text=True, timeout=300, cwd=d)
        out = r.stdout + r.stderr
        if re.search(r"aborted|unrecognized|unknown parameter|doAnalyses:", out, re.I):
            raise SimError(out[-1500:])
        vals = {k.lower(): float(v) for k, v in
                re.findall(r"^\s*([^\s=]+)\s*=\s*([-+]?\d[\d.]*(?:e[-+]?\d+)?)", out, re.M | re.I)}
        arr = None
        if vectors:
            if not os.path.exists(dat):
                raise SimError(out[-1500:])
            arr = np.atleast_2d(np.loadtxt(dat))
            if not np.isfinite(arr).all():
                raise SimError("non-finite data")
        return vals, arr


def db(x):
    return 20 * np.log10(np.abs(x))


def cross(x, y, level, logx=False):
    """First crossing of y through level, linearly interpolated."""
    s = y - level
    i = np.where(np.sign(s[:-1]) != np.sign(s[1:]))[0]
    if not len(i):
        raise SimError(f"no crossing of {level}")
    i = i[0]
    a, b = (np.log(x[i]), np.log(x[i + 1])) if logx else (x[i], x[i + 1])
    c = a + (b - a) * (-s[i]) / (s[i + 1] - s[i])
    return float(np.exp(c) if logx else c)


# --------------------------------------------------------------------------- benches
def op_bench(**k):
    names = [d[0] for d in devices()]
    ctl = "op\nprint -i(VDD) v(vop) v(von) v(xota.xp) v(xota.tail) v(xota.vbn) v(xota.vcms) v(xota.vref_cm)\n"
    for n in names:
        for p in ("id", "gm", "gds", "vds", "vdsat"):
            ctl += f"print @m.xota.{n.lower()}[{p}]\n"
    v, _ = run(head(**k) + "XOTA vcm vcm vop von vdd vss OTA_2STAGE\n", ctl)
    dev = {n: {p: abs(v[f"@m.xota.{n.lower()}[{p}]"]) for p in ("id", "gm", "gds", "vds", "vdsat")} for n in names}
    return dict(idd=v["-i(vdd)"], vop=v["v(vop)"], von=v["v(von)"], vx=v["v(xota.xp)"], tail=v["v(xota.tail)"],
                vbn=v["v(xota.vbn)"], vcms=v["v(xota.vcms)"], vref=v["v(xota.vref_cm)"], dev=dev)


def offset_bench(**k):
    """Input-referred offset from a unity-gain DC servo (error = Vos/A0, negligible)."""
    deck = head(**k) + """E1 vip vcm von vop 0.5
E2 vin vcm vop von 0.5
XOTA vip vin vop von vdd vss OTA_2STAGE
.nodeset v(vop)=0.45 v(von)=0.45
"""
    v, _ = run(deck, "op\nlet vos=v(vip)-v(vin)\nlet vocm=0.5*(v(vop)+v(von))\nprint vos\nprint vocm")
    if abs(v["vos"]) > 0.05 or not 0.2 < v["vocm"] < 0.8:
        raise SimError(f"bad offset solution {v}")
    return v["vos"], v["vocm"]


def ac_bench(vos=0.0, vicm=None, cload=550e-15, f="dec 40 1 10G", **k):
    """Open loop: DM drive, CM drive, supply drive on three copies. Columns are complex."""
    deck = head(**k)
    vicm = VICM if vicm is None else vicm
    vdd = k.get("vdd", 0.9)
    deck += f"""Vc icm 0 {vicm}
Va ac 0 DC 0 AC 1
Vsup vdda 0 DC {vdd} AC 1
Vca icma 0 DC {vicm} AC 1
Vo off 0 {vos!r}
Ed1 p1 x1 ac 0 0.5
Ed2 x1 icm off 0 0.5
Ed3 n1 x2 ac 0 -0.5
Ed4 x2 icm off 0 -0.5
Ec1 p2 icma off 0 0.5
Ec2 n2 icma off 0 -0.5
Es1 p3 icm off 0 0.5
Es2 n3 icm off 0 -0.5
X1 p1 n1 op1 on1 vdd vss OTA_2STAGE
X2 p2 n2 op2 on2 vdd vss OTA_2STAGE
X3 p3 n3 op3 on3 vdda vss OTA_2STAGE
"""
    for i in "123":
        deck += f"Cp{i} op{i} 0 {cload}\nCn{i} on{i} 0 {cload}\n"
    _, a = run(deck, f"ac {f}", "v(op1) v(on1) v(op2) v(on2) v(op3) v(on3)")
    c = [a[:, 1 + 2 * i] + 1j * a[:, 2 + 2 * i] for i in range(6)]
    return dict(f=a[:, 0], adm=c[0] - c[1], acmcm=(c[2] + c[3]) / 2, acmdm=c[2] - c[3],
                apscm=(c[4] + c[5]) / 2, apsdm=c[4] - c[5])


def loop_dm(**k):
    """DM loop gain with voltage + current injection (Middlebrook), so input loading is counted once."""
    deck = head(**k)
    for s, inj in (("v", "Vp{s} gp{s} sp{s} DC 0 AC 0.5\nVn{s} gn{s} sn{s} DC 0 AC -0.5\n"),
                   ("i", "Vp{s} gp{s} sp{s} 0\nVn{s} gn{s} sn{s} 0\nIp 0 gp{s} DC 0 AC 0.5\nIn 0 gn{s} DC 0 AC -0.5\n")):
        deck += inj.format(s=s) + f"""X{s} gp{s} gn{s} op{s} on{s} vdd vss OTA_2STAGE
CSp{s} sp{s} 0 {CS}
CSn{s} sn{s} 0 {CS}
CFp{s} on{s} sp{s} {CF}
CFn{s} op{s} sn{s} {CF}
CLp{s} op{s} 0 {CL}
CLn{s} on{s} 0 {CL}
Rp{s} sp{s} vcm 1e14
Rn{s} sn{s} vcm 1e14
"""
    _, a = run(deck, "ac dec 40 10 10G", "v(spv) v(gpv) i(Vpi)")
    c = [a[:, 1 + 2 * i] + 1j * a[:, 2 + 2 * i] for i in range(3)]
    tv = -c[0] / c[1]
    # injected 0.5 A splits: i(Vpi) flows gp->sp (feedback side); the rest enters the gate
    ib, ig = c[2], 0.5 - c[2]
    ti = ib / ig
    t = (tv * ti - 1) / (tv + ti + 2)
    return a[:, 0], t


def loop_cm(**k):
    deck = head(probe_cm=True, **k) + "XOTA vip vin vop von vdd vss OTA_2STAGE\n" + feedback() + \
        "Vsp sp vcm 0\nVsn sn vcm 0\nRp vip vcm 1e14\nRn vin vcm 1e14\n"
    _, a = run(deck, "ac dec 40 10 10G", "v(xota.vcms) v(xota.vcms_g)")
    return a[:, 0], -(a[:, 1] + 1j * a[:, 2]) / (a[:, 3] + 1j * a[:, 4])


def margins(f, t):
    """DC loop gain (dB), unity-gain frequency, phase margin, gain margin (None if no -180 crossing)."""
    mag, ph = db(t), np.degrees(np.unwrap(np.angle(t)))
    fu = cross(f, mag, 0, True)
    ph -= 360 * np.ceil((np.interp(np.log(fu), np.log(f), ph) - 180) / 360)  # phase at fu in (-180, 180]
    pm = 180 + float(np.interp(np.log(fu), np.log(f), ph))
    try:
        f180 = cross(f, ph, -180, True)
        gm = -float(np.interp(np.log(f180), np.log(f), mag))
    except SimError:
        gm = None
    return dict(t0=float(mag[0]), fu=fu, pm=pm, gm=gm)


def noise_bench(rdc=1e14, **k):
    deck = head(**k) + "XOTA vip vin vop von vdd vss OTA_2STAGE\n" + feedback() + f"""Vi ac 0 DC 0 AC 1
Esp sp vcm ac 0 0.5
Esn sn vcm ac 0 -0.5
Rp vip vcm {rdc} noisy=0
Rn vin vcm {rdc} noisy=0
"""
    _, a = run(deck, "noise v(vop,von) Vi dec 40 1 100G 1\nsetplot noise1", "onoise_spectrum")
    f, s = a[:, 0], a[:, 1]
    cum = np.concatenate([[0], np.cumsum(0.5 * (s[1:] ** 2 + s[:-1] ** 2) * np.diff(f))])
    return f, s, np.sqrt(cum)


def tran_bench(step=STEP, h="10p", **k):
    """0 -> 0.5 V output step. DC path 1G/4G gives the same gain as the capacitors, as after a reset."""
    a0 = step / 4
    deck = head(**k) + "XOTA vip vin vop von vdd vss OTA_2STAGE\n" + feedback() + f"""Vs st 0 PULSE(0 {-a0} 2n 50p 50p 30n 80n)
Esp sp vcm st 0 0.5
Esn sn vcm st 0 -0.5
RSp sp vip 1G
RSn sn vin 1G
RFp von vip 4G
RFn vop vin 4G
.nodeset v(vop)=0.45 v(von)=0.45
"""
    _, a = run(deck, f"tran 10p 62n 0 {h}", "v(vop) v(von)")
    return a[:, 0], a[:, 1] - a[:, 2], (a[:, 1] + a[:, 2]) / 2


def settle(t, vod, step=STEP, tol=0.005):
    """All errors relative to the ideal step height, measured from the pre-step output."""
    v0 = float(np.interp(1.99e-9, t, vod))
    m = (t >= 2e-9) & (t <= 31.9e-9)
    tt, y = t[m] - 2e-9, vod[m] - v0
    y = y * np.sign(y[-1])
    vf = y[-1]
    e = np.abs(y - vf) - tol * step
    i = np.where(e > 0)[0][-1]
    ts = tt[i] + (tt[i + 1] - tt[i]) * e[i] / (e[i] - e[i + 1])
    v10 = float(np.interp(10e-9, tt, y))
    return dict(ts=float(ts), est=abs(vf - step) / step * 100, e10=abs(v10 - vf) / step * 100,
                etot10=abs(v10 - step) / step * 100, over=(y.max() - vf) / step * 100, v0=v0)


def cin_bench(**k):
    """Differential-mode input capacitance per side at 1 MHz, outputs loaded and following."""
    deck = head(**k) + f"""Va ac 0 DC 0 AC 1
Vi1 g1 vcm DC 0 AC 0.5
Vi2 g2 vcm DC 0 AC -0.5
XOTA g1 g2 vop von vdd vss OTA_2STAGE
CLp vop 0 {CL}
CLn von 0 {CL}
"""
    _, a = run(deck, "ac lin 1 1meg 1meg", "i(Vi1)")
    return abs(a[0, 2]) / (0.5 * 2 * np.pi * 1e6)


def swing_bench(**k):
    deck = head(**k) + """Vd d 0 0
E1 vip vcm d 0 0.5
E2 vin vcm d 0 -0.5
XOTA vip vin vop von vdd vss OTA_2STAGE
"""
    _, a = run(deck, "dc Vd -3m 3m 5u", "v(vop) v(von)")
    vod = a[:, 1] - a[:, 2]
    g = db(np.maximum(np.abs(np.gradient(vod, a[:, 0])), 1e-3))
    return vod, g


def startup_bench(ramp=1e-6, **k):
    """Supply ramp with the closed loop connected; returns final minus .op common mode and Idd ratio."""
    vdd = k.get("vdd", 0.9)
    deck = head(**k).replace(f"VDD vdd 0 {vdd}", f"VDD vdd 0 PWL(0 0 {ramp} {vdd})") + \
        "XOTA vip vin vop von vdd vss OTA_2STAGE\n" + feedback() + """Vsp sp vcm 0
Vsn sn vcm 0
RSp sp vip 1Meg
RSn sn vin 1Meg
RFp von vip 4Meg
RFn vop vin 4Meg
"""
    _, a = run(deck, "tran 2n 10u", "v(vop) v(von) i(VDD)")
    return a[:, 0], (a[:, 1] + a[:, 2]) / 2, a[:, 1] - a[:, 2], -a[:, 3]


def latch_bench(full=False, **k):
    """Force both outputs to ground for 1 us in the closed loop, release, and return (before, after) common mode."""
    deck = head(**k) + "XOTA vip vin vop von vdd vss OTA_2STAGE\n" + feedback() + """Vsp sp vcm 0
Vsn sn vcm 0
RSp sp vip 1Meg
RSn sn vin 1Meg
RFp von vip 4Meg
RFn vop vin 4Meg
.model sw sw vt=0.5 ron=10 roff=1e13
Vk kick 0 PULSE(1 0 1u 1n 1n 1 2)
S1 vop 0 kick 0 sw
S2 von 0 kick 0 sw
"""
    _, a = run(deck, "tran 2n 6u", "v(vop) v(von) v(vip)")
    c = (a[:, 1] + a[:, 2]) / 2
    if full:
        return np.column_stack([a[:, 0], c])
    return float(np.interp(.99e-6, a[:, 0], c)), float(c[-1])


def release_wave(**k):
    return latch_bench(full=True, **k)


def escape_bench(dx=0.25, **k):
    """Net pull-down at the first-stage output with both outputs stuck at 0 V.
    Returns (input-branch current, fixed-load current) with X held where M9 starts to conduct."""
    vdd = k.get("vdd", 0.9)
    deck = head(**k) + f"""Vg g 0 {CS / (CS + CF) * VICM}
XOTA g g vop von vdd vss OTA_2STAGE
Vo1 vop 0 0
Vo2 von 0 0
Vx1 xota.xp 0 {vdd - dx}
Vx2 xota.xn 0 {vdd - dx}
"""
    v, _ = run(deck, "op\nprint @m.xota.m1p[id]\nprint @m.xota.m5ap[id]\nprint @m.xota.m5bp[id]")
    return abs(v["@m.xota.m1p[id]"]), abs(v["@m.xota.m5ap[id]"]), abs(v["@m.xota.m5bp[id]"])
