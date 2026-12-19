#!/usr/bin/env python3
"""research/s1_straddle/study.py -- S1 short straddle (sell when IV >= RV forecast) on NSE daily F&O files.

The rule, the holdout and the pass tests are fixed in HYPOTHESES.md (committed before this ran).
Sell only. NIFTY weekly + BANKNIFTY monthly, 2019-2026, dev 2019-2022, holdout 2023-2026.

    research/oi/fetch_nse.py --from 2019-01-01            # the daily files (git-ignored cache)
    research/s1_straddle/study.py                          # ALTAIR_OI_CACHE = that cache

WRITES research/s1_straddle/results/: trials.csv, by_year.csv, trades_<SYM>_<HOLD>.csv.gz (every
session or cycle with the reason for the decision), RESULTS.md next to this file.
"""
from __future__ import annotations

import glob
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quant"))
from common import deflated_sharpe, holm, newey_west_t, pbo_cscv  # noqa: E402
from models_vol import _unpack, garch_fit  # noqa: E402

CACHE = Path(os.environ.get("ALTAIR_OI_CACHE", HERE.parent / "oi" / "cache"))
OUT = HERE / "results"
HOLDOUT = pd.Timestamp("2023-01-01")
LOT = {"NIFTY": 65, "BANKNIFTY": 30}
KIND = {"NIFTY": "weekly", "BANKNIFTY": "monthly"}
WIN, MIN_FIT, REFIT = 1000, 250, 21
GATES = ("G0", "G1", "G2")          # always, HAR, GARCH
HOLDS = ("A", "B", "C")             # overnight, to expiry, intraday
PRIMARY = [(s, h, "G1") for s in ("NIFTY", "BANKNIFTY") for h in ("A", "B")]
PLACEBO_DRAWS = 1000


# ---------------------------------------------------------------- data
def load(sym: str) -> pd.DataFrame:
    parts = []
    for f in sorted(glob.glob(str(CACHE / "fo" / "*" / "*.csv.gz"))):
        d = pd.read_csv(f, usecols=["day", "instrument", "symbol", "expiry", "strike", "right",
                                    "open", "high", "low", "close", "settle", "contracts"])
        parts.append(d[d.symbol == sym])
    d = pd.concat(parts, ignore_index=True)
    d["day"] = pd.to_datetime(d.day)
    d["expiry"] = pd.to_datetime(d.expiry)
    return d


def futures_rv(fut: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    """Per session: near-month future OHLC, overnight from the same contract, Garman-Klass, c2c return."""
    fut = fut[fut.close > 0].set_index(["day", "expiry"]).sort_index()
    rows = []
    for i, t in enumerate(days):
        if t not in fut.index.get_level_values(0):
            rows.append((t, np.nan, np.nan, np.nan)); continue
        g = fut.loc[t]
        e = g.index[g.index >= t].min()
        o, h, l, c = g.loc[e, ["open", "high", "low", "close"]]
        prev = fut.loc[(days[i - 1], e), "close"] if i > 0 and (days[i - 1], e) in fut.index else np.nan
        if not (o > 0 and h > 0 and l > 0):
            o, h, l = c, c, c
        gk = 0.5 * np.log(h / l) ** 2 - (2 * np.log(2) - 1) * np.log(c / o) ** 2
        on = np.log(o / prev) ** 2 if prev > 0 else 0.0
        rows.append((t, c, on + gk, np.log(c / prev) if prev > 0 else np.nan))
    r = pd.DataFrame(rows, columns=["day", "fut", "rv", "ret"]).set_index("day")
    return r


# ---------------------------------------------------------------- forecasts (rows <= t only)
def har_forecasts(rv: np.ndarray, hs: range) -> dict[int, np.ndarray]:
    """Direct HAR for each horizon h: forecast at t of mean RV over t+1..t+h. NaN until MIN_FIT rows."""
    n = len(rv)
    s = pd.Series(rv)
    X = np.column_stack([np.ones(n), rv, s.rolling(5).mean().values, s.rolling(22).mean().values])
    out = {h: np.full(n, np.nan) for h in hs}
    for h in hs:
        y = s[::-1].rolling(h).mean()[::-1].shift(-1).values      # mean of t+1..t+h
        beta = None
        for t in range(n):
            if (t - MIN_FIT) % REFIT == 0 or beta is None:
                lo = max(0, t - WIN)
                idx = np.arange(lo, t - h + 1)                        # targets known by t: s + h <= t
                ok = idx[np.isfinite(X[idx]).all(1) & np.isfinite(y[idx])] if len(idx) else idx
                if len(ok) >= MIN_FIT:
                    assert ok.max() + h <= t                          # leak guard
                    beta = np.linalg.lstsq(X[ok], y[ok], rcond=None)[0]
            if beta is not None and np.isfinite(X[t]).all():
                f = X[t] @ beta
                out[h][t] = f if f > 0 else X[t, 3]
    return out


def garch_forecasts(ret: np.ndarray, hs: range) -> dict[int, np.ndarray]:
    """GARCH(1,1) on c2c returns (x100), mean variance over the next h sessions, made at t."""
    n = len(ret)
    r = np.nan_to_num(ret) * 100
    out = {h: np.full(n, np.nan) for h in hs}
    par, ht, x0 = None, None, None
    for t in range(1, n):
        if t >= MIN_FIT and ((t - MIN_FIT) % REFIT == 0 or par is None):
            win = r[max(1, t - WIN + 1):t + 1]
            res = garch_fit(win, x0=x0)
            x0 = res.x
            w, a, b, _, _ = _unpack(res.x, False, False)
            par = (w, a, b)
            ht = win.var()
            for e in win[:-1]:
                ht = w + a * e * e + b * ht
        if par is None:
            continue
        w, a, b = par
        ht = w + a * r[t] ** 2 + b * ht                                   # h_{t+1}, known at close t
        vl = w / max(1 - a - b, 1e-6)
        for h in hs:
            k = np.arange(h)
            out[h][t] = np.mean(vl + (a + b) ** k * (ht - vl)) / 1e4
    return out


# ---------------------------------------------------------------- options
def black_straddle(F, K, s, T):
    v = s * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    c = F * stats.norm.cdf(d1) - K * stats.norm.cdf(d2)
    p = K * stats.norm.cdf(-d2) - F * stats.norm.cdf(-d1)
    return c + p


def implied(F, K, S, T):
    f = lambda s: black_straddle(F, K, s, T) - S  # noqa: E731
    try:
        return optimize.brentq(f, 0.005, 5.0)
    except ValueError:
        return np.nan


def final_settle(g, fut_g, E):
    """Final settlement of the index on expiry day E. The file's option 'settle' on that day is 0 (old
    format) or the index level (new format), so: the expiring future's settle if one expires on E, else the
    new-format option settle, else put-call parity on the closes of strikes near the money (median)."""
    f = fut_g[fut_g.expiry == E] if fut_g is not None else None
    if f is not None and len(f) and f.settle.iloc[0] > 0:
        return float(f.settle.iloc[0])
    o = g[g.expiry == E]
    st = o.settle[(o.settle > 0)]
    if len(st) and (st.max() - st.min()) < 1e-6 and st.iloc[0] > 0.5 * o.strike.median():
        return float(st.iloc[0])
    ce = o[(o.right == "CE") & (o.contracts > 0)].set_index("strike").close
    pe = o[(o.right == "PE") & (o.contracts > 0)].set_index("strike").close
    both = ce.index.intersection(pe.index)
    if len(both) == 0:
        return np.nan
    par = both.to_numpy() + ce[both].to_numpy() - pe[both].to_numpy()
    mid = np.median(par)
    near = np.abs(both.to_numpy() - mid) < 0.02 * mid
    return float(np.median(par[near])) if near.any() else float(mid)


def mark(g, K, col="close", final=None):
    """Price of (CE, PE) at strike K from one day's rows: close if traded, else settle; on the expiry
    day (col='settle') the intrinsic value at the final settlement price."""
    if col == "settle":
        return None if not np.isfinite(final) else [max(final - K, 0.0), max(K - final, 0.0)]
    out = []
    for rt in ("CE", "PE"):
        x = g[(g.strike == K) & (g.right == rt)]
        if x.empty:
            return None
        x = x.iloc[0]
        if col == "open":
            out.append(x.open if x.contracts > 0 and x.open > 0 else np.nan)
        else:
            v = x.close if x.contracts > 0 and x.close > 0 else x.settle
            if not v > 0:
                return None
            out.append(v)
    return out


def atm(g):
    ce = g[(g.right == "CE") & (g.contracts > 0) & (g.close > 0)].set_index("strike").close
    pe = g[(g.right == "PE") & (g.contracts > 0) & (g.close > 0)].set_index("strike").close
    both = ce.index.intersection(pe.index)
    if len(both) == 0:
        return None
    k = (ce[both] - pe[both]).abs().idxmin()
    return float(k), float(ce[k]), float(pe[k])


def costs(lot, ce, pe, xce=None, xpe=None, slip=1.0):
    """Rupee charges per unit for selling CE+PE and (unless settled) buying them back. 2026 rates."""
    sl = lambda x: max(0.0025 * x, 0.10) * slip  # noqa: E731
    prem = ce + pe
    c = sl(ce) + sl(pe) + 0.0015 * prem
    exch, sebi, brok = 0.0003503 * prem, 1e-6 * prem, 2 * 20 / lot
    if xce is not None:
        xp = xce + xpe
        c += sl(xce) + sl(xpe) + 0.00003 * xp
        exch += 0.0003503 * xp; sebi += 1e-6 * xp; brok += 2 * 20 / lot
    return c + exch + sebi + brok + 0.18 * (brok + exch + sebi)


# ---------------------------------------------------------------- trades
def build(sym: str):
    d = load(sym)
    days = pd.DatetimeIndex(sorted(d.day.unique()))
    pos = {t: i for i, t in enumerate(days)}
    fut = d[d.instrument == "FUTIDX"]
    opt = d[d.instrument == "OPTIDX"]
    by_day = dict(tuple(opt.groupby("day")))
    fut_by_day = dict(tuple(fut.groupby("day")))
    finals = {}

    def final(E):
        if E not in finals:
            finals[E] = final_settle(by_day[E], fut_by_day.get(E), E) if E in by_day else np.nan
        return finals[E]
    fexp = np.array(sorted(fut.expiry.unique()))
    oexp_by_day = opt.groupby("day").expiry.apply(lambda s: np.array(sorted(s.unique())))
    fr = futures_rv(fut, days)
    rv = fr.rv.values
    hs = range(1, 31)
    har = har_forecasts(rv, hs)
    gar = garch_forecasts(fr.ret.values, hs)
    lot = LOT[sym]

    def expiry_after(t):
        cands = oexp_by_day.get(t, np.array([])) if sym == "NIFTY" else fexp
        cands = [e for e in cands if e > t and e in pos]
        return min(cands) if cands else None

    def snap(i):
        """Close-of-session view at index i: contract, ATM, IV, forecasts for horizon to E."""
        t = days[i]
        E = expiry_after(t)
        g = by_day.get(t)
        if E is None or g is None:
            return None
        a = atm(g[g.expiry == E])
        if a is None:
            return None
        K, C, P = a
        n = pos[E] - i
        F = K + C - P
        iv = implied(F, K, C + P, n / 252)
        return dict(i=i, day=t, expiry=E, sessions=n, strike=K, F=F, C=C, P=P, iv=iv)

    def fc(i, h):
        h = min(h, 30)
        f1, f2 = har[h][i], gar[h][i]
        return np.sqrt(252 * f1) if f1 > 0 else np.nan, np.sqrt(252 * f2) if f2 > 0 else np.nan

    logs = {}
    # hold A: close t -> close t+1
    rows = []
    for i in range(len(days) - 1):
        s = snap(i)
        if s is None:
            continue
        j = i + 1
        g2 = by_day.get(days[j])
        if g2 is None:
            continue
        x = mark(g2[g2.expiry == s["expiry"]], s["strike"], "settle" if days[j] == s["expiry"] else "close",
                 final(s["expiry"]))
        if x is None:
            continue
        s["har"], s["garch"] = fc(i, 1)
        s.update(exit_day=days[j], C_exit=x[0], P_exit=x[1], settled=days[j] == s["expiry"])
        rows.append(s)
    logs["A"] = rows
    # hold C: open t -> close t, decided at close t-1
    rows = []
    for i in range(len(days) - 1):
        s = snap(i)
        if s is None:
            continue
        j = i + 1
        g2 = by_day.get(days[j])
        if g2 is None:
            continue
        gE = g2[g2.expiry == s["expiry"]]
        o = mark(gE, s["strike"], "open")
        x = mark(gE, s["strike"], "settle" if days[j] == s["expiry"] else "close", final(s["expiry"]))
        if o is None or x is None or not np.isfinite(o).all():
            continue
        s["har"], s["garch"] = fc(i, 1)
        s.update(entry_day=days[j], C=o[0], P=o[1], exit_day=days[j], C_exit=x[0], P_exit=x[1],
                 settled=days[j] == s["expiry"])
        rows.append(s)
    logs["C"] = rows
    # hold B: first session of each cycle -> settle at expiry
    rows = []
    i = 0
    while i < len(days) - 1:
        s = snap(i)
        if s is None:
            i += 1; continue
        E = s["expiry"]
        x = mark(None, s["strike"], "settle", final(E))
        if x is not None:
            s["har"], s["garch"] = fc(i, s["sessions"])
            s.update(exit_day=E, C_exit=x[0], P_exit=x[1], settled=True)
            rows.append(s)
        i = pos[E] + 1
    logs["B"] = rows

    out = {}
    for hold, rows in logs.items():
        t = pd.DataFrame(rows)
        t["gross_pts"] = (t.C + t.P) - (t.C_exit + t.P_exit)
        for m, tag in ((1.0, ""), (2.0, "_2x")):
            t["cost_pts" + tag] = [costs(lot, r.C, r.P, None if r.settled else r.C_exit,
                                         None if r.settled else r.P_exit, m) for r in t.itertuples()]
            t["net_pts" + tag] = t.gross_pts - t["cost_pts" + tag]
        t["net_rs_lot"] = t.net_pts * lot
        t["ret"] = t.net_pts / t.F
        t["ret_2x"] = t.net_pts_2x / t.F
        ok = t.iv.notna() & t.har.notna() & t.garch.notna()
        t = t[ok].reset_index(drop=True)                 # every gate sees the same eligible rows
        t["sell_G0"] = True
        t["sell_G1"] = t.iv >= t.har
        t["sell_G2"] = t.iv >= t.garch
        t["reason_G1"] = [f"IV {a:.1%} {'>=' if a >= b else '<'} HAR {b:.1%} -> {'SELL' if a >= b else 'FLAT'}"
                          for a, b in zip(t.iv, t.har)]
        t["reason_G2"] = [f"IV {a:.1%} {'>=' if a >= b else '<'} GARCH {b:.1%} -> {'SELL' if a >= b else 'FLAT'}"
                          for a, b in zip(t.iv, t.garch)]
        # delay test: decision from the previous row's forecasts
        t["sell_G1_delay"] = (t.iv.shift(1) >= t.har.shift(1)).fillna(False)
        out[hold] = t
    return out, days


# ---------------------------------------------------------------- tests
def series(t, gate, days, col="ret"):
    s = pd.Series(0.0, index=days)
    tk = t[t["sell_" + gate]]
    s = s.add(tk.groupby("exit_day")[col].sum(), fill_value=0.0)
    return s[s.index >= t.exit_day.min()]


def maxdd(x):
    c = np.cumsum(x)
    return float((np.maximum.accumulate(np.r_[0, c])[1:] - c).max()) if len(c) else 0.0


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261219)
    trials, years, S = [], [], {}
    for sym in ("NIFTY", "BANKNIFTY"):
        logs, days = build(sym)
        for hold in HOLDS:
            t = logs[hold]
            keep = ["day", "exit_day", "expiry", "sessions", "strike", "F", "C", "P", "iv", "har", "garch",
                    "sell_G1", "reason_G1", "sell_G2", "reason_G2", "C_exit", "P_exit", "settled",
                    "gross_pts", "cost_pts", "net_pts", "net_rs_lot"]
            t[keep].round({c: 6 for c in keep if t[c].dtype == float}).to_csv(OUT / f"trades_{sym}_{hold}.csv.gz", index=False)
            lags = 22 if hold == "B" else 5
            for gate in GATES:
                s = series(t, gate, days)
                S[(sym, hold, gate)] = s
                tk = t[t["sell_" + gate]]
                ho = s[s.index >= HOLDOUT]
                dv = s[s.index < HOLDOUT]
                tko = tk[tk.exit_day >= HOLDOUT]
                tt, p = newey_west_t(ho.values, lags)
                thirds = [x.sum() for x in np.array_split(ho.values, 3)]
                diff = ho - S[(sym, hold, "G0")][ho.index] if gate != "G0" else ho * 0
                dt_, _ = newey_west_t(diff.values, lags) if gate != "G0" else (np.nan, 0)
                # placebo: random sell days with the same open rate, on the G0 rows
                base = t[t.exit_day >= HOLDOUT]
                rate = len(tko) / max(len(base), 1)
                pl = []
                for _ in range(PLACEBO_DRAWS if gate != "G0" else 0):
                    m = rng.random(len(base)) < rate
                    pl.append(base.ret.values[m].sum() / len(ho))
                s2 = series(t, gate, days, "ret_2x")
                rec = dict(symbol=sym, kind=KIND[sym], hold=hold, gate=gate,
                           primary=(sym, hold, gate) in PRIMARY,
                           trades_dev=int((tk.exit_day < HOLDOUT).sum()), trades_ho=len(tko),
                           open_rate_ho=round(rate, 3),
                           dev_rs_lot=round(tk[tk.exit_day < HOLDOUT].net_rs_lot.sum()),
                           ho_rs_lot=round(tko.net_rs_lot.sum()),
                           ho_gross_rs_lot=round((tko.gross_pts * LOT[sym]).sum()),
                           ho_cost_rs_lot=round((tko.cost_pts * LOT[sym]).sum()),
                           ho_rs_lot_2x=round(tko.net_pts_2x.sum() * LOT[sym]),
                           ho_win=round((tko.net_pts > 0).mean(), 3) if len(tko) else np.nan,
                           ho_worst_rs_lot=round(tko.net_rs_lot.min()) if len(tko) else np.nan,
                           ho_cvar5_rs_lot=round(np.sort(tko.net_rs_lot.values)[:max(1, len(tko) // 20)].mean())
                           if len(tko) else np.nan,
                           ho_maxdd_rs_lot=round(maxdd(tko.sort_values("exit_day").net_rs_lot.values)),
                           dev_sr=round(np.sqrt(252) * dv.mean() / dv.std(), 2) if dv.std() > 0 else np.nan,
                           ho_sr=round(np.sqrt(252) * ho.mean() / ho.std(), 2) if ho.std() > 0 else np.nan,
                           ho_nw_t=round(tt, 2), ho_p_one=1 - stats.norm.cdf(tt),
                           ho_thirds_pos=all(x > 0 for x in thirds),
                           ho_vs_G0_t=round(dt_, 2) if gate != "G0" else np.nan,
                           ho_vs_G0_mean=float(diff.mean()),
                           placebo_pct=round(float((np.array(pl) < ho.mean()).mean()), 3) if pl else np.nan,
                           ho_2x_pos=bool(s2[s2.index >= HOLDOUT].sum() > 0),
                           full_sr_period=float(s.mean() / s.std()) if s.std() > 0 else 0.0)
                if gate == "G1":
                    tkd = t[t.sell_G1_delay & (t.exit_day >= HOLDOUT)]
                    rec["ho_rs_lot_delay"] = round(tkd.net_rs_lot.sum())
                trials.append(rec)
                for y, g in tk.groupby(tk.exit_day.dt.year):
                    years.append(dict(symbol=sym, hold=hold, gate=gate, year=y, trades=len(g),
                                      net_rs_lot=round(g.net_rs_lot.sum()), gross_rs_lot=round((g.gross_pts * LOT[sym]).sum()),
                                      win=round((g.net_pts > 0).mean(), 3)))
    T = pd.DataFrame(trials)
    srs = T.full_sr_period.values
    keys = list(S)
    M = pd.concat([S[k] for k in keys], axis=1).fillna(0.0).values
    pbo = pbo_cscv(M, 16)
    T["dsr"] = [deflated_sharpe(S[k].values, srs) for k in keys]
    T["holm_p"] = np.nan
    pm = T.primary.values
    T.loc[pm, "holm_p"] = holm(T.loc[pm, "ho_p_one"].values)
    T["pass"] = (T.primary & (T.holm_p < 0.05) & T.ho_thirds_pos & (T.ho_vs_G0_mean > 0)
                 & (T.placebo_pct >= 0.95) & (T.dsr >= 0.95) & (pbo < 0.5) & T.ho_2x_pos)
    T["pbo_all"] = round(pbo, 3)
    T.round(4).to_csv(OUT / "trials.csv", index=False)
    pd.DataFrame(years).to_csv(OUT / "by_year.csv", index=False)
    print(T[["symbol", "hold", "gate", "trades_ho", "dev_rs_lot", "ho_rs_lot", "ho_rs_lot_2x", "ho_nw_t",
             "ho_vs_G0_t", "placebo_pct", "dsr", "pass"]].to_string(index=False))
    print("PBO (18 trials):", round(pbo, 3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
