#!/usr/bin/env python3
"""research/oi/study_trades_first.py -- the same-day sale made by a machine, 5 seconds after the open
(HYPOTHESES_TRADES.md, addendum 4).

The backtest sells at the official open; near expiry a sale at 09:16 does not get that price (study_trades_left.py). Here
the bid 5 seconds into the session is measured from the recorder's own quotes, and the rules are picked and judged again
at what it loses against the official open.

    research/oi/first_quotes.py --from .. --to ..  # on the server: every quote of the first minute
    research/oi/fetch_nse.py --from 2019-01-01     # the git-ignored NSE daily F&O cache
    ALTAIR_DATA=<altair-data> research/oi/study_trades_first.py --quotes first_quotes.csv.gz
        -> results/trades_first.csv, results/first_sales.csv, RESULTS_TRADES_FIRST.md
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import study_trades as st           # noqa: E402
import study_trades_left as sl      # noqa: E402
import trades as tr                 # noqa: E402

SINCE, UNTIL = "2026-11-04", "2026-12-29"
SELL_AT, LATEST = 5, 30              # seconds after 09:15:00
WIDE = 0.1                           # a machine does not sell while bid and ask are further apart than this share of their middle
SHOW = (1, 2, 5, 10, 20, 30, 60)
NEAR, FAR = sl.GROUPS


def load_quotes(path: Path, mins: dict) -> dict:
    """{(index, day): {expiry: {(strike, right): (ms, bid, ask, whole lot) arrays by time}}}, the wide quotes left out."""
    q = pd.read_csv(path)
    q = q[(q.ask - q.bid >= 0) & (q.ask - q.bid <= WIDE * (q.ask + q.bid) / 2) & (q.day >= SINCE) & (q.day <= UNTIL)]
    out: dict = {}
    for day, d in q.groupby("day", sort=True):
        for s in st.SYMS:
            if day not in mins[s].days():
                continue
            mins[s].leg(day, "", "CE", 0.0)                  # fills the day's cache: its contracts by name
            names = {t: c for c, t in mins[s].cache[day][1].items()}
            for ticker, g in d[d.fyers.isin(list(names))].sort_values("ms", kind="stable").groupby("fyers"):
                expiry, right, strike = names[ticker]
                out.setdefault((s, day), {}).setdefault(expiry, {})[(strike, right)] = \
                    tuple(g[c].to_numpy(float) for c in ("ms", "bid", "ask", "lot"))
    return out


def quote_at(q: tuple | None, sec: float, latest: float) -> tuple | None:
    """What a leg sells into `sec` seconds after 09:15:00: its last quote by then, or its first by `latest`."""
    if q is None or not len(q[0]):
        return None
    i = max(int(np.searchsorted(q[0], sec * 1000, "right")) - 1, 0)
    return tuple(float(x[i]) for x in q) if q[0][i] <= max(sec, latest) * 1000 else None


def forward_at(chain: dict, ms: float) -> float:
    """The forward at a moment, by parity from the middles of each contract's last quote."""
    mid = {}
    for c, q in chain.items():
        i = int(np.searchsorted(q[0], ms, "right")) - 1
        if i >= 0:
            mid[c] = float(q[1][i] + q[2][i]) / 2
    return sl.forward(mid, math.nan)


def sold(chain: dict, legs: list[tuple], sec: float, f0: float) -> dict | None:
    """The legs [(right, strike)] sold `sec` seconds in: their bids, the bids put back to the opening forward f0."""
    bid, back, lot, last = 0.0, 0.0, True, 0.0
    for right, k in legs:
        x = quote_at(chain.get((k, right)), sec, LATEST)
        if x is None:
            return None
        f1 = forward_at(chain, x[0])
        bid += x[1]
        back += sl.put_back(x[1], f1, f0, k, right) if math.isfinite(f0) and math.isfinite(f1) else x[1]
        lot, last = lot and x[3] > 0, max(last, x[0])
    return {"bid": bid, "back": back, "lot": lot, "ms": last}


def sales(m: st.Market, quotes: dict, structure: str) -> list[dict]:
    """The structure sold in the first minute on every recorded day: one row a day and second."""
    out = []
    for p in st.positions(m, structure, "2x", "1")[0]:
        day = str(p["entry_day"].date())
        if (m.sym, day) not in quotes:
            continue
        label = st.op.follow(m.moves, p["label"], p["day"], p["entry_day"])
        chain = quotes[(m.sym, day)].get(str(label.date()), {})
        opens = {k: r[0] for k, r in m.book(p["entry_day"], label).items() if r[4] > 0 and r[0] > 0}
        f0 = sl.forward(opens, m.opens[p["entry_day"]])
        for sec in SHOW:
            x = sold(chain, [(g["right"], g["strike"]) for g in p["legs"]], sec, f0)
            if x is not None:
                out.append({"index": m.sym, "structure": structure, "day": day, "left": p["left"],
                            "group": NEAR if p["left"] <= st.NEAR else FAR, "sec": sec,
                            "open": sum(g["entry"] for g in p["legs"]), **x})
    return out


def first_slips(sym: str, structure: str, d: pd.DataFrame, old: dict) -> dict:
    """One structure's entry slips per group at SELL_AT, as registered: the mean loss less the costs' own half-spread, and
    what a rule is charged. `old` = addendum 3's slips: the stops, and the entries of a group nobody has 5 days of."""
    other = next(s for s in st.SYMS if s != sym)
    d = d[(d.structure == structure) & (d.sec == SELL_AT)]
    out = {"cut": [], "charged": [], "plain": [], "stop": old["stop"], "se": [], "days": [], "from": []}
    for i, g in enumerate(sl.GROUPS):
        out["days"].append(int(((d["index"] == sym) & (d.group == g)).sum()))
        src = next((s for s in (sym, other) if ((d["index"] == s) & (d.group == g)).sum() >= sl.FEW), "09:16")
        if src == "09:16":
            cut, plain, se = old["cut"][i], old["plain"][i], math.nan
        else:
            x = d[(d["index"] == src) & (d.group == g)]
            loss = 1 - x.back / x.open
            cut, se = st.pos_part(loss.mean() - st.CHARGED), float(loss.std() / math.sqrt(len(x)))
            plain = st.pos_part((1 - x.bid / x.open).mean() - st.CHARGED)
        out["cut"].append(cut)
        out["plain"].append(plain)
        out["se"].append(se)
        out["charged"].append(max(st.FACTOR * cut, cut + se) if math.isfinite(se) else st.FACTOR * cut)
        out["from"].append(src)
    out["charged"] = tuple(out["charged"])
    return out


def near_worse(m: st.Market, b: dict, x: dict) -> list[tuple]:
    """The pick's holdout at the measured slips with the near entries one and two standard errors worse."""
    se = x["se"][0] if math.isfinite(x["se"][0]) else 0.0
    return [(k, st.judged(m, b, (x["cut"][0] + k * se, x["cut"][1]), b["one"]["slip"])["net_holdout"]) for k in (0, 1, 2)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--quotes", type=Path, required=True)
    a = ap.parse_args()
    data = st.load()
    markets = {s: st.Market(s, data.pop(s)) for s in st.SYMS}
    mins = {s: st.Minutes(s) for s in st.SYMS}
    quotes = load_quotes(a.quotes, mins)
    d = pd.DataFrame([x for s in st.SYMS for k in tr.STRUCTURES for x in sales(markets[s], quotes, k)])
    days = pd.DataFrame([x for s in st.SYMS for k in tr.STRUCTURES for x in sl.fyers_days(markets[s], mins[s], k)])
    book = sl.spreads()
    slip, rows, best = {}, {}, {}
    for s in st.SYMS:
        slip[s] = {k: first_slips(s, k, d, sl.slips(s, k, days, book)) for k in tr.STRUCTURES}
        rows[s], best[s] = sl.pick_again(markets[s], slip[s])
        if best[s] is not None:
            best[s]["near_worse"] = near_worse(markets[s], best[s], slip[s][best[s]["structure"]])
    d.sort_values(["index", "structure", "day", "sec"]).to_csv(HERE / "results" / "first_sales.csv", index=False, float_format="%.6g",
                                                               lineterminator="\n")
    sl.write_rules(HERE / "results" / "trades_first.csv", rows)
    last = str(max(m.days[-1] for m in markets.values()).date())
    text = report(d, slip, rows, best, last)
    (HERE / "RESULTS_TRADES_FIRST.md").write_text(text)
    print("\n".join(text.split("\n")[2:10]))
    return 0


def report(d, slip, rows, best, last) -> str:
    lk, rs = st.lk, st.rs
    pc = lambda x: f"{100 * x:.1f}%" if math.isfinite(x) else "-"  # noqa: E731
    L = ["# Selling 5 seconds after the open: results", "",
         f"Addendum 4 of HYPOTHESES_TRADES.md, pushed before the run. The bid {SELL_AT} seconds after 09:15:00 in the recorder's own quotes "
         f"against the official open, and the rules picked again at what it loses. Rs lakh for one lot unless said; dev = 2019-22, "
         f"holdout = 2023 to {last}, looked at many times before.", ""]
    for s in st.SYMS:
        b = best[s]
        if b is None:
            L.append(f"- **{s}: nothing.** No rule makes money in dev at the charged slips.")
            continue
        o, w = b["one"], b["near_worse"]
        L.append(f"- **{s}: {'holds' if b['pass'] else 'does not hold'}.** {b['rule']}. At the charged slips: dev {lk(b['net_dev'])}, holdout "
                 f"{lk(b['net_holdout'])} over {b['trades_holdout']} trades (NW t {b['t']:.2f}, one-sided p {b['p']:.3f}). At the measured slips: "
                 f"holdout {lk(o['net_holdout'])}, {o['won']:.0f}% won, worst {rs(o['worst'])}, max drawdown {rs(o['max_dd'])}, t {o['t']:.2f}; with the "
                 f"near-expiry entries one / two standard errors worse {lk(w[1][1])} / {lk(w[2][1])}. At the official open: {lk(b['raw']['net_holdout'])}.")
    L += ["", "## What the bid still pays, by the second", "",
          "Loss against the official open, put back to the opening level of the index (minus = the bid was dearer): mean over the days.", "",
          "| index | structure | sessions left | days | " + " | ".join(f"{x} s" for x in SHOW) + " | whole lot at 5 s |",
          "|---|---|---|---|" + "---|" * (len(SHOW) + 1)]
    for s in st.SYMS:
        for k in ("straddle", "strangle"):
            for g in sl.GROUPS:
                x = d[(d["index"] == s) & (d.structure == k) & (d.group == g)]
                y = x[x.sec == SELL_AT]
                cells = [pc((1 - z.back / z.open).mean()) if len(z) else "-" for z in (x[x.sec == sec] for sec in SHOW)]
                L.append(f"| {s} | {tr.NAMES[k]} | {g} | {len(y)} | " + " | ".join(cells) + f" | {int(y.lot.sum())} of {len(y)} |")
    L += ["", "## NIFTY near expiry, day by day at 5 seconds", "",
          "| day | sessions left | structure | official open | bid | put back | loss |", "|---|---|---|---|---|---|---|"]
    z = d[(d["index"] == "NIFTY") & (d.group == NEAR) & (d.sec == SELL_AT) & d.structure.isin(["straddle", "strangle"])]
    for z in z.sort_values(["structure", "day"]).itertuples():
        L.append(f"| {z.day} | {z.left} | {tr.NAMES[z.structure]} | {z.open:.2f} | {z.bid:.2f} | {z.back:.2f} | {pc(1 - z.back / z.open)} |")
    L += ["", "## Slips", "", "| index | structure | sessions left | days | measured (s.e.) | charged | 09:15:05 plain |", "|---|---|---|---|---|---|---|"]
    for s in st.SYMS:
        for k in ("straddle", "strangle", "walls", "put", "call"):
            x = slip[s][k]
            for i, g in enumerate(sl.GROUPS):
                src = "" if x["from"][i] == s else f" (from {x['from'][i]})"
                L.append(f"| {s} | {tr.NAMES[k]} | {g} | {x['days'][i]} | {pc(x['cut'][i])} ({pc(x['se'][i])}){src} | {pc(x['charged'][i])} | "
                         f"{pc(x['plain'][i])} |")
    for s in st.SYMS:
        L += ["", f"## {s}: the ten best rules in dev at the charged slips", "",
              "| rule | stop | hold | days | trades | official open | measured (t) | charged (t) | won | dev, charged | dev Sharpe |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(rows[s], key=lambda r: -(r["sharpe_dev"] if math.isfinite(r["sharpe_dev"]) else -9))[:10]:
            L.append(f"| {tr.NAMES[r['structure']]}{'' if r['eligible'] else ' (out)'} | {r['stop']} | {r['hold']} | {'2+ left' if r['min_left'] else 'all'} | "
                     f"{r['trades_holdout']} | {lk(r['raw']['net_holdout'])} | {lk(r['one']['net_holdout'])} ({r['one']['t']:.1f}) | {lk(r['net_holdout'])} "
                     f"({r['t']:.1f}) | {r['won']:.0f}% | {lk(r['net_dev'])} | {r['sharpe_dev'] * math.sqrt(252):.2f} |")
    L += ["", "Every rule: results/trades_first.csv. Every day and second: results/first_sales.csv.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
