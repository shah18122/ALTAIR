#!/usr/bin/env python3
"""research/oi/study_live_fyers.py -- the 30-minute direction call on FYERS's own OI history
(HYPOTHESES_LIVE.md, addendum of 2026-12-22).

FYERS's history sends open interest per minute when oi_flag=1 is asked for (altair_fyers_history --oi,
altair_fyers_chain): the stitched near-month future for about a year, and the options still listed. Test A
scores F alone on every session FYERS has; test B the whole call D = sign(F + W) from 2026-08-03 with W from
the nearest expiry still listed. The recorded days already used are left out of both; there the two sources
are compared instead.

    python3 research/oi/study_live_fyers.py --data <altair-data> [--oi data/store/fyers_oi]
        -> results/live_fyers_calls.csv.gz, live_fyers_test.csv, live_fyers_sales.csv, RESULTS_LIVE_FYERS.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live                          # noqa: E402  the rule's constants
import positioning as pz             # noqa: E402  build_up, build_sign
import timeframes as tf              # noqa: E402  charges, LOT
from study_live import DAYS as TESTED, binom_p, holm  # noqa: E402

SEEN = set(TESTED) | {"2026-12-21", "2026-12-22"}       # the first test's days and the live days
B_FROM = "2026-08-03"
BACK = pd.Timedelta(minutes=live.FORECAST_LOOKBACK)
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0}
MONTHS = {c: i + 1 for i, c in enumerate("123456789OND")}
MAX_AGE = 5                          # minutes: an option price older than this at t is not a price at t


def minutes(p: pd.DataFrame) -> pd.DataFrame:
    p = p.copy()
    p["t"] = pd.to_datetime(p["time"].astype(str).str.slice(0, 19))
    p["day"] = p.t.dt.strftime("%Y-%m-%d")
    hm = p.t.dt.strftime("%H:%M")
    return p[(hm >= "09:15") & (hm <= "15:29")].drop_duplicates("t").sort_values("t")


def spot(data: Path, sym: str) -> dict[str, pd.DataFrame]:
    """FYERS index minutes per day: merged/ up to its last day, then the daily candles/ files."""
    parts = [pd.read_csv(data / "merged" / "spot" / sym.lower() / "1m" / "clean.csv.gz", usecols=["time", "open", "close"])]
    parts[0] = parts[0][parts[0].time >= "2025-12-01"]
    parts += [pd.read_csv(f, usecols=["time", "open", "close"])
              for f in sorted((data / "candles" / "spot" / sym.lower() / "1m").glob("*.csv"))]
    return dict(tuple(minutes(pd.concat(parts, ignore_index=True)).groupby("day")))


def either(p: Path) -> Path:
    """p, or its gzipped copy."""
    return p if p.exists() else p.with_name(p.name + ".gz")


class Series:
    """One instrument's session: the value at t is the close (OI) of the last minute that started before t
    (live.LiveDay), at the open the first bar's open and yesterday's last OI."""

    def __init__(self, g: pd.DataFrame, prev_oi: float = math.nan):
        self.t = g.t.to_numpy()
        self.o, self.c = g.open.to_numpy(float), g.close.to_numpy(float)
        self.oi = g.oi.to_numpy(float) if "oi" in g else np.full(len(g), math.nan)
        self.prev_oi = prev_oi

    def i(self, t) -> int:
        return int(np.searchsorted(self.t, np.datetime64(t), side="left"))

    def px(self, t, max_age: int | None = None) -> float:
        k = self.i(t)
        if k > 0:
            if max_age is not None and np.datetime64(t) - self.t[k - 1] > np.timedelta64(max_age, "m"):
                return math.nan
            return float(self.c[k - 1])
        return float(self.o[0]) if len(self.t) and self.t[0] <= np.datetime64(t) else math.nan

    def oi_at(self, t) -> float:
        k = self.i(t)
        return float(self.oi[k - 1]) if k > 0 else self.prev_oi


def futures(root: Path, sym: str) -> dict[str, Series]:
    """The stitched near-month future per day. Yesterday's OI is another contract's on a roll day (OI jumps by
    more than a quarter overnight): unknown there, so 09:45 has no F."""
    f = minutes(pd.read_csv(either(root / "fut" / f"{sym.lower()}_1m.csv")))
    out, prev = {}, math.nan
    for day, g in f.groupby("day"):
        first = float(g.oi.iloc[0])
        same = np.isfinite(prev) and prev > 0 and np.isfinite(first) and abs(first / prev - 1) <= 0.25
        out[day] = Series(g, prev if same else math.nan)
        prev = float(g.oi.iloc[-1])
    return out


def expiry_of(ticker: str, monthly: dict[str, str]) -> tuple[str, float, str] | None:
    """(expiry, strike, CE/PE) of a FYERS option ticker: weekly codes carry their date, monthly ones do not."""
    x = re.fullmatch(r"NSE:(?:BANK)?NIFTY(\d\d)([1-9OND])(\d\d)(\d{4,6})(CE|PE)", ticker)
    if x:
        yy, m, d, k, r = x.groups()
        return f"20{yy}-{MONTHS[m]:02d}-{d}", float(k), r
    x = re.fullmatch(r"NSE:(?:BANK)?NIFTY(\d\d[A-Z]{3})(\d{4,6})(CE|PE)", ticker)
    return (monthly[x[1]], float(x[2]), x[3]) if x and x[1] in monthly else None


class Options:
    """The options FYERS still listed on 2026-12-22, a day at a time in order (yesterday's OI carried over)."""

    def __init__(self, root: Path, sym: str):
        self.root, self.sym = root / "chain", sym
        self.days = [d.name for d in sorted(self.root.glob("????-??-??")) if either(d / f"{sym}_1m.csv").exists()]
        self.monthly: dict[str, str] = {}
        for d in self.days:                                  # the expiry date of each monthly code
            m = pd.read_csv(either(self.root / d / f"{sym}.csv"))
            for t, e in zip(m.ticker, m.expiry):
                x = re.fullmatch(r"NSE:(?:BANK)?NIFTY(\d\d[A-Z]{3})\d{4,6}(?:CE|PE)", str(t))
                if x:
                    self.monthly[x[1]] = str(e)
        self.last_oi: dict[str, float] = {}

    def day(self, day: str) -> tuple[str | None, dict[tuple[float, str], Series]]:
        """(the nearest expiry still listed, its contracts); call in date order."""
        b = minutes_many(pd.read_csv(either(self.root / day / f"{self.sym}_1m.csv")))
        by_exp: dict[str, dict] = {}
        for t, g in b.groupby("ticker"):
            e = expiry_of(t, self.monthly)
            if e is None:
                continue
            by_exp.setdefault(e[0], {})[(e[1], e[2])] = Series(g, self.last_oi.get(t, math.nan))
            if np.isfinite(g.oi.iloc[-1]):
                self.last_oi[t] = float(g.oi.iloc[-1])
        live_ = sorted(e for e in by_exp if e >= day)
        return (live_[0], by_exp[live_[0]]) if live_ else (None, {})


def minutes_many(p: pd.DataFrame) -> pd.DataFrame:
    p = p[p.ticker.str.endswith(("CE", "PE"))].copy()
    p["t"] = pd.to_datetime(p["time"].str.slice(0, 19))
    hm = p["time"].str.slice(11, 16)
    return p[(hm >= "09:15") & (hm <= "15:29")].sort_values(["ticker", "t"])


def calls(day: str, sym: str, ix: Series, fut: Series | None, opts: dict) -> list[dict]:
    """The session's 11 calls (live.forecast on these series) and what the index and the options did next."""
    out, step, lot = [], STEP[sym], tf.LOT[sym]
    d = dt.date.fromisoformat(day)
    end = ix.t[-1] + np.timedelta64(1, "m")
    for tt in live.FORECAST_TIMES:
        t = pd.Timestamp.combine(d, tt)
        t0, t1 = t - BACK, t + BACK
        r = {"day": day, "symbol": sym, "t": tt.strftime("%H:%M"), "F": None, "W": None, "D": None}
        s0, s, s1 = ix.px(t0), ix.px(t), ix.px(t1) if np.datetime64(t1) <= end else math.nan
        if not (np.isfinite(s0) and np.isfinite(s) and np.isfinite(s1)) or ix.t[0] > np.datetime64(t0):
            continue
        r.update(spot=s, move=s1 - s, momentum=int(np.sign(s - s0)))
        if fut is not None and len(fut.t):
            doi = fut.oi_at(t) - fut.oi_at(t0)
            if np.isfinite(doi):
                r["F"] = pz.build_sign(pz.build_up(fut.px(t) - fut.px(t0), doi))
        if opts:
            atm = round(s0 / step) * step
            x = {"CE": 0.0, "PE": 0.0}
            n = 0
            for (k, right), c in opts.items():
                if abs(k - atm) <= live.FORECAST_STRIKES * step + 1e-9:
                    v = c.oi_at(t) - c.oi_at(t0)
                    if np.isfinite(v):
                        x[right] += v
                        n += 1
            if n:
                r["W"] = int(np.sign(x["PE"] - x["CE"]))
            k = round(s / step) * step
            for right, name in (("PE", "put"), ("CE", "call")):
                c = opts.get((k, right))
                a, b = (c.px(t, MAX_AGE), c.px(t1, MAX_AGE)) if c is not None else (math.nan, math.nan)
                if a > 0 and b > 0:
                    r[f"{name}_gross"] = (a - b) * lot
                    r[f"{name}_net"] = (a - b) * lot - tf.charges(a, b, lot, False) * lot
        if r["F"] is not None and r["W"] is not None:
            r["D"] = int(np.sign(r["F"] + r["W"]))
        out.append(r)
    return out


def score(f: pd.DataFrame, rule: str, sym: str, test: str) -> dict:
    """The hit rate of one rule against the index move, the constant calls on the same calls, and by half."""
    x = f[(f.symbol == sym) & (f.move != 0)]
    sig = pd.Series(1.0, index=x.index) if rule == "always up" else pd.to_numeric(x[rule], errors="coerce")
    x, sig = x[sig.notna() & (sig != 0)], sig[sig.notna() & (sig != 0)]
    hit, up = np.sign(x.move) == sig, x.move > 0
    days = sorted(x.day.unique())
    first = x.day.isin(days[:len(days) // 2])
    n, h = len(x), int(hit.sum())
    return {"test": test, "symbol": sym, "rule": rule, "days": len(days), "n": n, "hits": h, "hit_rate": h / n if n else math.nan,
            "p": binom_p(h, n), "constant": max(up.mean(), 1 - up.mean()) if n else math.nan,
            "half1": float(hit[first].mean()) if first.any() else math.nan,
            "half2": float(hit[~first].mean()) if (~first).any() else math.nan,
            "points": float((x.move * sig).mean()) if n else math.nan}


def sales(f: pd.DataFrame, sym: str) -> dict:
    """Selling the ATM put on an up call and the ATM call on a down call for the 30 minutes, one lot."""
    x = f[(f.symbol == sym) & f.D.notna()].copy()
    x["D"] = x.D.astype(int)
    x = x[(x.D != 0) & x.put_net.notna() & x.call_net.notna()]
    up = x.D > 0
    net, gross = np.where(up, x.put_net, x.call_net), np.where(up, x.put_gross, x.call_gross)
    base = (x.put_net + x.call_net) / 2
    right = np.sign(x.move) == x.D
    days = sorted(x.day.unique())
    first = x.day.isin(days[:len(days) // 2]).to_numpy()
    win, loss = net[right].mean() if right.any() else math.nan, net[~right].mean() if (~right).any() else math.nan
    return {"symbol": sym, "n": len(x), "days": len(days), "gross": gross.sum(), "net": net.sum(), "baseline_net": base.sum(),
            "half1": net[first].sum(), "half2": net[~first].sum(), "per_trade": net.mean() if len(x) else math.nan,
            "right": float(right.mean()) if len(x) else math.nan, "win": win, "loss": loss,
            "needed": -loss / (win - loss) if np.isfinite(win) and np.isfinite(loss) and win > 0 > loss else math.nan}


def agreement(mine: pd.DataFrame) -> list[dict]:
    """On the recorded days: the same calls from the recorder's tape (results/live_forecasts_test.csv)."""
    theirs = pd.read_csv(HERE / "results" / "live_forecasts_test.csv")
    x = mine.merge(theirs, on=["day", "symbol", "t"], suffixes=("", "_tape"))
    out = []
    for sym in live.INDEX_OF:
        for k in ("F", "W", "D"):
            y = x[(x.symbol == sym) & x[k].notna() & x[f"{k}_tape"].notna()]
            if k == "W":
                y = y[y.real_nearest]
            if k == "D":
                y = y[y.real_nearest]
            out.append({"symbol": sym, "reading": k, "n": len(y),
                        "same": float((y[k].astype(int) == y[f"{k}_tape"].astype(int)).mean()) if len(y) else math.nan})
    return out


def run(data: Path, root: Path) -> pd.DataFrame:
    rows = []
    front = pd.read_csv(data / "recorded_days.csv").set_index("day")
    for sym in live.INDEX_OF:
        ix, fut, opt = spot(data, sym), futures(root, sym), Options(root, sym)
        have = set(opt.days)
        for day in sorted(ix):
            if day < min(fut):
                continue
            exp, chain = opt.day(day) if day in have else (None, {})
            real = front[f"{sym.lower()}_expiry"].get(day) if day in front.index else None
            if len(ix[day]) < 370:                           # a short or evening session
                continue
            for r in calls(day, sym, Series(ix[day]), fut.get(day), chain):
                rows.append({**r, "expiry": exp, "real_nearest": bool(exp) and exp == real})
        print(f"  {sym}: {len({r['day'] for r in rows if r['symbol'] == sym})} sessions", flush=True)
    return pd.DataFrame(rows)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("ALTAIR_DATA", "/srv/altair-data")))
    ap.add_argument("--oi", type=Path, default=None, help="folder with fut/ and chain/ (default <data>/fyers_oi)")
    ap.add_argument("--check", action="store_true", help="only how the readings agree with the recorder's: no outcome is read")
    a = ap.parse_args(argv)
    f = run(a.data, a.oi or a.data / "fyers_oi")
    same = agreement(f)
    if a.check:
        for r in same:
            print(r)
        print(f.groupby(["symbol", "day"]).size().groupby("symbol").size().to_dict(), "sessions;",
              f.W.notna().groupby(f.symbol).sum().to_dict(), "calls with W")
        return 0
    new = f[~f.day.isin(SEEN)]
    A, B = new, new[new.day >= B_FROM]
    rows = [score(A, "F", s, "A") for s in live.INDEX_OF] + [score(B, "D", s, "B") for s in live.INDEX_OF]
    for r, hp in zip(rows, holm([r["p"] for r in rows])):
        r["holm_p"] = hp
        r["passes"] = bool(hp < 0.05 and r["hit_rate"] > r["constant"] and r["half1"] > 0.5 and r["half2"] > 0.5)
    rows += [{**score(g, k, s, t), "holm_p": math.nan, "passes": None}
             for t, g, ks in (("A", A, ("momentum", "always up")), ("B", B, ("F", "W", "momentum", "always up")))
             for k in ks for s in live.INDEX_OF]
    t = pd.DataFrame(rows)
    sold = pd.DataFrame([sales(B, s) for s in live.INDEX_OF])
    out = HERE / "results"
    f.to_csv(out / "live_fyers_calls.csv.gz", index=False, float_format="%.6g")
    t.to_csv(out / "live_fyers_test.csv", index=False, float_format="%.6g")
    sold.to_csv(out / "live_fyers_sales.csv", index=False, float_format="%.6g")
    write_md(t, sold, same, A, B)
    print(t.to_string(index=False))
    print(sold.to_string(index=False))
    return 0


def write_md(t: pd.DataFrame, sold: pd.DataFrame, same: list[dict], A: pd.DataFrame, B: pd.DataFrame) -> None:
    pct = lambda v: "-" if not np.isfinite(v) else f"{100 * v:.1f}%"  # noqa: E731
    names = {"D": "whole call D = sign(F + W)", "F": "futures half F", "W": "options half W", "momentum": "momentum (baseline)",
             "always up": "always up (baseline)"}
    prim = t[t.passes.notna()]
    ok = prim[prim.passes.astype(bool)]
    L = ["# The 30-minute direction call on FYERS's OI history: results", "",
         "Pre-registered in HYPOTHESES_LIVE.md (addendum of 2026-12-22, before this data was read). FYERS history with "
         "open interest: the stitched near-month future and the options still listed on 2026-12-22. The 19 days already "
         "used are left out.", "",
         f"**Verdict: {'passes: ' + ', '.join(f'{r.symbol} test {r.test}' for r in ok.itertuples()) if len(ok) else 'no test passes'}.**", "",
         f"Test A (futures half): {A.day.nunique()} sessions, {A.day.min()} to {A.day.max()}. "
         f"Test B (whole call): {B.day.nunique()} sessions, {B.day.min()} to {B.day.max()}.", "",
         "| Test | Index | Rule | Days | Calls | Right | Always up or down | p | Holm p | 1st half | 2nd half | Points per call |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        L.append(f"| {r.test} | {r.symbol} | {names[r.rule]} | {r.days} | {r.n} | {pct(r.hit_rate)} | {pct(r.constant)} | {r.p:.3f} | "
                 f"{'-' if not np.isfinite(r.holm_p) else f'{r.holm_p:.3f}'} | {pct(r.half1)} | {pct(r.half2)} | {r.points:+.1f} |")
    L += ["", "## Selling an option on the call (one lot, 30 minutes)", "",
          "Up call: the ATM put sold; down call: the ATM call sold; bought back 30 minutes later. Rupees.", "",
          "| Index | Trades | Gross | Net | Net per trade | 1st half | 2nd half | Without the call (half put, half call) | Right | Right needed to break even |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sold.itertuples():
        L.append(f"| {r.symbol} | {r.n} | {r.gross:,.0f} | {r.net:,.0f} | {r.per_trade:,.0f} | {r.half1:,.0f} | {r.half2:,.0f} | "
                 f"{r.baseline_net:,.0f} | {pct(r.right)} | {pct(r.needed)} |")
    L += ["", "## Does FYERS's history give the same readings as the recorder", "",
          "The first test's days, where the option contract is the same:", "", "| Index | Reading | Calls | Same |", "|---|---|---|---|"]
    L += [f"| {r['symbol']} | {r['reading']} | {r['n']} | {pct(r['same'])} |" for r in same]
    L += ["", "Every call: altair-data fyers_oi/calls/live_fyers_calls.csv.gz (the script writes it to results/)."]
    (HERE / "RESULTS_LIVE_FYERS.md").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    sys.exit(main())
