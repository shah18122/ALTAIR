#!/usr/bin/env python3
"""research/oi/study_trades.py -- the backtest pre-registered in HYPOTHESES_TRADES.md.

Option selling decided on the evening of t and sold at the open of t+1 (strikes picked at that open):
ATM straddle, 1-sd strangle, strangle at the biggest OI walls, the EMA 9/21 side, plain ATM put / call,
straddle / strangle only when IV >= the HAR forecast of RV; no stop or a 2x stop per leg; out at the
same day's close or at expiry. NIFTY weekly, BANKNIFTY monthly. Per index the rule is picked on 2019-22
(dev) and judged once on 2023 on (holdout). The addenda: what fills really are, measured on the FYERS
one-minute chains saved each day (altair-data fyers_chain/), and the bar the OI live tab uses: still
profitable on the holdout at twice the measured slips (`bar`, `repick`).

    research/oi/fetch_nse.py --from 2019-01-01     # the git-ignored NSE daily F&O cache
    ALTAIR_DATA=<altair-data> research/oi/study_trades.py
        -> results/trades_trials.csv, RESULTS_TRADES.md,
           data/research/oi/trade_ideas_every.csv.gz (every trade of every trial)

What the tab shows comes from study_trades_left.py (addendum 3), which judges these rules again by days to expiry.
"""
from __future__ import annotations

import argparse
import csv
import glob
import gzip
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "research" / "quant"))
import option_paths as op            # noqa: E402  redated, follow, at_open: the contract rules
import study as oi                   # noqa: E402  fyers_daily, SPOT, CACHE
import timeframes as tf              # noqa: E402  charges, LOT
import trades as tr                  # noqa: E402  the rules
from common import deflated_sharpe, holm, newey_west_t, pbo_cscv  # noqa: E402

s1 = op.s1                           # research/s1_straddle/study.py: atm, implied, final_settle, HAR
SYMS = ("NIFTY", "BANKNIFTY")
FROM, SPLIT = pd.Timestamp("2019-02-01"), pd.Timestamp("2022-12-31")
MIN_DEV_TRADES = 40
KEEP_DAYS = 45                       # option rows with an expiry within this many days are kept
NEAR = 1                             # sessions left to expiry after the entry day: 0-1 = near, 2 or more = far
COLS = ["day", "instrument", "symbol", "expiry", "strike", "right", "open", "high", "low", "close", "settle",
        "contracts", "oi"]


def load() -> dict[str, pd.DataFrame]:
    """NSE daily F&O rows of both indices from the cache (one read of each file)."""
    parts: dict[str, list] = {s: [] for s in SYMS}
    for f in sorted(glob.glob(str(oi.CACHE / "fo" / "*" / "*.csv.gz"))):
        d = pd.read_csv(f, usecols=COLS)
        for s in SYMS:
            parts[s].append(d[d.symbol == s])
    out = {}
    for s, p in parts.items():
        d = pd.concat(p, ignore_index=True)
        d["day"], d["expiry"] = pd.to_datetime(d.day), pd.to_datetime(d.expiry)
        out[s] = d
    return out


class Market:
    """One index: its files by day, contracts, FYERS opens, EMA side, implied and forecast vol."""

    def __init__(self, sym: str, d: pd.DataFrame):
        self.sym = sym
        self.days = pd.DatetimeIndex(sorted(d.day.unique()))
        self.pos = {t: i for i, t in enumerate(self.days)}
        fut, opt = d[d.instrument == "FUTIDX"], d[d.instrument == "OPTIDX"]
        self.moves = op.redated(opt)
        self.expiries = opt.groupby("day").expiry.unique().to_dict()
        self.fut_by_day = dict(tuple(fut.groupby("day")))
        near = opt[(opt.expiry - opt.day).dt.days <= KEEP_DAYS]
        self.by_day = dict(tuple(near.groupby("day")))
        fy = oi.fyers_daily(oi.SPOT[sym])
        idx = pd.DatetimeIndex(fy.index)
        self.opens = dict(zip(idx, fy.open.astype(float)))
        self.ema = dict(zip(idx, tr.ema_sign(fy.close.astype(float))))
        rv = s1.futures_rv(fut, self.days).rv.to_numpy(float)
        self.har = s1.har_forecasts(rv, range(1, 31))
        self.finals: dict = {}
        self.books: dict = {}
        self.evenings = [e for e in (self.evening(i) for i in range(len(self.days) - 1)) if e is not None]

    def final(self, E) -> float:
        if E not in self.finals:
            g = self.by_day.get(E)
            self.finals[E] = s1.final_settle(g, self.fut_by_day.get(E), E) if g is not None else math.nan
        return self.finals[E]

    def book(self, day, label) -> dict:
        """{(strike, right): (open, high, close, settle, contracts)} of one contract on one day."""
        key = (day, label)
        if key not in self.books:
            g = self.by_day.get(day)
            g = None if g is None else g[g.expiry == label]
            self.books[key] = {} if g is None else {
                (float(k), r): (o, h, c, s, n) for k, r, o, h, c, s, n in
                zip(g.strike, g.right, g.open, g.high, g.close, g.settle, g.contracts)}
        return self.books[key]

    def evening(self, i: int) -> dict | None:
        """The contract, the strikes at t+1's open and everything the rules need, known by t+1's open."""
        t, t1 = self.days[i], self.days[i + 1]
        g = self.by_day.get(t)
        if g is None or t < FROM or t1 not in self.opens:
            return None
        listed = self.expiries.get(t, []) if self.sym == "NIFTY" else \
            (self.fut_by_day[t].expiry.unique() if t in self.fut_by_day else [])
        cands = sorted(e for e in listed if e > t)
        if not cands:
            return None
        label = cands[0]
        gE = g[g.expiry == label]
        a = s1.atm(gE)
        if a is None:
            return None
        E = op.follow(self.moves, label, t, self.days[-1])
        K, C, P = a
        F = K + C - P
        n_exp = self.pos[E] - i if E in self.pos else None
        n_t = n_exp if n_exp is not None else int(np.busday_count(t.date(), E.date()))
        T = max(n_t, 1) / 252
        iv = s1.implied(F, K, C + P, T)
        so = self.opens[t1]
        g1 = self.by_day.get(t1)
        l1 = op.follow(self.moves, label, t, t1)
        strikes = np.array([]) if g1 is None else np.sort(g1.strike[g1.expiry == l1].unique()).astype(float)
        mv = iv * math.sqrt(T) if np.isfinite(iv) else math.nan
        if g1 is not None:
            mine, theirs = tr.at_open(strikes, so, mv), op.at_open(g1[g1.expiry == l1], so, mv)
            assert np.array_equal(np.nan_to_num(mine), np.nan_to_num(theirs)), (t, mine, theirs)
        ce, pe = gE[gE.right == "CE"], gE[gE.right == "PE"]
        har = {h: self.har[min(h, 30)][i] for h in (1, max(n_t, 1))}
        rv = {h: math.sqrt(252 * v) if v > 0 else math.nan for h, v in har.items()}
        return {"i": i, "day": t, "label": label, "E": E, "n_exp": n_exp, "n_t": n_t, "F": F, "iv": iv, "so": so,
                "mv": mv, "strikes": strikes, "ema": self.ema.get(t, math.nan),
                "call_oi": dict(zip(ce.strike.astype(float), ce.oi.astype(float))),
                "put_oi": dict(zip(pe.strike.astype(float), pe.oi.astype(float))),
                "rv1": rv[1], "rvE": rv[max(n_t, 1)]}

    def leg_exit(self, e: dict, right: str, strike: float, entry: float, sessions: int, stop: float | None):
        """(exit price, exit day, how, settled) of one leg held `sessions` sessions, or None without a price."""
        for k in range(1, sessions + 1):
            day = self.days[e["i"] + k]
            row = self.book(day, op.follow(self.moves, e["label"], e["day"], day)).get((strike, right))
            traded = row is not None and row[4] > 0
            if stop is not None and traded:
                f = tr.stop_fill(entry * stop, row[0], row[1], k == 1)
                if f is not None:
                    return f, day, "stop", False
            if k < sessions:
                continue
            if k == e["n_exp"]:
                f = self.final(e["E"])
                if not np.isfinite(f):
                    return None
                return max(f - strike, 0.0) if right == "CE" else max(strike - f, 0.0), day, "expiry", True
            v = row[2] if traded and row[2] > 0 else (row[3] if row is not None else math.nan)
            return (float(v), day, "close", False) if v > 0 else None
        return None


def positions(m: Market, structure: str, stop: str, hold: str, haircut=0.0, stop_slip=0.0,
              min_left: int = 0) -> tuple[list[dict], int]:
    """Every position of one trial, one at a time, and how many evenings it could not price.
    haircut / stop_slip (stress only): the entry at (1 - haircut) x the open, a stop filled at
    (1 + stop_slip) x its price; a pair = (0-1 sessions left to expiry after the entry day, 2 or more).
    min_left: no entry with fewer sessions left than this (addendum 3)."""
    lot = tf.LOT[m.sym]
    out: list[dict] = []
    unpriced = 0
    last_exit = pd.Timestamp.min
    for e in m.evenings:
        entry_day = m.days[e["i"] + 1]
        if entry_day <= last_exit:
            continue
        if hold == "E" and e["n_exp"] is None:
            continue                                        # expires after the last file
        left = e["n_t"] - 1                                 # sessions left after the entry day; 0 = expiry day
        if left < min_left:
            continue
        cut, slip = (x[left > NEAR] if isinstance(x, tuple) else x for x in (haircut, stop_slip))
        sessions = 1 if hold == "1" else e["n_exp"]
        lg = tr.legs(structure, e["so"], e["strikes"], e["mv"], e["call_oi"], e["put_oi"], e["ema"], e["iv"],
                     e["rv1"] if hold == "1" else e["rvE"])
        if lg is None:
            continue                                        # the rule does not trade that day
        book1 = m.book(entry_day, op.follow(m.moves, e["label"], e["day"], entry_day))
        done = []
        for right, k in lg:
            row = book1.get((k, right))
            if row is None or not (row[4] > 0 and row[0] > 0):
                done = None
                break
            o = float(row[0]) * (1 - cut)
            x = m.leg_exit(e, right, k, o, sessions, tr.STOPS[stop])
            if x is None:
                done = None
                break
            px, day, how, settled = x
            if how == "stop":
                px *= 1 + slip
            c = tf.charges(o, px, lot, settled) * lot
            c2 = tf.charges(o, px, lot, settled, 2.0) * lot
            done.append({"right": right, "strike": k, "entry": o, "exit": px, "exit_day": day, "how": how,
                         "gross": (o - px) * lot, "costs": c, "net": (o - px) * lot - c,
                         "net_2x": (o - px) * lot - c2, "ret": ((o - px) - c / lot) / e["F"]})
        if done is None:
            unpriced += 1
            continue
        last_exit = max(x["exit_day"] for x in done)
        out.append({"day": e["day"], "label": e["label"], "entry_day": entry_day, "exit_day": last_exit, "expiry": e["E"],
                    "left": left, "legs": done,
                    "gross": sum(x["gross"] for x in done), "costs": sum(x["costs"] for x in done),
                    "net": sum(x["net"] for x in done), "net_2x": sum(x["net_2x"] for x in done)})
    return out, unpriced


def series(pos: list[dict], days: pd.DatetimeIndex) -> np.ndarray:
    """Daily return: each leg's net points / F booked on its exit day, 0 on other days."""
    at = pd.Series(0.0, index=days)
    for p in pos:
        for x in p["legs"]:
            if x["exit_day"] in at.index:
                at[x["exit_day"]] += x["ret"]
    return at.to_numpy()


def sharpe(x: np.ndarray) -> float:
    s = x.std(ddof=1)
    return float(x.mean() / s) if s > 0 else math.nan


def max_dd(nets: list[float]) -> float:
    eq = np.concatenate([[0.0], np.cumsum(nets)])
    return float((eq - np.maximum.accumulate(eq)).min())


def trial_rows(markets: dict[str, Market]) -> tuple[list[dict], dict, np.ndarray]:
    cal = pd.DatetimeIndex(sorted(set().union(*(m.days for m in markets.values()))))
    full = cal[cal > FROM]
    hold_days = cal[cal > SPLIT]
    rows, by_key, M = [], {}, []
    for sym, m in markets.items():
        for hold in tr.HOLDS:
            for stop in tr.STOPS:
                for st in tr.STRUCTURES:
                    pos, unpriced = positions(m, st, stop, hold)
                    dev = [p for p in pos if p["day"] <= SPLIT]
                    hol = [p for p in pos if p["day"] > SPLIT]
                    dev_days = cal[(cal > FROM) & (cal <= max([SPLIT] + [p["exit_day"] for p in dev]))]
                    x_full, x_dev, x_hol = series(pos, full), series(dev, dev_days), series(hol, hold_days)
                    t, p2 = newey_west_t(x_hol, lags=5) if len(hol) > 1 else (math.nan, 1.0)
                    nets = [p["net"] for p in pos]
                    r = {"index": sym, "structure": st, "rule": tr.rule_text(st, stop, hold), "stop": stop, "hold": hold,
                         "trades": len(pos), "trades_dev": len(dev), "trades_holdout": len(hol),
                         "win_pct": 100 * np.mean([n > 0 for n in nets]) if nets else math.nan,
                         "win_pct_holdout": 100 * np.mean([p["net"] > 0 for p in hol]) if hol else math.nan,
                         "gross": sum(p["gross"] for p in pos), "costs": sum(p["costs"] for p in pos), "net": sum(nets),
                         "net_2x_slip": sum(p["net_2x"] for p in pos),
                         "gross_dev": sum(p["gross"] for p in dev), "net_dev": sum(p["net"] for p in dev),
                         "gross_holdout": sum(p["gross"] for p in hol), "costs_holdout": sum(p["costs"] for p in hol),
                         "net_holdout": sum(p["net"] for p in hol), "net_2x_holdout": sum(p["net_2x"] for p in hol),
                         "per_trade_holdout": np.mean([p["net"] for p in hol]) if hol else math.nan,
                         "worst": min(nets) if nets else math.nan,
                         "worst_holdout": min((p["net"] for p in hol), default=math.nan),
                         "max_dd": max_dd(nets), "max_dd_holdout": max_dd([p["net"] for p in hol]),
                         "stopped_pct": 100 * np.mean([x["how"] == "stop" for p in pos for x in p["legs"]]) if pos else math.nan,
                         "sharpe_dev": sharpe(x_dev), "sharpe": sharpe(x_full),
                         "sharpe_holdout": sharpe(x_hol), "t_holdout": t,
                         "p_one": (p2 / 2 if t > 0 else 1 - p2 / 2) if math.isfinite(t) else 1.0, "unpriced": unpriced}
                    rows.append(r)
                    M.append(x_full)
                    by_key[(sym, st, stop, hold)] = (r, pos)
    M = np.array(M).T
    srs = np.array([r["sharpe"] for r in rows])
    srs = srs[np.isfinite(srs)]
    for r, x in zip(rows, M.T):
        r["dsr"] = deflated_sharpe(x, srs) if math.isfinite(r["sharpe"]) else math.nan
    return rows, by_key, M


def compare(by_key: dict, mine: tuple, base: list[tuple]) -> dict:
    """Holdout net per trade of one trial minus the mean of the base trials' (Welch t against the pooled)."""
    a = [p["net"] for p in by_key[mine][1] if p["day"] > SPLIT]
    bs = [[p["net"] for p in by_key[k][1] if p["day"] > SPLIT] for k in base]
    b = [x for y in bs for x in y]
    ref = float(np.mean([np.mean(y) for y in bs])) if all(bs) else math.nan
    t, p = stats.ttest_ind(a, b, equal_var=False) if len(a) > 1 and len(b) > 1 else (math.nan, 1.0)
    return {"key": mine, "vs": float(np.mean(a)) - ref if a else math.nan, "t": float(t), "p": float(p),
            "net_holdout": by_key[mine][0]["net_holdout"]}


def comparisons(by_key: dict) -> dict[str, list[dict]]:
    combos = [(s, stop, h) for s in SYMS for stop in tr.STOPS for h in tr.HOLDS]
    out = {"ema": [compare(by_key, (s, "ema", x, h), [(s, "put", x, h), (s, "call", x, h)]) for s, x, h in combos],
           "walls": [compare(by_key, (s, "walls", x, h), [(s, "strangle", x, h)]) for s, x, h in combos],
           "ivrv": [compare(by_key, (s, f"{b}_ivrv", x, h), [(s, b, x, h)]) for b in ("straddle", "strangle")
                    for s, x, h in combos]}
    for c in out.values():
        for r, ph in zip(c, holm([r["p"] for r in c])):
            r["p_holm"] = float(ph)
            r["helps"] = bool(r["vs"] > 0 and ph < 0.05 and r["net_holdout"] > 0)
    return out


def picks(rows: list[dict], pbo: float) -> list[dict]:
    """Per index: the best dev Sharpe among rules that made money in dev; then its one holdout test."""
    out = []
    for sym in SYMS:
        c = [r for r in rows if r["index"] == sym and r["net_dev"] > 0 and r["trades_dev"] >= MIN_DEV_TRADES
             and math.isfinite(r["sharpe_dev"])]
        out.append(max(c, key=lambda r: r["sharpe_dev"]) if c else {"index": sym, "none": True})
    chosen = [r for r in out if not r.get("none")]
    for r, ph in zip(chosen, holm([r["p_one"] for r in chosen])):
        r["p_holm"] = float(ph)
        r["pass"] = bool(r["net_holdout"] > 0 and ph < 0.05 and pbo < 0.5)
    return out


def stress(m: Market, r: dict, cases=((0.0, 0.0), (0.02, 0.0), (0.05, 0.0), (0.0, 0.05), (0.0, 0.10), (0.05, 0.05),
                                      (0.10, 0.10))) -> list[dict]:
    """A rule's holdout again with worse fills: (entry haircut, stop slip) per case."""
    out = []
    for cut, slip in cases:
        pos, _ = positions(m, r["structure"], r["stop"], r["hold"], cut, slip)
        h = [p["net"] for p in pos if p["day"] > SPLIT]
        out.append({"haircut": cut, "stop_slip": slip, "net": sum(h), "won": 100 * np.mean([x > 0 for x in h]),
                    "worst": min(h), "max_dd": max_dd(h)})
    return out


# ---- what fills really are: the FYERS one-minute chains (HYPOTHESES_TRADES.md, addenda) --------------

class Minutes:
    """One index's option minutes per day: FYERS's own one-minute bars of the chain, saved daily before
    the contracts expire (altair-data fyers_chain/), and the 09:20 quotes (chain_snap/)."""

    def __init__(self, sym: str, root: Path | None = None):
        self.sym, self.root = sym, Path(root or oi.DATA)
        self.cache: dict = {}
        self.quotes: dict = {}

    def days(self) -> list[str]:
        """Every full session saved (an evening session has no 09:15)."""
        out = []
        for d in sorted((self.root / "fyers_chain").glob("????-??-??")):
            f = d / f"{self.sym}_1m.csv.gz"
            if f.exists():
                t = pd.read_csv(f, usecols=["time"], nrows=1)
                if len(t) and str(t.time.iloc[0])[11:16] == "09:15":
                    out.append(d.name)
        return out

    def leg(self, day: str, expiry: str, right: str, strike: float) -> pd.DataFrame | None:
        """09:15 .. 15:24 bars (START stamps) of one contract, or None when the save does not have it."""
        if day not in self.cache:
            d = self.root / "fyers_chain" / day
            b = pd.read_csv(d / f"{self.sym}_1m.csv.gz")
            b["hm"] = b.time.str[11:16]
            meta = pd.read_csv(d / f"{self.sym}.csv.gz")
            key = {(str(e), r, float(k)): t for e, r, k, t in zip(meta.expiry, meta.kind, meta.strike, meta.ticker)}
            self.cache[day] = (dict(tuple(b[(b.hm >= "09:15") & (b.hm < "15:25")].groupby("ticker"))), key)
        bars, key = self.cache[day]
        t = key.get((expiry, right, strike))
        return bars.get(t) if t else None

    def half_spread(self, day: str, expiry: str, right: str, strike: float) -> tuple[float, float] | None:
        """(half the bid-ask spread, mid) at 09:20."""
        if day not in self.quotes:
            f = self.root / "chain_snap" / day / "0920.csv.gz"
            q = pd.read_csv(f) if f.exists() else None
            self.quotes[day] = {} if q is None else {
                (str(e)[:10], "CE" if k == "call" else "PE", float(x)): (b, a) for u, k, e, x, b, a in
                zip(q.underlying, q.kind, q.expiry, q.strike, q.bid, q.ask) if u == self.sym and k in ("call", "put")}
        b, a = self.quotes[day].get((expiry, right, strike), (0.0, 0.0))
        return ((a - b) / 2, (a + b) / 2) if a >= b > 0 else None


def minute_leg(q: pd.DataFrame | None, stop_mult: float | None) -> dict | None:
    """One leg as a person trades it: sold at the end of its first traded minute (09:16; by 09:20), the
    stop watched on every later minute, the rest out at 15:25. `at` = filled at the stop (the minute's open
    when it opened above), `late` = at the close of the minute that touched it when that is worse."""
    if q is None:
        return None
    q = q.sort_values("hm")
    first = q[q.volume > 0]
    if not len(first) or first.hm.iloc[0] > "09:20" or not first.close.iloc[0] > 0:
        return None
    en = float(first.close.iloc[0])
    out = {"entry": en, "stop": None, "at": float(q.close.iloc[-1]), "late": float(q.close.iloc[-1])}
    if stop_mult is not None:
        later = q[q.hm > first.hm.iloc[0]]
        for o, h, c in zip(later.open, later.high, later.close):
            f = tr.stop_fill(en * stop_mult, o, h, False)
            if f is not None:
                return out | {"stop": en * stop_mult, "at": f, "late": max(f, float(c))}
    return out


def fills(m: Market, mins: Minutes, structure: str, stop: str) -> dict:
    """The rule (out the same day) on every FYERS day against the daily files' result for those days, and
    its measured slips."""
    lot, saved = tf.LOT[m.sym], set(mins.days())
    pos, _ = positions(m, structure, stop, "1")
    days, legs = [], []
    seen = 0
    for p in pos:
        day = str(p["entry_day"].date())
        if day not in saved:
            continue
        seen += 1
        exp = str(op.follow(m.moves, p["label"], p["day"], p["entry_day"]).date())
        got = [minute_leg(mins.leg(day, exp, x["right"], x["strike"]), tr.STOPS[stop]) for x in p["legs"]]
        if any(g is None for g in got):
            continue
        net = {k: sum((g["entry"] - g[k]) * lot - tf.charges(g["entry"], g[k], lot, False) * lot for g in got)
               for k in ("at", "late")}
        days.append({"day": day, "daily": p["net"], **net})
        for x, g in zip(p["legs"], got):
            legs.append({**g, "open": x["entry"], "quote": mins.half_spread(day, exp, x["right"], x["strike"])})
    hit = [g for g in legs if g["stop"]]
    qu = [g["quote"] for g in legs if g["quote"]]
    ratio = [1 - g["entry"] / g["open"] for g in legs]
    return {"structure": structure, "stop": stop, "saved": seen, "days": days, "legs": len(legs), "stopped": len(hit),
            "entry_mean": float(np.mean(ratio)) if legs else math.nan,
            "entry": 1 - sum(g["entry"] for g in legs) / sum(g["open"] for g in legs) if legs else math.nan,
            "stop_mean": float(np.mean([g["late"] / g["stop"] - 1 for g in hit])) if hit else 0.0,
            "stop_num": (sum(g["late"] for g in hit), sum(g["stop"] for g in hit)),
            "quotes": len(qu),
            "spread": sum(a for a, _ in qu) / sum(b for _, b in qu) - CHARGED if qu else math.nan,
            "spread_mean": float(np.mean([a / b for a, b in qu])) - CHARGED if qu else math.nan}


CHARGED = 0.0025                     # the slippage a side timeframes.charges() already takes
FEW_STOPS = 5
FACTOR = 2.0                         # the bar: twice what was measured


def pos_part(x: float) -> float:
    return max(x, 0.0) if math.isfinite(x) else 0.0


def slips(sym_fills: dict, structure: str, stop: str) -> tuple[float, float]:
    """Addendum 2: (entry slip + spread, stop slip) of one rule, weighted by price, each floored at 0."""
    f = sym_fills[(structure, stop)]
    cut = pos_part(f["entry"]) + pos_part(f["spread"])
    if tr.STOPS[stop] is None:
        return cut, 0.0
    a, b = f["stop_num"]
    if f["stopped"] < FEW_STOPS:
        a, b = (sum(g["stop_num"][i] for g in sym_fills.values()) for i in (0, 1))
    return cut, pos_part(a / b - 1) if b else 0.0


def judged(m: Market, r: dict, cut, slip) -> dict:
    """One rule with every entry lower by cut and every stop filled slip above its price: dev and holdout."""
    min_left = r.get("min_left", 0)
    pos, _ = positions(m, r["structure"], r["stop"], r["hold"], cut, slip, min_left)
    dev, hol = [p for p in pos if p["day"] <= SPLIT], [p for p in pos if p["day"] > SPLIT]
    dev_days = m.days[(m.days > FROM) & (m.days <= max([SPLIT] + [p["exit_day"] for p in dev]))]
    t, p2 = newey_west_t(series(hol, m.days[m.days > SPLIT]), lags=5) if len(hol) > 1 else (math.nan, 1.0)
    nets = [p["net"] for p in hol]
    return {"index": m.sym, "structure": r["structure"], "stop": r["stop"], "hold": r["hold"],
            "min_left": min_left, "rule": tr.rule_text(r["structure"], r["stop"], r["hold"], min_left), "cut": cut, "slip": slip,
            "trades_dev": len(dev), "net_dev": sum(p["net"] for p in dev), "sharpe_dev": sharpe(series(dev, dev_days)),
            "trades_holdout": len(hol), "net_holdout": sum(nets), "t": t,
            "p": (p2 / 2 if t > 0 else 1 - p2 / 2) if math.isfinite(t) else 1.0,
            "won": 100 * np.mean([x > 0 for x in nets]) if nets else math.nan,
            "worst": min(nets, default=math.nan), "max_dd": max_dd(nets)}


def bar(m: Market, r: dict, f: dict) -> dict:
    """Addendum 1, step 2: the pick at twice the measured slips (the mean over legs, as registered)."""
    cut = FACTOR * (pos_part(f["entry_mean"]) + pos_part(f["spread_mean"]))
    slip = FACTOR * pos_part(f["stop_mean"])
    out = judged(m, r, cut, slip)
    out["clears"] = bool(r["pass"] and out["net_holdout"] > 0)
    return out


def repick(m: Market, sym_fills: dict, ema_ok: bool) -> dict:
    """Step 3 with addendum 2's slips: every rule of the index charged twice its own, picked on dev,
    judged on the holdout. An EMA rule can be picked only when the EMA test above keeps the EMA: otherwise
    it is out of every trade idea (HYPOTHESES_TRADES.md; Smit: "use this ema only if its profitable")."""
    rows = []
    for hold in tr.HOLDS:
        for stop in tr.STOPS:
            for st in tr.STRUCTURES:
                cut, slip = slips(sym_fills, st, stop)
                rows.append(judged(m, {"structure": st, "stop": stop, "hold": hold}, FACTOR * cut, FACTOR * slip))
    for r in rows:
        r["eligible"] = ema_ok or r["structure"] != "ema"
    c = [r for r in rows if r["eligible"] and r["net_dev"] > 0 and r["trades_dev"] >= MIN_DEV_TRADES
         and math.isfinite(r["sharpe_dev"])]
    best = max(c, key=lambda r: r["sharpe_dev"]) if c else None
    if best is not None:
        best["pass"] = bool(best["net_holdout"] > 0 and best["p"] < 0.05)
    return {"rows": rows, "pick": best}


TRIAL_COLS = ["index", "structure", "stop", "hold", "rule", "trades", "trades_dev", "trades_holdout", "win_pct",
              "win_pct_holdout", "gross", "costs", "net", "net_2x_slip", "gross_dev", "net_dev", "gross_holdout",
              "costs_holdout", "net_holdout", "net_2x_holdout", "per_trade_holdout", "worst", "worst_holdout", "max_dd",
              "max_dd_holdout", "stopped_pct", "sharpe_dev", "sharpe", "sharpe_holdout", "t_holdout", "p_one", "dsr",
              "unpriced"]


def lk(x: float) -> str:
    return f"{x / 1e5:+.2f}"


def rs(x: float) -> str:
    return f"{x:,.0f}"


def fills_report(chosen: list[dict], real: dict, js: dict) -> list[str]:
    """The addenda: the FYERS days, the measured slips, the bar and the re-pick."""
    pc = lambda x: f"{100 * x:.2f}%"  # noqa: E731
    L = ["", "## Real fills: the FYERS one-minute chains (addenda 1 and 2)", "",
         "Each pick on every full session whose chain was saved with both of its legs: sold at the 09:16 price, the stop "
         "watched every minute, out at 15:25. *Late* = a stopped leg bought back at the close of the minute that touched "
         "its stop. Rs per lot, after costs.", "",
         "| index | rule | FYERS days | net, stop filled at its price | net, late | same days, daily files | days won (late) |",
         "|---|---|---|---|---|---|---|"]
    for r in chosen:
        if r.get("none"):
            continue
        x = real[r["index"]]
        for f, hold in ([(x["fills"], r["hold"])] + ([(x["final_fills"], x["final"]["hold"])] if x["repick"] and x["final"] else [])):
            d = f["days"]
            L.append(f"| {r['index']} | {tr.rule_text(f['structure'], f['stop'], '1')} | {len(d)} of {f['saved']} | "
                     f"{rs(sum(y['at'] for y in d))} | {rs(sum(y['late'] for y in d))} | {rs(sum(y['daily'] for y in d))} | "
                     f"{sum(y['late'] > 0 for y in d)} |")
    L += ["", "Measured slips of the picks (mean over legs) and the bar: the holdout at twice them.", "",
          "| index | entry slip | spread over the costs | stop slip (stops) | holdout net at 2x | clears |", "|---|---|---|---|---|---|"]
    for r in chosen:
        if r.get("none"):
            continue
        x, f = real[r["index"]], real[r["index"]]["fills"]
        L.append(f"| {r['index']} | {pc(f['entry_mean'])} | {pc(max(f['spread_mean'], 0))} | {pc(f['stop_mean'])} ({f['stopped']}) | "
                 f"{lk(x['bar']['net_holdout'])} L | {'yes' if x['bar']['clears'] else 'no'} |")
    for s, x in real.items():
        if not x["repick"]:
            continue
        b = x["repick"]["pick"]
        L += ["", f"### {s} picked again (addendum 2): every rule charged twice its own measured slips", "",
              "The EMA rules are in the table but cannot be picked: the EMA test below takes the EMA out of every trade idea "
              "(that was decided before this step). The first table of this step still had one on top on dev; it does not hold "
              "after 2022 either.", ""]
        L.append("No rule made money in dev." if b is None else
                 f"- **{'Shown' if b['pass'] else 'Not shown'}: {b['rule']}.** Dev net {lk(b['net_dev'])} L (Sharpe "
                 f"{b['sharpe_dev'] * math.sqrt(252):.2f}), holdout net {lk(b['net_holdout'])} L over {b['trades_holdout']} trades, "
                 f"{b['won']:.0f}% won, worst {rs(b['worst'])}, max drawdown {rs(b['max_dd'])}, NW t {b['t']:.2f} (one-sided p "
                 f"{b['p']:.4f}); all after an entry cut of {pc(b['cut'])} and stops {pc(b['slip'])} above their price.")
        L += ["", "| rule | stop | hold | entry cut | stop slip | dev net | dev Sharpe | holdout net | won | t |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for q in sorted(x["repick"]["rows"], key=lambda q: -(q["sharpe_dev"] if math.isfinite(q["sharpe_dev"]) else -9)):
            L.append(f"| {tr.NAMES[q['structure']]}{'' if q['eligible'] else ' (out)'} | {q['stop']} | {q['hold']} | {pc(q['cut'])} | {pc(q['slip'])} | {lk(q['net_dev'])} | "
                     f"{q['sharpe_dev'] * math.sqrt(252):.2f} | {lk(q['net_holdout'])} | {q['won']:.0f}% | {q['t']:.2f} |")
    L += ["", "**On the OI live tab until 28 December 2026** (since then RESULTS_TRADES_LEFT.md): " + "; ".join(
        f"{s}: {p['rule']} (holdout net {lk(p['net_holdout'])} L on the daily files, {lk(p['net_measured'])} L at the measured "
        f"fills, {lk(p['net_double'])} L at twice them{': thin' if p['thin'] else ''})" if p["suggest"] else f"{s}: no trade"
        for s, p in js["picks"].items()) + ". These use the price-weighted slips of addendum 2 for both indices."]
    return L


def report(rows, comp, chosen, pbo, markets, stressed, real, js) -> str:
    last = max(e["day"] for m in markets.values() for e in m.evenings).date()
    n_last = max(m.days[-1] for m in markets.values()).date()
    L = ["# Option-selling trade ideas for the OI live tab: results", "",
         "Pre-registered in HYPOTHESES_TRADES.md (pushed before the first run). NIFTY weekly, BANKNIFTY monthly, "
         "decided on the evening of t, sold at the open of t+1 with strikes picked at that open, one lot (NIFTY 65, "
         f"BANKNIFTY 30); evenings {FROM.date()} .. {last} (files to {n_last}); dev to {SPLIT.date()}, holdout after. "
         "Rs lakh per lot unless said; gross = before costs, net = after costs. Hold 1 = out at the same day's close, "
         "E = to expiry; 2x = each leg bought back at twice its entry price.", "",
         "**Read RESULTS_TRADES_LEFT.md first.** Near expiry the official open cannot be sold at 09:16; this page charges one "
         "slip over all days and so shows too much for every rule that trades then.", "",
         f"PBO (64 trials) {pbo:.2f}.", "", "## The pick per index (chosen on 2019-22 only)", ""]
    for r in chosen:
        if r.get("none"):
            L.append(f"- **{r['index']}: no trade suggested**: no rule made money in dev with {MIN_DEV_TRADES}+ trades.")
            continue
        L.append(f"- **{r['index']}: {'PASS' if r['pass'] else 'FAIL'}** · {r['rule']}. Dev net {lk(r['net_dev'])} L "
                 f"(Sharpe {r['sharpe_dev'] * math.sqrt(252):.2f}); **holdout net {lk(r['net_holdout'])} L** (gross "
                 f"{lk(r['gross_holdout'])}, costs {lk(-r['costs_holdout'])}) over {r['trades_holdout']} trades, "
                 f"{r['win_pct_holdout']:.0f}% won, Rs {r['per_trade_holdout']:,.0f} a trade, worst {rs(r['worst_holdout'])}, "
                 f"max drawdown {rs(r['max_dd_holdout'])}, NW t {r['t_holdout']:.2f} (Holm p {r['p_holm']:.4f}); at 2x "
                 f"slippage {lk(r['net_2x_holdout'])} L; Deflated Sharpe {r['dsr']:.2f}.")
    L += ["", "### Worse fills (added after the run; not part of the pass rule)", "",
          "Holdout net, Rs lakh per lot. Entry lower = every leg sold that much below the official open (the first "
          "print); stops worse = every stop bought back that much above its price.", "",
          "| index | " + " | ".join(f"entry -{x['haircut']:.0%}, stops +{x['stop_slip']:.0%}" for x in
                                     next(iter(stressed.values()))) + " |",
          "|---|" + "---|" * len(next(iter(stressed.values())))]
    for sym, x in stressed.items():
        L.append(f"| {sym} | " + " | ".join(f"{lk(y['net'])} ({y['won']:.0f}% won)" for y in x) + " |")
    L += fills_report(chosen, real, js)
    e = comp["ema"]
    keep = any(x["helps"] for x in e)
    L += ["", "## Does the EMA earn its place", "",
          f"**{'Yes' if keep else 'No'}**: the EMA side beats plain selling in {sum(x['helps'] for x in e)} of 8 "
          f"comparisons (holdout net > 0 and Holm p < 0.05). {'It stays.' if keep else 'It goes from the screen and every trade idea.'}",
          "", "| index | stop | hold | EMA side, 2023 on net | vs plain put/call, Rs a trade | Welch t | Holm p |",
          "|---|---|---|---|---|---|---|"]
    for x in e:
        s, _, st, h = x["key"]
        L.append(f"| {s} | {st} | {h} | {lk(x['net_holdout'])} | {x['vs']:+,.0f} | {x['t']:.2f} | {x['p_holm']:.2f} |")
    L += ["", "## OI walls against the 1-sd strangle, IV>=RV against always", "",
          "| test | index | stop | hold | 2023 on net | vs base, Rs a trade | Welch t | Holm p |", "|---|---|---|---|---|---|---|---|"]
    for name, c in (("OI walls", comp["walls"]), ("IV>=RV", comp["ivrv"])):
        for x in c:
            s, stt, st, h = x["key"]
            L.append(f"| {name} {stt.replace('_ivrv', '') if name == 'IV>=RV' else ''} | {s} | {st} | {h} | {lk(x['net_holdout'])} | "
                     f"{x['vs']:+,.0f} | {x['t']:.2f} | {x['p_holm']:.2f} |")
    for sym in SYMS:
        L += ["", f"## {sym}: every rule", "",
              "| rule | stop | hold | trades | dev net | 2023 on gross | costs | net | won | worst | max DD | t | DSR |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted((r for r in rows if r["index"] == sym), key=lambda r: -r["net_holdout"]):
            L.append(f"| {tr.NAMES[r['structure']]} | {r['stop']} | {r['hold']} | {r['trades']} | {lk(r['net_dev'])} | "
                     f"{lk(r['gross_holdout'])} | {lk(r['costs_holdout'])} | {lk(r['net_holdout'])} | "
                     f"{r['win_pct_holdout']:.0f}% | {rs(r['worst_holdout'])} | {rs(r['max_dd_holdout'])} | "
                     f"{r['t_holdout']:.2f} | {r['dsr']:.2f} |")
    L += ["", "Already seen before this test: the straddle and the 1-sd strangle without a stop on these years "
          "(RESULTS_TIMEFRAMES.md variant B). The fresh evidence is forward: the OI live tab logs each day's idea and "
          "its result from 2026-12-23 (altair-data research/oi/live/trade_ideas.csv).", "",
          "Every trial: results/trades_trials.csv. Every trade: altair-data research/oi/study/trade_ideas_every.csv.gz.", ""]
    return "\n".join(L)


def measured(markets: dict, chosen: list[dict], ema_ok: bool) -> dict:
    """The addenda per index: the pick's fills on the FYERS days, the bar, and the re-pick when it is not cleared."""
    out = {}
    for r in chosen:
        if r.get("none"):
            continue
        m = markets[r["index"]]
        mins = Minutes(m.sym)
        f = fills(m, mins, r["structure"], r["stop"])
        x = {"fills": f, "bar": bar(m, r, f), "all": None, "repick": None, "final": None}
        if x["bar"]["clears"]:
            final, src = dict(r), {(r["structure"], r["stop"]): f}
        else:
            x["all"] = src = {(st, stop): fills(m, mins, st, stop) for stop in tr.STOPS for st in tr.STRUCTURES}
            x["repick"] = repick(m, src, ema_ok)
            final = x["repick"]["pick"]
            final = dict(final) if final is not None and final["pass"] else None
        if final is not None:
            cut, slip = slips(src, final["structure"], final["stop"])
            x["final"] = {k: final[k] for k in ("structure", "stop", "hold")}
            x["measured"] = judged(m, final, cut, slip)
            x["double"] = judged(m, final, FACTOR * cut, FACTOR * slip)
            x["final_fills"] = src[(final["structure"], final["stop"])]
        out[m.sym] = x
    return out


def picks_json(rows: list[dict], chosen: list[dict], real: dict, pbo: float, ema_ok: bool, last: str) -> dict:
    """What the OI live tab reads (trade_idea.py): per index the rule to show and its numbers, or why not."""
    keep = ("index", "structure", "stop", "hold", "rule", "trades_holdout", "win_pct_holdout", "gross_holdout",
            "costs_holdout", "net_holdout", "net_2x_holdout", "per_trade_holdout", "worst_holdout", "max_dd_holdout",
            "net_dev", "dsr", "t_holdout")
    out = {}
    for r in chosen:
        s = r["index"]
        x = real.get(s)
        if r.get("none") or x["final"] is None:
            out[s] = {"index": s, "suggest": False, "none": bool(r.get("none"))}
            continue
        k = x["final"]
        row = next(q for q in rows if q["index"] == s and all(q[c] == k[c] for c in k))
        f, one, two = x["final_fills"], x["measured"], x["double"]
        out[s] = {c: row[c] for c in keep} | {
            "suggest": True, "repicked": x["repick"] is not None, "pass": bool(r["pass"]), "p_holm": r["p_holm"],
            "entry_slip": one["cut"], "stop_slip": one["slip"], "net_measured": one["net_holdout"],
            "won_measured": one["won"], "worst_measured": one["worst"], "net_double": two["net_holdout"],
            "thin": bool(two["net_holdout"] <= 0),
            "fyers_days": len(f["days"]), "fyers_net": sum(d["late"] for d in f["days"]),
            "fyers_won": sum(d["late"] > 0 for d in f["days"])}
    return {"written": "2026-12-22", "test": "research/oi/HYPOTHESES_TRADES.md", "holdout_from": "2023-01-01",
            "holdout_to": last, "pbo": round(pbo, 3), "ema_helps": ema_ok, "picks": out}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trades", type=Path, default=ROOT / "data" / "research" / "oi" / "trade_ideas_every.csv.gz")
    a = ap.parse_args()
    data = load()
    markets = {s: Market(s, data.pop(s)) for s in SYMS}
    print({s: len(m.evenings) for s, m in markets.items()}, "evenings", flush=True)
    rows, by_key, M = trial_rows(markets)
    pbo = pbo_cscv(M, S=16)
    comp = comparisons(by_key)
    chosen = picks(rows, pbo)
    ema_ok = any(x["helps"] for x in comp["ema"])
    real = measured(markets, chosen, ema_ok)
    stressed = {r["index"]: stress(markets[r["index"]], r) for r in chosen if not r.get("none")}
    with open(HERE / "results" / "trades_trials.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TRIAL_COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items() if k in TRIAL_COLS})
    last = str(max(m.days[-1] for m in markets.values()).date())
    js = picks_json(rows, chosen, real, pbo, ema_ok, last)
    (HERE / "RESULTS_TRADES.md").write_text(report(rows, comp, chosen, pbo, markets, stressed, real, js))
    a.trades.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(a.trades, "wt", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["index", "structure", "stop", "hold", "evening", "period", "entry_day", "exit_day", "expiry", "legs",
                    "entry", "exit", "how", "gross", "costs", "net", "net_2x_slip"])
        for (sym, st, stop, hold), (_, pos) in by_key.items():
            for p in pos:
                w.writerow([sym, st, stop, hold, p["day"].date(), "dev" if p["day"] <= SPLIT else "holdout",
                            p["entry_day"].date(), p["exit_day"].date(), p["expiry"].date(),
                            " + ".join(f"{x['strike']:g} {x['right']}" for x in p["legs"]),
                            " + ".join(f"{x['entry']:g}" for x in p["legs"]), " + ".join(f"{x['exit']:.2f}" for x in p["legs"]),
                            " + ".join(x["how"] for x in p["legs"]), f"{p['gross']:.2f}", f"{p['costs']:.2f}",
                            f"{p['net']:.2f}", f"{p['net_2x']:.2f}"])
    for r in chosen:
        s = r["index"]
        print(s, "none" if r.get("none") else f"{'PASS' if r['pass'] else 'FAIL'} {r['structure']} {r['stop']} {r['hold']}",
              "| shown:", {k: js["picks"][s].get(k) for k in ("structure", "stop", "hold", "suggest", "repicked", "net_holdout",
                                                             "net_measured", "net_double")})
    print(f"PBO {pbo:.2f}; EMA helps: {ema_ok}; every trade -> {a.trades}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
