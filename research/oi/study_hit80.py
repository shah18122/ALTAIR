#!/usr/bin/env python3
"""research/oi/study_hit80.py -- is any direction call right 80% of the time, at any timeframe or
under any condition? Pre-registered in HYPOTHESES_HIT80.md.

Step 1, intraday: 1-60 minutes on the recorded sessions (1-minute bars with OI and IV decoded from
the tape, as kept in altair-data: DIR/bars/<day>.csv.gz and DIR/chain_iv/<day>.csv.gz).
Step 3, daily: 1-20 sessions on the NSE end-of-day tables (results/signals_daily.csv.gz,
results/flows_daily.csv.gz) with FYERS daily index bars.
Writes results/hit80_trials.csv and RESULTS_HIT80.md.

    python3 research/oi/study_hit80.py --minutes DIR
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "quant"))
import live  # noqa: E402
import study as st  # noqa: E402
import study_live as sl  # noqa: E402

RESULTS = HERE / "results"
SESSION = 375                                   # 1-minute bars 09:15 .. 15:29
H_MIN = (1, 5, 15, 30, 60)
LOOKBACK = (1, 5, 15, 30, 60)
H_DAY = (1, 2, 3, 5, 10, 20)
N_MIN = {"intraday": 20, "daily": 30}
SCREEN, SCREEN2 = 0.80, 0.60
DEV_END = pd.Timestamp("2022-12-31")
SIGNED_MIN = ["MOM", "SPOT", "BASIS", "W", "PCR", "IV", "SKEW", "VIX", "D", "AGREE", "OICENTRE",
              "STRONG_MOM", "STRONG_W", "STRONG_PCR", "STRONG_IV", "STRONG_VIX", "STRONG_BASIS"]
EVENT_MIN = ["LB", "SB", "SC", "LU", "VOLSURGE"]
FLAT_MIN = ["VWAP", "ORB", "GAP", "TIME_0915", "TIME_1000", "TIME_1130", "TIME_1330"]   # no lookback
STRONG_OF = {"STRONG_MOM": "MOM", "STRONG_W": "W", "STRONG_PCR": "PCR", "STRONG_IV": "IV",
             "STRONG_VIX": "VIX", "STRONG_BASIS": "BASIS"}
TIME_BUCKETS = {"TIME_0915": (0, 45), "TIME_1000": (45, 135), "TIME_1130": (135, 255), "TIME_1330": (255, SESSION)}
FLAGS = ["A0", "A1", "A2", "A3", "A4", "A5", "A6"]
BUILD = {"long build-up": "LB", "short build-up": "SB", "short covering": "SC", "long unwinding": "LU"}


# ---- statistics --------------------------------------------------------------------------------

def holm(ps) -> np.ndarray:
    p = np.asarray(ps, dtype=float)
    adj = np.empty(len(p))
    run = 0.0
    for r, k in enumerate(np.argsort(p)):
        run = max(run, (len(p) - r) * p[k])
        adj[k] = min(1.0, run)
    return adj


def luck80(n: int) -> float:
    """Chance that a coin-flip setup looks 80%+ right on n calls, either way round."""
    if n <= 0:
        return 0.0
    k = math.ceil(SCREEN * n - 1e-9)
    return float(min(1.0, 2 * stats.binom.sf(k - 1, n, 0.5)))


def evaluate(call: np.ndarray, y: np.ndarray, half: np.ndarray, base_up: float,
             move: np.ndarray | None = None) -> dict:
    """call: -1/0/+1 (NaN = none) per forecast, y: sign of the move, half: 0 first, 1 second,
    move: the move itself (points, or bp). The way round (follow or fade, up or down) is picked
    on the first half only."""
    ok = np.isfinite(call) & (call != 0) & np.isfinite(y) & (y != 0)
    dv, ho = ok & (half == 0), ok & (half == 1)
    n_dev = int(dv.sum())
    follow = int((call[dv] == y[dv]).sum())
    way = 1 if follow >= n_dev - follow else -1
    hits_dev = max(follow, n_dev - follow)
    c = way * call[ho]
    n_hold = int(ho.sum())
    hits_hold = int((c == y[ho]).sum())
    null = 0.5
    if n_hold:
        null = max(0.5, float(np.mean(np.where(c > 0, base_up, 1 - base_up))))
    p = float(stats.binom.sf(hits_hold - 1, n_hold, null)) if n_hold else math.nan
    gain = float(np.mean(c * move[ho])) if move is not None and n_hold else math.nan
    return {"gain_hold": gain, "way": way, "n_dev": n_dev, "hit_dev": hits_dev / n_dev if n_dev else math.nan,
            "n_hold": n_hold, "hit_hold": hits_hold / n_hold if n_hold else math.nan,
            "null": null, "p": p, "luck80": luck80(n_dev)}


def declutter(pos: np.ndarray, fire: np.ndarray, h: int) -> np.ndarray:
    """Keep a firing day only if it is at least h sessions after the last one kept."""
    keep = np.zeros(len(pos), dtype=bool)
    last = -10 ** 9
    for i in np.flatnonzero(fire):
        if pos[i] - last >= h:
            keep[i] = True
            last = pos[i]
    return keep


# ---- step 1: intraday --------------------------------------------------------------------------

def session(m: pd.DataFrame, day: str, u: str) -> dict | None:
    """One index's 1-minute arrays for a session (NaN before the recording starts)."""
    d0 = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15)
    grid = pd.date_range(d0, periods=SESSION, freq="min")
    end = d0 + pd.Timedelta(minutes=SESSION)
    today = m[(m.t >= d0) & (m.t < end)]

    def line(rows: pd.DataFrame, col: str, fill: bool = True) -> np.ndarray:
        s = rows.drop_duplicates("t", keep="last").set_index("t")[col].reindex(grid)
        return (s.ffill() if fill else s.fillna(0.0)).to_numpy(float, copy=True)

    ix = today[today.fyers == live.INDEX_OF[u]]
    fu = today[(today.kind == "future") & (today.underlying == u)]
    if ix.empty or fu.empty:
        return None
    fu = fu[fu.expiry == fu.expiry.min()]
    idx = line(ix, "close")
    start = int(np.argmax(np.isfinite(idx)))
    prev = m[(m.fyers == live.INDEX_OF[u]) & (m.t < d0)]
    gap = math.nan
    if len(prev) and start == 0:
        gap = float(ix.sort_values("t").open.iloc[0] - prev.sort_values("t").close.iloc[-1])
    a = {"start": start, "idx": idx, "fut": line(fu, "close"), "fhi": line(fu, "high"),
         "flo": line(fu, "low"), "fvol": line(fu, "volume", fill=False), "foi": line(fu, "oi"),
         "vix": line(today[today.fyers == live.VIX], "close"), "gap": gap}
    op = m[(m.underlying == u) & m.kind.isin(["call", "put"]) & (m.t < end)]
    strikes = np.unique(op.strike.dropna().to_numpy(float))
    a["strikes"], a["step"] = strikes, live.strike_step(strikes)
    for right, kind in (("c", "call"), ("p", "put")):
        rows = op[op.kind == kind]
        for col in ("oi", "iv"):
            p = rows.pivot_table(index="t", columns="strike", values=col, aggfunc="last")
            p = p.reindex(p.index.union(grid)).ffill().reindex(grid).reindex(columns=strikes)
            x = p.to_numpy(float, copy=True)
            x[:start] = np.nan
            a[f"{col}{right}"] = x
        today_rows = rows[rows.t >= d0]
        v = today_rows.pivot_table(index="t", columns="strike", values="volume", aggfunc="sum")
        v = v.reindex(grid).reindex(columns=strikes).fillna(0.0).to_numpy(float, copy=True)
        v[:start] = 0.0
        a[f"cvol{right}"] = np.cumsum(v, axis=0)          # volume traded since the open, per strike
    for k in ("fut", "fhi", "flo", "foi", "vix"):
        a[k][:start] = np.nan
    a["fvol"][:start] = 0.0
    # ATM strike per minute, ATM IV and skew (put two strikes below minus call two above)
    atm = np.full(SESSION, -1)
    fin = np.isfinite(idx)
    if len(strikes):
        atm[fin] = np.abs(strikes[None, :] - idx[fin, None]).argmin(axis=1)
    a["atm"] = atm
    ivatm, skew = np.full(SESSION, np.nan), np.full(SESSION, np.nan)
    pos = {k: j for j, k in enumerate(strikes)}
    for i in np.flatnonzero(atm >= 0):
        j = atm[i]
        v = [a["ivc"][i, j], a["ivp"][i, j]]
        v = [x for x in v if np.isfinite(x) and x > 0]
        if v:
            ivatm[i] = float(np.mean(v))
        lo, hi = pos.get(strikes[j] - 2 * a["step"]), pos.get(strikes[j] + 2 * a["step"])
        if lo is not None and hi is not None:
            skew[i] = a["ivp"][i, lo] - a["ivc"][i, hi]
    a["ivatm"], a["skew"] = ivatm, skew
    tp = (a["fhi"] + a["flo"] + a["fut"]) / 3
    pv = np.nancumsum(np.where(np.isfinite(tp), tp, 0) * a["fvol"])
    cv = np.cumsum(a["fvol"])
    with np.errstate(invalid="ignore", divide="ignore"):
        a["vwap"] = np.where(cv > 0, pv / cv, np.nan)
        cs, ps = np.nansum(a["oic"], axis=1), np.nansum(a["oip"], axis=1)
        a["pcr"] = np.where(cs > 0, ps / cs, np.nan)
    a["pcr"][:start] = np.nan
    return a


def raw(a: dict, L: int) -> dict:
    """Changes over the last L minutes at every minute (NaN where t - L is before the start)."""
    i = np.arange(SESSION)
    j = i - L
    ok = j >= a["start"]

    def chg(x: np.ndarray) -> np.ndarray:
        out = np.full(SESSION, np.nan)
        out[ok] = x[i[ok]] - x[j[ok]]
        return out

    r = {"MOM": chg(a["fut"]), "SPOT": chg(a["idx"]), "BASIS": chg(a["fut"] - a["idx"]),
         "PCR": chg(a["pcr"]), "IV": chg(a["ivatm"]), "SKEW": chg(a["skew"]), "VIX": chg(a["vix"]),
         "FOI": chg(a["foi"])}
    r["VOL"] = chg(np.cumsum(a["fvol"]))           # future volume traded over the last L minutes
    with np.errstate(invalid="ignore", divide="ignore"):
        r["NFUT"] = np.where(r["VOL"] > 0, r["FOI"] / r["VOL"], np.nan)    # (fresh - squared) / volume
    W, centre = np.full(SESSION, np.nan), np.full(SESSION, np.nan)
    nc, npt = np.full(SESSION, np.nan), np.full(SESSION, np.nan)
    k, step = a["strikes"], a["step"]
    if len(k) and np.isfinite(step):
        for t in np.flatnonzero(ok):
            s = j[t]
            if a["atm"][s] < 0 or not np.isfinite(a["idx"][t]):
                continue
            near = np.abs(k - k[a["atm"][s]]) <= 5 * step + 1e-9
            dc = a["oic"][t] - a["oic"][s]
            dp = a["oip"][t] - a["oip"][s]
            W[t] = np.nansum(dp[near]) - np.nansum(dc[near])
            tot = np.where(np.isfinite(dc), dc, 0) + np.where(np.isfinite(dp), dp, 0)
            b = int(np.argmax(tot))
            centre[t] = np.sign(k[b] - a["idx"][t]) if tot[b] > 0 else 0.0
            if "cvolc" in a:
                vc = float(np.sum(a["cvolc"][t, near] - a["cvolc"][s, near]))
                vp = float(np.sum(a["cvolp"][t, near] - a["cvolp"][s, near]))
                nc[t] = np.nansum(dc[near]) / vc if vc > 0 else np.nan
                npt[t] = np.nansum(dp[near]) / vp if vp > 0 else np.nan
    r["W"], r["OICENTRE"], r["NC"], r["NP"] = W, centre, nc, npt
    r["NPC"] = npt - nc
    return r


def calls(a: dict, r: dict, thr: dict) -> dict:
    """Condition -> call per minute (-1/0/+1, NaN unknown) for one session and lookback."""
    sg = {k: np.sign(r[k]) for k in ("MOM", "SPOT", "BASIS", "W", "PCR", "IV", "SKEW", "VIX")}
    mom, foi = r["MOM"], r["FOI"]
    known = np.isfinite(mom) & np.isfinite(foi)
    F = np.where(known, np.where((mom > 0) & (foi > 0), 1.0, np.where((mom < 0) & (foi > 0), -1.0, 0.0)), np.nan)
    out = dict(sg)
    out["D"] = np.sign(F + sg["W"])
    out["AGREE"] = np.where(np.isfinite(F) & np.isfinite(sg["W"]), np.where((F != 0) & (sg["W"] == F), F, 0.0), np.nan)
    out["OICENTRE"] = r["OICENTRE"]
    for name, base in STRONG_OF.items():
        x = r[base]
        out[name] = np.where(np.isfinite(x), np.where(np.abs(x) >= thr[base], np.sign(x), 0.0), np.nan)
    for code, (dp, do) in {"LB": (1, 1), "SB": (-1, 1), "SC": (1, -1), "LU": (-1, -1)}.items():
        out[code] = np.where(known, ((np.sign(mom) == dp) & (np.sign(foi) == do)).astype(float), np.nan)
    out["VOLSURGE"] = np.where(np.isfinite(r["VOL"]), (r["VOL"] >= thr["VOL"]).astype(float), np.nan)
    return out


FRESH = ["VLB", "VSB", "VSC", "VLU", "VCHURN", "FRESH_PC", "STRONG_FRESH_PC", "BUILDING", "SQUARING", "D_V"]
TWIN = {"VLB": "LB", "VSB": "SB", "VSC": "SC", "VLU": "LU", "FRESH_PC": "W", "STRONG_FRESH_PC": "STRONG_W", "D_V": "D"}


def fresh_calls(a: dict, r: dict, thr: dict) -> dict:
    """HYPOTHESES_FRESH.md: the same build-ups and OI flows, checked against the volume."""
    mom, foi, nf, npc = r["MOM"], r["FOI"], r["NFUT"], r["NPC"]
    known = np.isfinite(mom) & np.isfinite(foi) & np.isfinite(nf)
    strong = np.abs(nf) >= thr["NFUT"]
    out = {}
    for code, (dp, do) in {"VLB": (1, 1), "VSB": (-1, 1), "VSC": (1, -1), "VLU": (-1, -1)}.items():
        out[code] = np.where(known, ((np.sign(mom) == dp) & (np.sign(foi) == do) & strong).astype(float), np.nan)
    out["VCHURN"] = np.where(np.isfinite(nf), (np.abs(nf) <= thr["NFUT_LO"]).astype(float), np.nan)
    out["FRESH_PC"] = np.sign(npc)
    out["STRONG_FRESH_PC"] = np.where(np.isfinite(npc), np.where(np.abs(npc) >= thr["NPC"], np.sign(npc), 0.0), np.nan)
    both = np.isfinite(r["NC"]) & np.isfinite(r["NP"])
    out["BUILDING"] = np.where(both, ((r["NC"] > 0) & (r["NP"] > 0)).astype(float), np.nan)
    out["SQUARING"] = np.where(both, ((r["NC"] < 0) & (r["NP"] < 0)).astype(float), np.nan)
    fv = np.where(known, np.where(out["VLB"] == 1, 1.0, np.where(out["VSB"] == 1, -1.0, 0.0)), np.nan)
    out["D_V"] = np.sign(fv + np.sign(npc))
    return out


def flat_calls(a: dict) -> dict:
    i = np.arange(SESSION)
    live_ = i >= a["start"]
    out = {"VWAP": np.where(live_, np.sign(a["fut"] - a["vwap"]), np.nan)}
    orb = np.full(SESSION, np.nan)
    if a["start"] == 0:
        hi, lo = np.nanmax(a["fhi"][:15]), np.nanmin(a["flo"][:15])
        orb[15:] = np.where(a["fut"][15:] > hi, 1.0, np.where(a["fut"][15:] < lo, -1.0, 0.0))
    out["ORB"] = orb
    out["GAP"] = np.where(live_, np.sign(a["gap"]) if np.isfinite(a["gap"]) else np.nan, np.nan)
    for name, (lo_, hi_) in TIME_BUCKETS.items():
        out[name] = np.where(live_, ((i >= lo_) & (i < hi_)).astype(float), np.nan)
    return out


def intraday(minutes: Path, days: list[str], family: str = "hit80") -> tuple[pd.DataFrame, list[str]]:
    sessions = {}
    for day in days:
        b = minutes / "bars" / f"{day}.csv.gz"
        c = minutes / "chain_iv" / f"{day}.csv.gz"
        if not b.exists():
            continue
        m = live.load_minutes(pd.read_csv(b, low_memory=False), pd.read_csv(c, low_memory=False) if c.exists() else None,
                              pd.Timestamp(day).date())
        for u in live.INDEX_OF:
            a = session(m, day, u)
            if a is not None:
                sessions[(day, u)] = a
    used = sorted({d for d, _ in sessions})
    dev_days = sl_dev(used)
    raws = {(d, u, L): raw(a, L) for (d, u), a in sessions.items() for L in LOOKBACK}
    thr = {}
    for u in live.INDEX_OF:
        for L in LOOKBACK:
            dev = [raws[(d, uu, LL)] for (d, uu, LL) in raws if uu == u and LL == L and d in dev_days]
            for base in set(STRONG_OF.values()):
                x = np.abs(np.concatenate([r[base] for r in dev]))
                thr[(u, L, base)] = float(np.nanpercentile(x[np.isfinite(x)], 80)) if np.isfinite(x).any() else math.inf
            v = np.concatenate([r["VOL"] for r in dev])
            thr[(u, L, "VOL")] = float(np.nanpercentile(v[np.isfinite(v)], 80)) if np.isfinite(v).any() else math.inf
            for base in ("NFUT", "NPC"):
                x = np.abs(np.concatenate([r[base] for r in dev]))
                x = x[np.isfinite(x)]
                thr[(u, L, base)] = float(np.percentile(x, 80)) if len(x) else math.inf
                if base == "NFUT":
                    thr[(u, L, "NFUT_LO")] = float(np.percentile(x, 20)) if len(x) else -math.inf
    rows = []
    for u in live.INDEX_OF:
        for h in H_MIN:
            base_up = up_share([sessions[(d, uu)] for (d, uu) in sessions if uu == u and d not in dev_days], h)
            per = {}                                    # (condition, L) -> lists of call, y, half
            for (d, uu), a in sessions.items():
                if uu != u:
                    continue
                mv = np.full(SESSION, np.nan)
                mv[:SESSION - h] = a["fut"][h:] - a["fut"][:SESSION - h]
                y = np.sign(mv)
                half = 0 if d in dev_days else 1
                build = calls if family == "hit80" else fresh_calls
                sets = ([(0, flat_calls(a))] if family == "hit80" else []) + [
                    (L, build(a, raws[(d, u, L)], {k[2]: v for k, v in thr.items() if k[0] == u and k[1] == L}))
                    for L in LOOKBACK]
                for L, cs in sets:
                    for name, c in cs.items():
                        i0 = a["start"] + L
                        if name == "ORB":
                            i0 = max(i0, 15)
                        t = np.arange(i0, SESSION - h, h)
                        acc = per.setdefault((name, L), ([], [], [], []))
                        acc[0].append(c[t])
                        acc[1].append(y[t])
                        acc[2].append(np.full(len(t), half))
                        acc[3].append(mv[t])
            for (name, L), (c, y, hf, mvs) in per.items():
                e = evaluate(np.concatenate(c), np.concatenate(y), np.concatenate(hf), base_up, np.concatenate(mvs))
                rows.append({"step": "intraday", "index": u, "condition": name, "lookback": L or "",
                             "horizon": f"{h} min", "h": h, **e})
    intraday.sessions = sessions
    return pd.DataFrame(rows), used


def sl_dev(days: list[str]) -> set[str]:
    return {d for d in days if d < "2026-12-01"}


def up_share(sessions: list[dict], h: int) -> float:
    ups = downs = 0
    for a in sessions:
        y = np.sign(a["fut"][h:] - a["fut"][:SESSION - h])
        ups += int((y > 0).sum())
        downs += int((y < 0).sum())
    return ups / (ups + downs) if ups + downs else 0.5


# ---- step 3: daily ------------------------------------------------------------------------------

def daily() -> pd.DataFrame:
    sig = pd.read_csv(RESULTS / "signals_daily.csv.gz", parse_dates=["day"])
    fl = pd.read_csv(RESULTS / "flows_daily.csv.gz", parse_dates=["day"])[["day", "symbol"] + FLAGS]
    df = sig.merge(fl, on=["day", "symbol"], how="left")
    vix = st.fyers_daily("indiavix").close
    rows = []
    for sym, g in df.groupby("symbol"):
        g = g.sort_values("day").set_index("day")
        g = g[g.index >= st.WARM_END]
        sp = st.fyers_daily(st.SPOT[sym])
        idx, op, cl = sp.index, sp.open.to_numpy(float), sp.close.to_numpy(float)
        n = len(idx)
        pos = idx.searchsorted(g.index, side="right")             # entry session t+1
        here = idx.searchsorted(g.index, side="left")
        has = (here < n) & (idx[np.minimum(here, n - 1)] == g.index)
        lc = np.log(cl)
        r1 = np.full(len(g), np.nan)
        ok = has & (here >= 1)
        r1[ok] = lc[here[ok]] - lc[here[ok] - 1]
        streak = np.full(len(g), np.nan)
        ok3 = has & (here >= 3)
        for k in np.flatnonzero(ok3):
            s = np.sign(np.diff(lc[here[k] - 3: here[k] + 1]))
            streak[k] = s[0] if (s[0] != 0 and (s == s[0]).all()) else 0.0
        gap = np.full(len(g), np.nan)
        okg = has & (pos < n)
        gap[okg] = np.sign(op[pos[okg]] - cl[here[okg]])
        dev = (g.index <= DEV_END)

        def q(x: np.ndarray, pct: float) -> float:
            v = x[dev & np.isfinite(x)]
            return float(np.percentile(v, pct)) if len(v) else math.nan

        sigs = g[st.SIGS].to_numpy(float)
        cons = np.nansum(sigs, axis=1)
        vx = vix.reindex(g.index).ffill().to_numpy(float)
        vchg = vix.diff().reindex(g.index).to_numpy(float)
        pcr, fii = g.pcr.to_numpy(float), g.fii_ratio.to_numpy(float)
        spot = g.spot.to_numpy(float)
        big = q(np.abs(r1), 90)
        signed = {s: g[s].to_numpy(float) for s in st.SIGS}
        signed |= {
            "PREV": np.sign(r1),
            "BIGMOVE": np.where(np.isfinite(r1), np.where(np.abs(r1) >= big, np.sign(r1), 0.0), np.nan),
            "STREAK": streak, "GAP": gap,
            "MAXPAIN": np.sign(g.max_pain.to_numpy(float) - spot),
            "CONS3": np.where(np.abs(cons) >= 3, np.sign(cons), 0.0),
            "CONS5": np.where(np.abs(cons) >= 5, np.sign(cons), 0.0),
        }

        def ev(mask, known=None) -> np.ndarray:
            x = np.asarray(mask, dtype=float)
            return np.where(known, x, np.nan) if known is not None else x

        entry = pd.DatetimeIndex([idx[p] if p < n else pd.NaT for p in pos])
        nxt = pd.DatetimeIndex([idx[p + 1] if p + 1 < n else pd.NaT for p in pos])
        expiry = pd.to_datetime(g.expiry, errors="coerce").to_numpy()
        month = idx.to_period("M")
        rank = pd.Series(np.arange(n), index=idx).groupby(month).rank(method="first").to_numpy() - 1
        size = pd.Series(1, index=idx).groupby(month).transform("size").to_numpy()
        rk = np.array([rank[p] if p < n else np.nan for p in pos])
        sz = np.array([size[p] if p < n else np.nan for p in pos])
        events = {code: ev(g.fut_build == b) for b, code in BUILD.items()}
        events |= {a: ev(g[a].to_numpy(float) == 1, g[a].notna().to_numpy()) for a in FLAGS}
        events |= {
            "PCR_HI": ev(pcr >= q(pcr, 90), np.isfinite(pcr)), "PCR_LO": ev(pcr <= q(pcr, 10), np.isfinite(pcr)),
            "FII_HI": ev(fii >= q(fii, 90), np.isfinite(fii)), "FII_LO": ev(fii <= q(fii, 10), np.isfinite(fii)),
            "VIX_HI": ev(vx >= q(vx, 90), np.isfinite(vx)), "VIX_JUMP": ev(vchg >= q(vchg, 90), np.isfinite(vchg)),
            "PUTWALL": ev((spot - g.put_wall.to_numpy(float) >= 0) & ((spot - g.put_wall.to_numpy(float)) / spot <= 0.005)),
            "CALLWALL": ev((g.call_wall.to_numpy(float) - spot >= 0) & ((g.call_wall.to_numpy(float) - spot) / spot <= 0.005)),
            "EXPIRY": ev(entry.to_numpy() == expiry), "PRE_EXPIRY": ev(nxt.to_numpy() == expiry),
            "MONTH_END": ev(sz - rk <= 3, np.isfinite(rk)), "MONTH_START": ev(rk < 3, np.isfinite(rk)),
        }
        for wd, name in enumerate(["MON", "TUE", "WED", "THU", "FRI"]):
            events[name] = ev(entry.weekday == wd, ~entry.isna())
        conds = {k: v for k, v in signed.items()} | events
        for h in H_DAY:
            r = np.full(len(g), np.nan)
            end = np.full(len(g), np.datetime64("NaT", "ns"))
            okh = pos + h - 1 < n
            r[okh] = lc[pos[okh] + h - 1] - np.log(op[pos[okh]])
            end[okh] = idx.to_numpy()[pos[okh] + h - 1]
            half = np.where(g.index >= pd.Timestamp("2023-01-01"), 1, np.where(end <= np.datetime64(DEV_END), 0, -1))
            y = np.sign(r)
            hold = (half == 1) & np.isfinite(r) & (r != 0)
            base_up = float((r[hold] > 0).mean()) if hold.any() else 0.5
            for name, c in conds.items():
                fire = np.isfinite(c) & (c != 0) & np.isfinite(r) & (half >= 0)
                keep = declutter(pos, fire, h) if h > 1 else fire
                cc = np.where(keep, c, np.nan)
                e = evaluate(cc, y, half, base_up, r * 1e4)
                rows.append({"step": "daily", "index": sym, "condition": name, "lookback": "",
                             "horizon": f"{h} session{'s' if h > 1 else ''}", "h": h, **e})
    return pd.DataFrame(rows)


# ---- the verdict ---------------------------------------------------------------------------------

def judge(t: pd.DataFrame) -> pd.DataFrame:
    t = t.copy()
    nmin = t.step.map(N_MIN)
    t["screen80"] = (t.hit_dev >= SCREEN) & (t.n_dev >= nmin)
    t["tested80"] = t.screen80 & (t.n_hold >= nmin)
    t["holm80"] = np.nan
    if t.tested80.any():
        t.loc[t.tested80, "holm80"] = holm(t.loc[t.tested80, "p"])
    t["pass80"] = t.tested80 & (t.holm80 < 0.05) & (t.hit_hold >= SCREEN)
    t["tested60"] = (t.hit_dev >= SCREEN2) & (t.n_dev >= nmin) & (t.n_hold >= nmin)
    t["holm60"] = np.nan
    if t.tested60.any():
        t.loc[t.tested60, "holm60"] = holm(t.loc[t.tested60, "p"])
    t["real60"] = t.tested60 & (t.holm60 < 0.05)
    return t


def pct(x: float) -> str:
    return "-" if not np.isfinite(x) else f"{100 * x:.0f}%"


def name_of(r) -> str:
    way = {"follow": "", "fade": " (opposite)"}
    events = EVENT_MIN + ["VLB", "VSB", "VSC", "VLU", "VCHURN", "BUILDING", "SQUARING"]
    if r.condition in events or r.condition.startswith("TIME") or r.step == "daily" and r.condition not in SIGNED_DAILY:
        side = "up" if r.way > 0 else "down"
        lb = f", last {int(r.lookback)} min" if r.lookback not in ("", 0) and pd.notna(r.lookback) else ""
        return f"{r.condition}{lb} -> {side}"
    lb = f", last {int(r.lookback)} min" if r.lookback not in ("", 0) and pd.notna(r.lookback) else ""
    return f"{r.condition}{lb}{way['follow' if r.way > 0 else 'fade']}"


SIGNED_DAILY = set(st.SIGS) | {"PREV", "BIGMOVE", "STREAK", "GAP", "MAXPAIN", "CONS3", "CONS5"}


def write(t: pd.DataFrame, used: list[str]) -> None:
    t.to_csv(RESULTS / "hit80_trials.csv", index=False, float_format="%.6g")
    n_pass = int(t.pass80.sum())
    dev_days = [d for d in used if d < "2026-12-01"]
    L = ["# Is any direction call right 80% of the time? Results", "",
         "Pre-registered in HYPOTHESES_HIT80.md (committed before these numbers). Every setup: "
         "`results/hit80_trials.csv`. Made by `study_hit80.py`.", "",
         f"Intraday: {len(used)} recorded sessions, first half {len(dev_days)} November sessions, second half "
         f"{len(used) - len(dev_days)} December sessions; right or wrong on the near-month future. Daily: "
         "2019-02..2022 first half, 2023..2026-12-16 second half; next open to the close of day t+h.", "",
         f"**{n_pass} setup{'s' if n_pass != 1 else ''} held above 80%** (second half at least 80% right and Holm "
         f"p < 0.05 across all {int(t.tested80.sum())} setups that reached the second half).", "",
         "## The ladder", "",
         "| Step | Horizon | Setups | With enough first-half calls | 80%+ in the first half | Expected by luck | "
         "Held 80%+ | Their second half | Best real hit rate (60% family) |",
         "|---|---|---|---|---|---|---|---|---|"]
    for step, hs in (("intraday", H_MIN), ("daily", H_DAY)):
        for h in hs:
            g = t[(t.step == step) & (t.h == h)]
            nmin = N_MIN[step]
            elig = g[g.n_dev >= nmin]
            s80 = g[g.screen80]
            sec = s80[s80.n_hold >= nmin]
            secs = "-" if sec.empty else f"{pct((sec.hit_hold * sec.n_hold).sum() / sec.n_hold.sum())} right on {int(sec.n_hold.sum())} calls"
            real = g[g.real60]
            best = "none" if real.empty else f"{pct(real.hit_hold.max())} ({name_of(real.loc[real.hit_hold.idxmax()])}, {real.loc[real.hit_hold.idxmax(), 'index']})"
            L.append(f"| {step} | {g.horizon.iloc[0]} | {len(g)} | {len(elig)} | {len(s80)} | {elig.luck80.sum():.1f} | "
                     f"{int(g.pass80.sum())} | {secs} | {best} |")
        if step == "intraday":
            L.append("| to the close | close | - | - | - | - | - | only 17 sessions: fewer than 20 calls per half, cannot be tested | - |")
    L += ["", "\"Their second half\" pools the second-half calls of the setups that were 80%+ right in the first half.",
          "\"Expected by luck\" is how many coin-flip setups would look 80%+ right in the first half on the same "
          "numbers of calls, either way round.", ""]
    s80 = t[t.screen80].sort_values(["step", "hit_hold"], ascending=[False, False])
    if len(s80):
        L += ["## Every setup that was 80%+ right in the first half", "",
              "| Step | Index | Setup | Horizon | First half | Second half | p | Holm |", "|---|---|---|---|---|---|---|---|"]
        for _, r in s80.head(60).iterrows():
            L.append(f"| {r.step} | {r['index']} | {name_of(r)} | {r.horizon} | {pct(r.hit_dev)} of {r.n_dev} | "
                     f"{pct(r.hit_hold)} of {r.n_hold} | {r.p:.3g} | {'-' if pd.isna(r.holm80) else f'{r.holm80:.3g}'} |")
        if len(s80) > 60:
            L.append(f"| ... | | {len(s80) - 60} more in the CSV | | | | | |")
        L.append("")
    rare = t[(t.hit_dev >= SCREEN) & (t.n_dev >= 5) & (t.n_dev < t.step.map(N_MIN))]
    if len(rare):
        n, k = int(rare.n_hold.sum()), float((rare.hit_hold.fillna(0) * rare.n_hold).sum())
        L += ["## Rare setups", "",
              f"{len(rare)} setups were 80%+ right in the first half on 5 to 19 (intraday) or 29 (daily) calls. "
              f"Called the same way in the second half they were right {pct(k / n) if n else '-'} of {n} calls.", ""]
    real = t[t.real60].sort_values("hit_hold", ascending=False)
    L += ["## What is real at any level (first half 60%+, Holm across that family)", ""]
    if real.empty:
        L += [f"None of the {int(t.tested60.sum())} setups that were 60%+ right in the first half beat chance in the second half.", ""]
    else:
        L += ["| Step | Index | Setup | Horizon | First half | Second half | Chance level | Holm | Average move per call, second half |",
              "|---|---|---|---|---|---|---|---|---|"]
        for _, r in real.head(30).iterrows():
            unit = f"{r.gain_hold:+.1f} points" if r.step == "intraday" else f"{r.gain_hold:+.0f} bp"
            L.append(f"| {r.step} | {r['index']} | {name_of(r)} | {r.horizon} | {pct(r.hit_dev)} of {r.n_dev} | "
                     f"{pct(r.hit_hold)} of {r.n_hold} | {pct(r.null)} | {r.holm60:.3g} | {unit} |")
        L += ["", "A futures round trip costs at least 5 bp in STT alone since 2026-04-01 (config/charges.toml): "
              "about 13 NIFTY points or 32 BANKNIFTY points at today's levels, before brokerage and slippage.", ""]
    L += ["## Best first-half setups at each horizon (enough calls) and what they did next", "",
          "| Step | Horizon | Index | Setup | First half | Second half |", "|---|---|---|---|---|---|"]
    for step, hs in (("intraday", H_MIN), ("daily", H_DAY)):
        for h in hs:
            g = t[(t.step == step) & (t.h == h) & (t.n_dev >= N_MIN[step])].sort_values("hit_dev", ascending=False).head(3)
            for _, r in g.iterrows():
                L.append(f"| {step} | {r.horizon} | {r['index']} | {name_of(r)} | {pct(r.hit_dev)} of {r.n_dev} | "
                         f"{pct(r.hit_hold)} of {r.n_hold} |")
    (HERE / "RESULTS_HIT80.md").write_text("\n".join(L) + "\n")


def churn(sessions: dict) -> dict:
    """Median over sessions of |the day's OI change| / the day's volume: options and the future."""
    out = {}
    for u in live.INDEX_OF:
        o, f = [], []
        for (d, uu), a in sessions.items():
            if uu != u or a["start"] != 0:
                continue
            vo = float(a["cvolc"][-1].sum() + a["cvolp"][-1].sum())
            do = abs(float(np.nansum(a["oic"][-1]) + np.nansum(a["oip"][-1]) - np.nansum(a["oic"][0]) - np.nansum(a["oip"][0])))
            vf = float(a["fvol"].sum())
            df = abs(float(a["foi"][-1] - a["foi"][0])) if np.isfinite(a["foi"][[0, -1]]).all() else math.nan
            if vo > 0:
                o.append(do / vo)
            if vf > 0 and np.isfinite(df):
                f.append(df / vf)
        out[u] = (float(np.median(o)) if o else math.nan, float(np.median(f)) if f else math.nan, len(o))
    return out


def twins(t: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Each volume-checked setup next to its twin without volume (same index, lookback, horizon)."""
    b = base[base.step == "intraday"].copy()
    b["lookback"] = pd.to_numeric(b.lookback, errors="coerce")
    rows = []
    for _, r in t[t.condition.isin(list(TWIN))].iterrows():
        m = b[(b.condition == TWIN[r.condition]) & (b["index"] == r["index"]) & (b.h == r.h)
              & (b.lookback == float(r.lookback))]
        if len(m):
            o = m.iloc[0]
            rows.append({"condition": r.condition, "twin": o.condition, "index": r["index"], "lookback": r.lookback, "h": r.h,
                         "n_hold": r.n_hold, "hit_hold": r.hit_hold, "twin_n_hold": o.n_hold, "twin_hit_hold": o.hit_hold})
    return pd.DataFrame(rows)


def write_fresh(t: pd.DataFrame, used: list[str], sessions: dict) -> None:
    t.to_csv(RESULTS / "fresh_trials.csv", index=False, float_format="%.6g")
    base = pd.read_csv(RESULTS / "hit80_trials.csv")
    tw = twins(t, base)
    ok = tw[(tw.n_hold >= N_MIN["intraday"]) & (tw.twin_n_hold >= N_MIN["intraday"])]
    wins, losses = int((ok.hit_hold > ok.twin_hit_hold).sum()), int((ok.hit_hold < ok.twin_hit_hold).sum())
    sign_p = float(stats.binomtest(wins, wins + losses, 0.5).pvalue) if wins + losses else math.nan
    real = t[t.real60].sort_values("hit_hold", ascending=False)
    by_sign = bool(np.isfinite(sign_p) and sign_p < 0.05 and wins > losses)
    pool_v = float((ok.hit_hold * ok.n_hold).sum() / ok.n_hold.sum()) if len(ok) else math.nan
    pool_t = float((ok.twin_hit_hold * ok.twin_n_hold).sum() / ok.twin_n_hold.sum()) if len(ok) else math.nan
    med = float(np.median(ok.hit_hold - ok.twin_hit_hold)) if len(ok) else math.nan
    if not real.empty:
        verdict = "volume sharpens the direction call"
    elif by_sign:
        verdict = ("it passes the pre-registered sign test, but the gain is too small to use: "
                   f"pooled, the volume-checked calls were right {pct(pool_v)} of the time and their twins {pct(pool_t)}")
    else:
        verdict = "volume does not sharpen the direction call"
    dev_days = [d for d in used if d < "2026-12-01"]
    ch = churn(sessions)
    L = ["# Fresh vs squared positions from volume: results", "",
         "Pre-registered in HYPOTHESES_FRESH.md (committed before these numbers). Every setup: "
         "`results/fresh_trials.csv`. Made by `study_hit80.py --fresh`.", "",
         f"{len(used)} recorded sessions: first half {len(dev_days)} November sessions, second half "
         f"{len(used) - len(dev_days)} December sessions; right or wrong on the near-month future.", "",
         "## What the split shows", "",
         "| Index | Day's OI change / day's volume, options | Same, future | Sessions |", "|---|---|---|---|"]
    for u, (o, f, n) in ch.items():
        L.append(f"| {u} | {100 * o:.1f}% | {100 * f:.1f}% | {n} |")
    L += ["", "So on a typical day about this share of the volume built or closed positions overnight; the rest "
          "was opened and closed the same day.", "",
          f"## Verdict: **{verdict}**", "",
          f"- 80% rule: {int(t.pass80.sum())} of {len(t)} setups held above 80% ({int(t.screen80.sum())} {'was' if int(t.screen80.sum()) == 1 else 'were'} 80%+ "
          "in the first half on 20 or more calls).",
          f"- Real at any level: {len(real)} of the {int(t.tested60.sum())} setups that were 60%+ in the first half "
          "beat chance in the second half (Holm).",
          f"- Against their twins without volume (both with 20+ second-half calls): volume ahead in {wins}, behind in "
          f"{losses}, level in {len(ok) - wins - losses}; sign test p = {sign_p:.3g}. Pooled second half: volume version "
          f"right {pct(pool_v)} of {int(ok.n_hold.sum())} calls, twins {pct(pool_t)} of {int(ok.twin_n_hold.sum())}; "
          f"median difference {100 * med:+.1f} points. The pairs share the same minutes across lookbacks and horizons, so "
          "they are not independent and the sign test overstates the evidence.",
          "- The pre-registration lists 10 conditions but counted 9 (450 setups); all 10 listed were run (500 setups).", ""]
    if not real.empty:
        L += ["| Index | Setup | Horizon | First half | Second half | Chance level | Holm | Average move per call |",
              "|---|---|---|---|---|---|---|---|"]
        for _, r in real.iterrows():
            L.append(f"| {r['index']} | {name_of(r)} | {r.horizon} | {pct(r.hit_dev)} of {r.n_dev} | {pct(r.hit_hold)} of "
                     f"{r.n_hold} | {pct(r.null)} | {r.holm60:.3g} | {r.gain_hold:+.1f} points |")
        L.append("")
    L += ["## Volume-checked setups next to their twins (second half, average over lookbacks and horizons)", "",
          "| Setup | Twin | Pairs | Volume version right | Twin right |", "|---|---|---|---|---|"]
    for c in TWIN:
        g = ok[ok.condition == c]
        if len(g):
            L.append(f"| {c} | {TWIN[c]} | {len(g)} | {pct((g.hit_hold * g.n_hold).sum() / g.n_hold.sum())} | "
                     f"{pct((g.twin_hit_hold * g.twin_n_hold).sum() / g.twin_n_hold.sum())} |")
    L += ["", "## The ladder", "",
          "| Horizon | Setups | With enough first-half calls | 80%+ in the first half | Expected by luck | Held 80%+ |",
          "|---|---|---|---|---|---|"]
    for h in H_MIN:
        g = t[t.h == h]
        elig = g[g.n_dev >= N_MIN["intraday"]]
        L.append(f"| {h} min | {len(g)} | {len(elig)} | {int(g.screen80.sum())} | {elig.luck80.sum():.1f} | {int(g.pass80.sum())} |")
    L += ["", "## Best first-half setups at each horizon (enough calls) and what they did next", "",
          "| Horizon | Index | Setup | First half | Second half |", "|---|---|---|---|---|"]
    for h in H_MIN:
        g = t[(t.h == h) & (t.n_dev >= N_MIN["intraday"])].sort_values("hit_dev", ascending=False).head(3)
        for _, r in g.iterrows():
            L.append(f"| {r.horizon} | {r['index']} | {name_of(r)} | {pct(r.hit_dev)} of {r.n_dev} | {pct(r.hit_hold)} of {r.n_hold} |")
    (HERE / "RESULTS_FRESH.md").write_text("\n".join(L) + "\n")
    print(f"fresh: setups {len(t)}, screened {int(t.screen80.sum())}, pass80 {int(t.pass80.sum())}, real60 {len(real)}, "
          f"twins {wins}-{losses} p={sign_p:.3g}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--minutes", type=Path, required=True, help="folder with bars/ and chain_iv/ per day")
    ap.add_argument("--fresh", action="store_true", help="the fresh vs squared addendum (HYPOTHESES_FRESH.md)")
    a = ap.parse_args(argv)
    if a.fresh:
        tf, used = intraday(a.minutes, sl.DAYS, "fresh")
        write_fresh(judge(tf), used, intraday.sessions)
        return 0
    ti, used = intraday(a.minutes, sl.DAYS)
    td = daily()
    t = judge(pd.concat([ti, td], ignore_index=True))
    write(t, used)
    print(f"setups {len(t)}, screened {int(t.screen80.sum())}, tested {int(t.tested80.sum())}, "
          f"pass80 {int(t.pass80.sum())}, real60 {int(t.real60.sum())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
