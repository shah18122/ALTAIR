"""research/mtf/study.py -- the pre-registered multi-timeframe trend test (HYPOTHESES.md).

    python3 -I research/mtf/study.py --drive /path/drive_ticks --data /path/altair-data --out research/mtf
Writes RESULTS.md and results/trials.csv.
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import binomtest

TFS = (1, 3, 5, 15, 30, 60, "D")
OPEN_MIN = 9 * 60 + 15
DEV_END, HOLD_START = pd.Timestamp("2021-12-31"), pd.Timestamp("2022-01-01")
UNANIMITY = {"U{1,5,15}": (1, 5, 15), "U{5,15,60}": (5, 15, 60), "U{15,60,D}": (15, 60, "D"),
             "U{3,15,60}": (3, 15, 60), "U{all}": TFS}
FILTERS = {"F(1|15)": (1, 15), "F(5|60)": (5, 60), "F(15|60)": (15, 60), "F(15|D)": (15, "D"), "F(60|D)": (60, "D")}


# ---- data ----------------------------------------------------------------------------------

def load_drive(path: Path) -> pd.DataFrame:
    d = pd.read_csv(path)
    d["t"] = pd.to_datetime(d.time).dt.tz_localize(None)
    return d[["t", "open", "high", "low", "close"]]


def load_fyers(data: Path, und: str) -> pd.DataFrame:
    out = []
    for f in sorted((data / "bars").glob("*/*.csv.gz")):
        b = pd.read_csv(f, usecols=["time", "fyers", "kind", "underlying", "expiry", "open", "high", "low", "close"])
        b = b[(b.kind == "future") & (b.underlying == und)]
        if b.empty:
            continue
        b["t"] = pd.to_datetime(b.time).dt.tz_localize(None)
        b = b[b.t.dt.date.astype(str) == f.name[:10]]
        if b.empty:
            continue
        b = b[b.expiry == b.expiry.min()]                    # the near month
        out.append(b[["t", "open", "high", "low", "close"]])
    return pd.concat(out).sort_values("t").reset_index(drop=True) if out else pd.DataFrame()


def clean(d: pd.DataFrame) -> pd.DataFrame:
    m = d.t.dt.hour * 60 + d.t.dt.minute
    d = d[(m >= OPEN_MIN) & (m <= 15 * 60 + 29)].drop_duplicates("t").sort_values("t").reset_index(drop=True)
    return d


# ---- per-timeframe classifier ---------------------------------------------------------------

def tf_bars(d: pd.DataFrame, tf) -> pd.DataFrame:
    """Bars of one TF with the time they become known (`avail`)."""
    day = d.t.dt.normalize()
    if tf == "D":
        g = d.groupby(day)
        b = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})
        b["avail"] = b.index + pd.Timedelta(days=1)            # known before the next session
        return b.reset_index(drop=True)
    m = d.t.dt.hour * 60 + d.t.dt.minute - OPEN_MIN
    key = day + pd.to_timedelta((m // tf) * tf + OPEN_MIN, unit="m")
    g = d.groupby(key)
    b = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})
    b["avail"] = b.index + pd.Timedelta(minutes=tf)
    return b.reset_index(drop=True)


def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def structure(h: np.ndarray, l: np.ndarray, k: int = 2) -> np.ndarray:
    """+1 HH+HL, -1 LH+LL, 0 otherwise, from fractal swings confirmed k bars later."""
    n = len(h)
    st = np.zeros(n)
    sh, sl = [], []
    for i in range(n):
        j = i - k
        if j >= k:
            if h[j] == h[j - k:j + k + 1].max() and h[j] > h[j - k:j].max():
                sh.append(h[j])
            if l[j] == l[j - k:j + k + 1].min() and l[j] < l[j - k:j].min():
                sl.append(l[j])
        if len(sh) >= 2 and len(sl) >= 2:
            if sh[-1] > sh[-2] and sl[-1] > sl[-2]:
                st[i] = 1
            elif sh[-1] < sh[-2] and sl[-1] < sl[-2]:
                st[i] = -1
    return st


def classify(b: pd.DataFrame) -> pd.DataFrame:
    c, h, l = b.close.to_numpy(), b.high.to_numpy(), b.low.to_numpy()
    e9, e21 = ema(c, 9), ema(c, 21)
    pc = np.r_[c[0], c[:-1]]
    tr = np.maximum(h - l, np.maximum(abs(h - pc), abs(l - pc)))
    atr = pd.Series(tr).rolling(14, min_periods=14).mean().to_numpy()
    z = np.clip((c - e21) / np.where(atr > 0, atr, np.nan), -1, 1)
    st = structure(h, l)
    s = 0.4 * z + 0.3 * np.sign(e9 - e21) + 0.3 * st
    return pd.DataFrame({"avail": b.avail, "s": s, "st": st})


# ---- decision points and targets --------------------------------------------------------------

def decisions(d: pd.DataFrame, H: int) -> pd.DataFrame:
    """Close at t (minute END) and at t+H; t every H minutes from 09:30."""
    px = d.set_index(d.t + pd.Timedelta(minutes=1)).close          # value known at minute end
    days = d.t.dt.normalize().unique()
    ts = []
    for day in days:
        t = day + pd.Timedelta(minutes=9 * 60 + 30)
        while t + pd.Timedelta(minutes=H) <= day + pd.Timedelta(minutes=15 * 60 + 30):
            ts.append(t)
            t += pd.Timedelta(minutes=H)
    ts = pd.DatetimeIndex(ts)
    p0 = px.reindex(ts).to_numpy()
    p1 = px.reindex(ts + pd.Timedelta(minutes=H)).to_numpy()
    out = pd.DataFrame({"t": ts, "p0": p0, "p1": p1}).dropna()
    out["y"] = np.sign(out.p1 - out.p0)
    return out[out.y != 0].reset_index(drop=True)


def day_regimes(d: pd.DataFrame, hv_cut: float | None) -> tuple[pd.Series, float]:
    g = d.groupby(d.t.dt.normalize())
    o, c, h, l = g.open.first(), g.close.last(), g.high.max(), g.low.min()
    eff = (c - o).abs() / (h - l).replace(0, np.nan)
    rng = (h - l) / o
    cut = hv_cut if hv_cut is not None else float(rng[rng.index <= DEV_END].quantile(0.8))
    reg = pd.Series("normal", index=o.index)
    reg[eff >= 0.5] = "trend"
    reg[eff <= 0.25] = "sideways"
    reg = reg.where(rng < cut, reg + "+highvol")
    return reg, cut


def scores_at(d: pd.DataFrame, pts: pd.DataFrame) -> pd.DataFrame:
    out = pts.copy()
    for tf in TFS:
        cl = classify(tf_bars(d, tf))
        i = np.searchsorted(cl.avail.to_numpy(), out.t.to_numpy(), side="right") - 1
        ok = i >= 0
        s = np.full(len(out), np.nan)
        st = np.full(len(out), np.nan)
        s[ok] = cl.s.to_numpy()[i[ok]]
        st[ok] = cl.st.to_numpy()[i[ok]]
        out[f"s{tf}"], out[f"st{tf}"] = s, st
    return out


def calls(x: pd.DataFrame) -> dict[str, np.ndarray]:
    """Every candidate's call per decision point: +1 / -1 / 0 (no call)."""
    c = {}
    sig = {tf: np.where(np.abs(x[f"s{tf}"]) >= 0.2, np.sign(x[f"s{tf}"]), 0.0) for tf in TFS}
    sig = {tf: np.nan_to_num(v) for tf, v in sig.items()}
    for tf in TFS:
        c[f"TF {tf}"] = sig[tf]
    for name, set_ in UNANIMITY.items():
        a = np.vstack([sig[t] for t in set_])
        c[name] = np.where((a == 1).all(0), 1, np.where((a == -1).all(0), -1, 0))
    for name, (lo, hi) in FILTERS.items():
        c[name] = np.where(sig[lo] == sig[hi], sig[lo], 0)
    a = np.vstack([sig[t] for t in TFS])
    up, dn = (a == 1).sum(0), (a == -1).sum(0)
    c["M majority"] = np.where(up >= 4, 1, np.where(dn >= 4, -1, 0))
    avg = np.nanmean(np.vstack([np.nan_to_num(x[f"s{t}"].to_numpy()) for t in TFS]), 0)
    c["A average"] = np.where(np.abs(avg) >= 0.2, np.sign(avg), 0)
    st60 = np.nan_to_num(x["st60"].to_numpy())
    c["H hierarchy"] = np.where((sig[60] != 0) & (st60 != -sig[60]), sig[60], 0)
    return c


def wilson(k: int, n: int) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    z = 1.96
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    hw = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return mid - hw, mid + hw


def score(call: np.ndarray, x: pd.DataFrame, way: int) -> dict:
    m = call != 0
    pred = call[m] * way
    y = x.y.to_numpy()[m]
    mv = (x.p1 - x.p0).to_numpy()[m]
    n, k = int(m.sum()), int((pred == y).sum())
    lo, hi = wilson(k, n)
    up_share = float((y == 1).mean()) if n else math.nan
    base = max(up_share, 1 - up_share) if n else math.nan
    upc, dnc = pred == 1, pred == -1
    allup = (x.y.to_numpy() == 1)
    alldn = (x.y.to_numpy() == -1)
    pred_full = np.zeros(len(x))
    pred_full[m] = pred
    return {"calls": n, "coverage": n / len(x) if len(x) else math.nan, "acc": k / n if n else math.nan,
            "ci_lo": lo, "ci_hi": hi, "base": base,
            "p": binomtest(k, n, base, alternative="greater").pvalue if n and 0 < base < 1 else math.nan,
            "prec_up": float((y[upc] == 1).mean()) if upc.any() else math.nan,
            "prec_dn": float((y[dnc] == -1).mean()) if dnc.any() else math.nan,
            "rec_up": float(((pred_full == 1) & allup).sum() / allup.sum()) if allup.any() else math.nan,
            "rec_dn": float(((pred_full == -1) & alldn).sum() / alldn.sum()) if alldn.any() else math.nan,
            "false_bull": float((y[upc] == -1).mean()) if upc.any() else math.nan,
            "false_bear": float((y[dnc] == 1).mean()) if dnc.any() else math.nan,
            "pts_per_call": float((pred * mv).mean()) if n else math.nan}


def zigzag(d: pd.DataFrame, pct: float = 0.005) -> list[tuple[pd.Timestamp, int]]:
    """(time, new direction) of each confirmed-in-hindsight turn of the 1-min close."""
    c, t = d.close.to_numpy(), d.t.to_numpy()
    out, dirn, ext, ext_i = [], 0, c[0], 0
    for i in range(1, len(c)):
        if dirn >= 0:
            if c[i] > ext:
                ext, ext_i = c[i], i
            elif c[i] < ext * (1 - pct):
                out.append((t[ext_i], -1)); dirn, ext, ext_i = -1, c[i], i
        if dirn < 0:
            if c[i] < ext:
                ext, ext_i = c[i], i
            elif c[i] > ext * (1 + pct):
                out.append((t[ext_i], 1)); dirn, ext, ext_i = 1, c[i], i
    return out


def reversal_stats(d: pd.DataFrame, cl_by_tf: dict) -> dict:
    turns = zigzag(d)
    res = {}
    tt = np.array([x[0] for x in turns], dtype="datetime64[ns]")
    for tf, cl in cl_by_tf.items():
        av, s = cl.avail.to_numpy(), cl.s.to_numpy()
        det, delays = 0, []
        for j, (t0, nd) in enumerate(turns):
            t_end = tt[j + 1] if j + 1 < len(tt) else t0 + np.timedelta64(1, "D")
            i0 = np.searchsorted(av, t0, side="right")
            i1 = np.searchsorted(av, t_end, side="right")
            seg = np.where(s[i0:i1] * nd >= 0.2)[0]
            if seg.size:
                det += 1
                delays.append((av[i0 + seg[0]] - t0) / np.timedelta64(1, "m"))
        res[tf] = {"turns": len(turns), "detected": det / len(turns) if turns else math.nan,
                   "median_delay_min": float(np.median(delays)) if delays else math.nan}
    return res


def holm(p: np.ndarray) -> np.ndarray:
    p = np.asarray(p, float)
    o = np.argsort(np.nan_to_num(p, nan=1.0))
    m = np.isfinite(p).sum()
    adj = np.full_like(p, np.nan)
    run = 0.0
    for r, i in enumerate(o):
        if not np.isfinite(p[i]):
            continue
        run = max(run, min(1.0, (m - r) * p[i]))
        adj[i] = run
    return adj


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drive", type=Path, required=True)
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows, rev_rows, reg_rows = [], [], []
    for und, sub in (("NIFTY", "nifty"), ("BANKNIFTY", "banknifty")):
        d = clean(load_drive(a.drive / "fut" / sub / "1m" / "all.csv"))
        f = clean(load_fyers(a.data, und))
        reg, cut = day_regimes(d, None)
        cl_by_tf = {tf: classify(tf_bars(d[d.t >= HOLD_START], tf)) for tf in TFS if tf != "D"}
        for tf, r in reversal_stats(d[d.t >= HOLD_START], cl_by_tf).items():
            rev_rows.append({"index": und, "tf": tf, **r})
        for H in (15, 60):
            x = scores_at(d, decisions(d, H))
            xf = scores_at(pd.concat([d, f]).reset_index(drop=True), decisions(f, H)) if not f.empty else None
            dev, hold = x[x.t <= DEV_END], x[x.t >= HOLD_START]
            cd, ch = calls(dev), calls(hold)
            cf = calls(xf) if xf is not None and len(xf) else None
            for name in cd:
                sd = score(cd[name], dev, 1)
                way = 1 if not (sd["acc"] < 0.5) else -1          # continuation unless DEV says fade
                sh = score(ch[name], hold, way)
                sf = score(cf[name], xf, way) if cf is not None else {}
                rows.append({"index": und, "H": H, "candidate": name, "way": "trend" if way == 1 else "fade",
                             "dev_acc": sd["acc"], "dev_calls": sd["calls"],
                             **{f"hold_{k}": v for k, v in sh.items()},
                             "fresh_calls": sf.get("calls"), "fresh_acc": sf.get("acc"), "fresh_base": sf.get("base")})
                if H == 15:
                    rg = reg.reindex(hold.t.dt.normalize()).to_numpy()
                    for g in ("trend", "sideways", "normal+highvol", "trend+highvol", "sideways+highvol", "normal"):
                        m = rg == g
                        if m.sum() < 50:
                            continue
                        s = score(ch[name][m], hold[m], way)
                        reg_rows.append({"index": und, "candidate": name, "regime": g, "calls": s["calls"],
                                         "acc": s["acc"], "base": s["base"]})
    t = pd.DataFrame(rows)
    t["holm_p"] = holm(t.hold_p.to_numpy())
    t["pass"] = (t.hold_calls >= 200) & (t.holm_p < 0.05) & (t.fresh_acc >= t.fresh_base)
    (a.out / "results").mkdir(parents=True, exist_ok=True)
    t.to_csv(a.out / "results" / "trials.csv", index=False)
    pd.DataFrame(rev_rows).to_csv(a.out / "results" / "reversals.csv", index=False)
    pd.DataFrame(reg_rows).to_csv(a.out / "results" / "regimes.csv", index=False)
    print(t[["index", "H", "candidate", "way", "dev_acc", "hold_calls", "hold_acc", "hold_ci_lo", "hold_base",
             "holm_p", "fresh_calls", "fresh_acc", "fresh_base", "pass"]].round(3).to_string(index=False))


if __name__ == "__main__":
    main()
