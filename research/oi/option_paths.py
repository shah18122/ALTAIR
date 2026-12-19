#!/usr/bin/env python3
"""research/oi/option_paths.py -- the option prices behind study_timeframes.py and Simulator > Backtest oi_options.

For every OI evening t (the days of results/signals_daily.csv.gz) and index:
    contract      NIFTY weekly / BANKNIFTY monthly: the nearest expiry after t (HYPOTHESES_TIMEFRAMES.md)
    strikes       fixed at the close of t: ATM (smallest |C - P|) and the 1-sd call and put
                  (traded strikes nearest F x exp(+/- s sqrt(T)), s = the ATM straddle's implied vol)
    per leg       the open at t+1 (session 1) and the value at the close of sessions 1..5:
                  the close if the leg traded, else the settle price; at expiry the intrinsic value
                  at the final settlement (research/s1_straddle/study.py: final_settle)
    n_exp, final  the session number of the expiry (t+1 = 1) and the final settlement price,
                  blank when the expiry is after the last file
    re-dated      NSE moves listed expiries now and then (a holiday, the 2023-25 weekday changes):
                  the files show the contract under its new date from that day on, and it is followed
    at the open   variant B: the same legs with strikes picked at the open of t+1 instead: ATM = the
                  listed strike nearest the FYERS index open (as the OI study), 1-sd strikes around the
                  open with the evening's implied vol; no FYERS open that day = no variant-B legs

-> results/paths_daily.csv.gz (legs ac/ap = ATM call/put, oc/op = 1-sd call/put, strikes at the close
of t; bc/bp and sc/sp the same at the open of t+1).

    research/oi/fetch_nse.py --from 2019-01-01             # the git-ignored NSE cache
    research/oi/option_paths.py                            # + FYERS index daily (altair-data)
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("s1study", HERE.parent / "s1_straddle" / "study.py")
s1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s1)          # load, atm, implied, final_settle: one definition of each
sys.path.insert(0, str(HERE))
import study as oi                    # noqa: E402  fyers_daily, SPOT: the OI study's index opens

OUT = HERE / "results" / "paths_daily.csv.gz"
SESSIONS = 5
LEGS = (("ac", "CE"), ("ap", "PE"), ("oc", "CE"), ("op", "PE"), ("bc", "CE"), ("bp", "PE"), ("sc", "CE"), ("sp", "PE"))


def _row(g, k: float, right: str):
    if g is None or not np.isfinite(k):
        return None
    x = g[(g.strike == k) & (g.right == right)]
    return None if x.empty else x.iloc[0]


def opening(g, k: float, right: str) -> float:
    x = _row(g, k, right)
    return float(x.open) if x is not None and x.contracts > 0 and x.open > 0 else np.nan


def value(g, k: float, right: str) -> float:
    """The close if the leg traded, else the settle price (research/s1_straddle mark())."""
    x = _row(g, k, right)
    if x is None:
        return np.nan
    v = x.close if x.contracts > 0 and x.close > 0 else x.settle
    return float(v) if v > 0 else np.nan


def one_sd(g, F: float, mv: float) -> tuple[float, float]:
    """Traded call strike above F nearest F e^mv, traded put strike below F nearest F e^-mv."""
    out = []
    for right, side, target in (("CE", 1, F * np.exp(mv)), ("PE", -1, F * np.exp(-mv))):
        k = g[(g.right == right) & (g.contracts > 0) & (g.close > 0)].strike
        k = k[(k - F) * side > 0]
        out.append(float(k.iloc[(k - target).abs().argsort().iloc[0]]) if len(k) else np.nan)
    return out[0], out[1]


def at_open(g1, so: float, mv: float) -> tuple[float, float, float]:
    """Listed strikes at t+1: nearest the index open (ATM), and above / below it nearest open x e^(+/-mv)."""
    if g1 is None or g1.empty or not np.isfinite(so):
        return np.nan, np.nan, np.nan
    k = np.sort(g1.strike.unique())
    up, dn = k[k > so], k[k < so]
    ok = np.isfinite(mv)
    return (float(k[np.abs(k - so).argmin()]),
            float(up[np.abs(up - so * np.exp(mv)).argmin()]) if ok and len(up) else np.nan,
            float(dn[np.abs(dn - so * np.exp(-mv)).argmin()]) if ok and len(dn) else np.nan)


def redated(opt: pd.DataFrame) -> dict:
    """{day: {old expiry: new expiry}} for contracts NSE re-dated that day: a date listed the session
    before, not yet reached, gone today, matched to the nearest date new today within 7 days."""
    labels = opt.groupby("day").expiry.unique()
    out, prev = {}, None
    for day, cur in labels.items():
        cur = set(cur)
        if prev is not None:
            new = sorted(cur - prev)
            for old in sorted(x for x in prev - cur if x >= day):
                near = [x for x in new if abs((x - old).days) <= 7]
                if near:
                    to = min(near, key=lambda x: abs((x - old).days))
                    out.setdefault(day, {})[old] = to
                    new.remove(to)
        prev = cur
    return out


def follow(moves: dict, label, a, b):
    """The date of the contract listed as `label` on day a, as the files list it on day b."""
    for day in sorted(moves):
        if a < day <= b:
            label = moves[day].get(label, label)
    return label


def build(sym: str, evenings: list[str], opens: dict) -> list[dict]:
    d = s1.load(sym)
    days = pd.DatetimeIndex(sorted(d.day.unique()))
    pos = {t: i for i, t in enumerate(days)}
    fut, opt = d[d.instrument == "FUTIDX"], d[d.instrument == "OPTIDX"]
    by_day = dict(tuple(opt.groupby("day")))
    fut_by_day = dict(tuple(fut.groupby("day")))
    moves = redated(opt)
    finals: dict = {}

    def final(E):
        if E not in finals:
            finals[E] = s1.final_settle(by_day[E], fut_by_day.get(E), E) if E in by_day else np.nan
        return finals[E]

    rows = []
    for ev in evenings:
        t = pd.Timestamp(ev)
        if t not in pos or pos[t] + 1 >= len(days) or t not in by_day:
            continue
        i, g = pos[t], by_day[t]
        listed = g.expiry if sym == "NIFTY" else fut_by_day[t].expiry if t in fut_by_day else g.expiry[:0]
        cands = sorted(e for e in listed.unique() if e > t)
        if not cands:
            continue
        gE = g[g.expiry == cands[0]]
        E = follow(moves, cands[0], t, days[-1])                  # the date it really expires
        a = s1.atm(gE)
        if a is None:
            continue
        K, C, P = a
        F = K + C - P
        n_t = pos[E] - i if E in pos else int(np.busday_count(t.date(), E.date()))
        iv = s1.implied(F, K, C + P, max(n_t, 1) / 252)
        kc, kp = one_sd(gE, F, iv * np.sqrt(max(n_t, 1) / 252)) if np.isfinite(iv) else (np.nan, np.nan)
        n_exp = pos[E] - i if E in pos else None
        so = opens.get(days[i + 1], np.nan)                    # the index open of t+1
        rec = {"day": t.date().isoformat(), "symbol": sym, "expiry": E.date().isoformat(), "F": F, "iv": iv,
               "n_t": n_t, "n_exp": n_exp if n_exp is not None else "", "final": final(E) if E in pos else np.nan,
               "open": so}
        last = SESSIONS if n_exp is None else min(SESSIONS, n_exp)
        for k in range(1, SESSIONS + 1):
            rec[f"d{k}"] = days[i + k].date().isoformat() if k <= last and i + k < len(days) else ""

        def chain(k):
            gk = by_day.get(days[i + k]) if i + k < len(days) else None
            return None if gk is None else gk[gk.expiry == follow(moves, cands[0], t, days[i + k])]

        g1 = chain(1)
        bk, sc, sp = at_open(g1, so, iv * np.sqrt(max(n_t, 1) / 252) if np.isfinite(iv) else np.nan)
        for leg, right in LEGS:
            k_leg = {"ac": K, "ap": K, "oc": kc, "op": kp, "bc": bk, "bp": bk, "sc": sc, "sp": sp}[leg]
            rec[f"{leg}_k"] = k_leg
            rec[f"{leg}_o1"] = opening(g1, k_leg, right)
            for k in range(1, last + 1):
                if i + k >= len(days) or not np.isfinite(k_leg):
                    break
                if k == n_exp:                                   # settles at expiry
                    f = final(E)
                    rec[f"{leg}_c{k}"] = max(f - k_leg, 0.0) if right == "CE" else max(k_leg - f, 0.0)
                    break
                rec[f"{leg}_c{k}"] = value(chain(k), k_leg, right)
        rows.append(rec)
    return rows


def main() -> int:
    sig = pd.read_csv(HERE / "results" / "signals_daily.csv.gz", usecols=["day", "symbol"])
    cols = ["day", "symbol", "expiry", "F", "iv", "n_t", "n_exp", "final", "open"] + [f"d{k}" for k in range(1, SESSIONS + 1)]
    for leg, _ in LEGS:
        cols += [f"{leg}_k", f"{leg}_o1"] + [f"{leg}_c{k}" for k in range(1, SESSIONS + 1)]
    rows = []
    for sym in ("NIFTY", "BANKNIFTY"):
        fy = oi.fyers_daily(oi.SPOT[sym])
        rows += build(sym, sorted(sig.day[sig.symbol == sym]), dict(zip(pd.DatetimeIndex(fy.index), fy.open)))
        print(sym, len(rows))
    df = pd.DataFrame(rows).reindex(columns=cols).sort_values(["day", "symbol"])
    df.to_csv(OUT, index=False, float_format="%.10g", lineterminator="\n")
    print(f"{len(df)} rows -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
