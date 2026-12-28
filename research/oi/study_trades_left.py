#!/usr/bin/env python3
"""research/oi/study_trades_left.py -- the trade ideas judged by days to expiry (HYPOTHESES_TRADES.md, addendum 3).

study_trades.py sells at the official open, the first print of the day. Near expiry that print is far above
what a sale at 09:16 gets. Here every rule is charged its own first-minute loss, spread and stop slip,
measured on the FYERS days apart for 0-1 sessions left to expiry and for 2 or more, and each same-day rule is also run
without expiry day and the day before. Both indices are picked again on 2019-22 at twice those slips and
judged on 2023 on; the pick, or "no trade", goes to results/trade_picks.json for the OI live tab.

    research/oi/fetch_nse.py --from 2019-01-01     # the git-ignored NSE daily F&O cache
    ALTAIR_DATA=<altair-data> research/oi/study_trades_left.py
        -> results/trades_left.csv, results/trade_fills.csv, results/trade_picks.json, RESULTS_TRADES_LEFT.md
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import optimize, stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import study_trades as st           # noqa: E402
import timeframes as tf             # noqa: E402
import trades as tr                 # noqa: E402

UNTIL = "2026-12-24"                 # the last FYERS day of the registered measure
SPREADS = HERE.parent / "costs" / "results" / "spread_by_minute.csv.gz"
FEW = 5                              # a group with fewer days (entry) or stops borrows, as registered
FAR = 2
GROUPS = ("0-1", "2+")
WORSE = (0.0, 0.01, 0.02, 0.03, 0.05)  # reported: entries this much lower again than measured


def b76(f: float, k: float, sd: float, right: str) -> float:
    """Black-76, undiscounted; sd = vol x sqrt(time)."""
    d1 = math.log(f / k) / sd + sd / 2
    n = stats.norm.cdf
    return f * n(d1) - k * n(d1 - sd) if right == "CE" else k * n(sd - d1) - f * n(-d1)


def put_back(p: float, f1: float, f0: float, k: float, right: str) -> float:
    """The price p, seen with the forward at f1, had the forward been f0: the same vol at another level. p itself
    when no vol gives p."""
    try:
        sd = optimize.brentq(lambda s: b76(f1, k, s, right) - p, 1e-5, 3.0)
    except ValueError:
        return p
    return b76(f0, k, sd, right)


def forward(px: dict, near: float) -> float:
    """Put-call parity at the strike nearest `near`, or where call and put are closest when that is NaN.
    px: {(strike, right): price}."""
    both = [k for k, r in px if r == "CE" and (k, "PE") in px]
    if not both:
        return math.nan
    k = min(both, key=(lambda x: abs(x - near)) if math.isfinite(near) else (lambda x: abs(px[(x, "CE")] - px[(x, "PE")])))
    return k + px[(k, "CE")] - px[(k, "PE")]


def first_minute(mins: st.Minutes, day: str, expiry: str) -> dict:
    """{(strike, right): the 09:16 price} of every contract of one expiry that traded in the first minute."""
    done = mins.__dict__.setdefault("first", {})
    if (day, expiry) in done:
        return done[(day, expiry)]
    mins.leg(day, expiry, "CE", 0.0)                         # fills the day's cache
    bars, key = mins.cache[day]
    out = done[(day, expiry)] = {}
    for (e, right, k), t in key.items():
        q = bars.get(t) if e == expiry else None
        if q is not None:
            q = q[(q.hm == "09:15") & (q.volume > 0) & (q.close > 0)]
            if len(q):
                out[(k, right)] = float(q.close.iloc[0])
    return out


def fyers_days(m: st.Market, mins: st.Minutes, structure: str) -> list[dict]:
    """The structure sold at 09:16 on every FYERS day with all its legs: the official open, the 09:16 price, that
    price put back to the opening level, and its stops at twice the price."""
    saved = {d for d in mins.days() if d <= UNTIL}
    out = []
    for p in st.positions(m, structure, "2x", "1")[0]:
        day = str(p["entry_day"].date())
        if day not in saved:
            continue
        label = st.op.follow(m.moves, p["label"], p["day"], p["entry_day"])
        exp = str(label.date())
        got = [st.minute_leg(mins.leg(day, exp, x["right"], x["strike"]), 2.0) for x in p["legs"]]
        if any(g is None for g in got):
            continue
        opens = {k: r[0] for k, r in m.book(p["entry_day"], label).items() if r[4] > 0 and r[0] > 0}
        f0, f1 = forward(opens, m.opens[p["entry_day"]]), forward(first_minute(mins, day, exp), math.nan)
        ok = math.isfinite(f0) and math.isfinite(f1)
        back = [put_back(g["entry"], f1, f0, x["strike"], x["right"]) if ok else g["entry"] for g, x in zip(got, p["legs"])]
        out.append({"index": m.sym, "structure": structure, "day": day, "left": p["left"], "group": GROUPS[p["left"] > st.NEAR],
                    "open": sum(x["entry"] for x in p["legs"]), "at_0916": sum(g["entry"] for g in got), "put_back": sum(back),
                    "stops": sum(g["stop"] is not None for g in got), "stop_sum": sum(g["stop"] or 0 for g in got),
                    "late_sum": sum(g["late"] for g in got if g["stop"])})
    return out


def spreads() -> pd.DataFrame:
    """The recorder's half-spreads at 09:16, with their group."""
    b = pd.read_csv(SPREADS)
    b = b[(b.hm == "09:16") & (b.day <= UNTIL)]
    left = [int(np.busday_count(np.datetime64(x), np.datetime64(y))) for x, y in zip(b.day, b.expiry)]
    return b.assign(group=[GROUPS[x > st.NEAR] for x in left])


def spread(sym: str, structure: str, book: pd.DataFrame) -> list[float]:
    """Per group: the median half-spread over the mid at 09:16, less what the costs already take."""
    base = "strangle" if structure.startswith(("strangle", "walls")) else "straddle"
    if sym == "BANKNIFTY":
        base = "straddle"                                    # its strangle's strikes are not recorded
    b = book[(book["index"] == sym) & (book.structure == base)]
    med = [b[b.group == g].half_pct.median() / 100 for g in GROUPS]
    med = [med[1 - i] if not math.isfinite(x) else x for i, x in enumerate(med)]
    return [max(x - st.CHARGED, 0.0) for x in med]


def slips(sym: str, structure: str, days: pd.DataFrame, book: pd.DataFrame) -> dict:
    """One structure's slips per group (0-1, 2+ sessions left): the entry cut (put back + spread), the same from the
    plain 09:16 price, the stop slip, and how many days and stops are its own."""
    other = next(s for s in st.SYMS if s != sym)
    mine = days[(days["index"] == sym) & (days.structure == structure)]
    sp = spread(sym, structure, book)
    out = {"cut": [], "plain": [], "stop": [], "days": [], "stops": [], "from": []}
    for i, g in enumerate(GROUPS):
        d, src = mine[mine.group == g], sym
        if len(d) < FEW:
            d, src = days[(days["index"] == other) & (days.structure == structure) & (days.group == g)], other
        gap = {c: float((1 - d[c] / d.open).mean()) if len(d) else 0.0 for c in ("put_back", "at_0916")}
        s = mine[mine.group == g]
        for pool in (s, days[(days["index"] == sym) & (days.group == g)], days[days.group == g]):
            if pool.stops.sum() >= FEW:
                break
        out["cut"].append(st.pos_part(gap["put_back"]) + sp[i])
        out["plain"].append(st.pos_part(gap["at_0916"]) + sp[i])
        out["stop"].append(st.pos_part(pool.late_sum.sum() / pool.stop_sum.sum() - 1) if pool.stop_sum.sum() else 0.0)
        out["days"].append(int((mine.group == g).sum()))
        out["stops"].append(int(s.stops.sum()))
        out["from"].append(src)
    return out


def times(x: list[float], k: float) -> tuple[float, float]:
    return (k * x[0], k * x[1])


def pick_again(m: st.Market, slip: dict) -> tuple[list[dict], dict | None]:
    """Every rule at twice its own slips (or at `charged`): the best dev Sharpe, judged on the holdout."""
    rows = []
    for hold in tr.HOLDS:
        for min_left in (0, FAR) if hold == "1" else (0,):
            for stop in tr.STOPS:
                for s in tr.STRUCTURES:
                    x = slip[s]
                    r = {"structure": s, "stop": stop, "hold": hold, "min_left": min_left}
                    zero = [0.0, 0.0] if tr.STOPS[stop] is None else x["stop"]
                    one = st.judged(m, r, times(x["cut"], 1), times(zero, 1))
                    two = st.judged(m, r, x.get("charged", times(x["cut"], st.FACTOR)), times(zero, st.FACTOR))
                    plain = st.judged(m, r, times(x["plain"], 1), times(zero, 1))
                    raw = st.judged(m, r, 0.0, 0.0)
                    rows.append({**two, "one": one, "raw": raw, "plain": plain, "eligible": s != "ema"})
    c = [r for r in rows if r["eligible"] and r["net_dev"] > 0 and r["trades_dev"] >= st.MIN_DEV_TRADES
         and math.isfinite(r["sharpe_dev"])]
    best = max(c, key=lambda r: r["sharpe_dev"]) if c else None
    if best is not None:
        best["pass"] = bool(best["net_holdout"] > 0 and best["p"] < 0.05)
    return rows, best


def picks_json(old: dict, best: dict, slip: dict, real: dict, last: str) -> dict:
    """What trade_idea.py reads: the rule and its numbers per index, or why there is none."""
    out = {}
    for s, b in best.items():
        if b is None or not b["pass"]:
            out[s] = {"index": s, "suggest": False}
            continue
        one, raw, d = b["one"], b["raw"], real[s]
        out[s] = {k: b[k] for k in ("index", "structure", "stop", "hold", "min_left", "rule", "trades_holdout", "p")} | {
            "suggest": True, "net_holdout": raw["net_holdout"], "net_dev": b["net_dev"], "net_measured": one["net_holdout"],
            "won_measured": one["won"], "worst_measured": one["worst"], "net_double": b["net_holdout"],
            "thin": bool(b["net_holdout"] <= 0), "entry_slip": slip[s][b["structure"]]["cut"],
            "stop_slip": slip[s][b["structure"]]["stop"], "fyers_days": len(d), "fyers_net": sum(x["late"] for x in d),
            "fyers_won": sum(x["late"] > 0 for x in d)}
    return {"written": "2026-12-28", "test": "research/oi/HYPOTHESES_TRADES.md, addendum 3", "holdout_from": "2023-01-01",
            "holdout_to": last, "ema_helps": old.get("ema_helps", False), "picks": out}


def main() -> int:
    data = st.load()
    markets = {s: st.Market(s, data.pop(s)) for s in st.SYMS}
    mins = {s: st.Minutes(s) for s in st.SYMS}
    days = pd.DataFrame([x for s in st.SYMS for k in tr.STRUCTURES for x in fyers_days(markets[s], mins[s], k)])
    return run(markets, mins, days)


def run(markets: dict, mins: dict, days: pd.DataFrame) -> int:
    book = spreads()
    slip = {s: {k: slips(s, k, days, book) for k in tr.STRUCTURES} for s in st.SYMS}
    rows, best, real = {}, {}, {}
    for s in st.SYMS:
        rows[s], best[s] = pick_again(markets[s], slip[s])
        b = best[s]
        if b is not None:
            traded = set(days[(days["index"] == s) & (days.structure == b["structure"]) & (days.left >= b["min_left"])].day)
            real[s] = [d for d in st.fills(markets[s], mins[s], b["structure"], b["stop"])["days"] if d["day"] in traded]
            b["worse"] = [(x, st.judged(markets[s], b, tuple(c / st.FACTOR + x for c in b["cut"]),
                                        tuple(c / st.FACTOR for c in b["slip"]))["net_holdout"]) for x in WORSE]
            pos, _ = st.positions(markets[s], b["structure"], b["stop"], b["hold"], b["one"]["cut"], b["one"]["slip"], b["min_left"])
            b["years"] = pd.Series([p["net"] for p in pos]).groupby([p["entry_day"].year for p in pos]).agg(["size", "sum"])
    path = HERE / "results" / "trade_picks.json"
    last = str(max(m.days[-1] for m in markets.values()).date())
    js = picks_json(json.loads(path.read_text()), best, slip, real, last)
    path.write_text(json.dumps(js, indent=1, default=lambda v: v.item()) + "\n")
    days.sort_values(["index", "structure", "day"]).to_csv(HERE / "results" / "trade_fills.csv", index=False, float_format="%.6g",
                                                          lineterminator="\n")
    write_rules(HERE / "results" / "trades_left.csv", rows)
    (HERE / "RESULTS_TRADES_LEFT.md").write_text(report(markets, days, slip, rows, best, real, js))
    for s in st.SYMS:
        b = best[s]
        print(s, "no rule makes money in dev" if b is None else
              f"{'SHOWN' if b['pass'] else 'NOT SHOWN'}: {b['rule']} | dev {b['net_dev']:,.0f} holdout x2 {b['net_holdout']:,.0f} (t {b['t']:.2f}, p "
              f"{b['p']:.4f}) x1 {b['one']['net_holdout']:,.0f} (t {b['one']['t']:.2f}) no slips {b['raw']['net_holdout']:,.0f}")
    return 0


def write_rules(path: Path, rows: dict) -> None:
    """Every rule of a study, one row each."""
    cols = ["index", "structure", "stop", "hold", "min_left", "trades_dev", "trades_holdout", "net_dev_raw", "net_holdout_raw",
            "net_dev_plain", "net_holdout_plain", "net_dev_measured", "net_holdout_measured", "t_measured", "net_dev", "sharpe_dev",
            "net_holdout", "won", "worst", "max_dd", "t", "p", "cut_near", "cut_far", "slip_near", "slip_far"]
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in (r for s in st.SYMS for r in rows[s]):
            x = {**r, "net_dev_raw": r["raw"]["net_dev"], "net_holdout_raw": r["raw"]["net_holdout"],
                 "net_dev_plain": r["plain"]["net_dev"], "net_holdout_plain": r["plain"]["net_holdout"],
                 "net_dev_measured": r["one"]["net_dev"], "net_holdout_measured": r["one"]["net_holdout"], "t_measured": r["one"]["t"],
                 "cut_near": r["cut"][0], "cut_far": r["cut"][1], "slip_near": r["slip"][0], "slip_far": r["slip"][1]}
            w.writerow({k: (f"{x[k]:.6g}" if isinstance(x[k], float) else x[k]) for k in cols})


def report(markets, days, slip, rows, best, real, js) -> str:
    lk, rs = st.lk, st.rs
    pc = lambda x: f"{100 * x:.1f}%" if math.isfinite(x) else "-"  # noqa: E731
    L = ["# Option-selling trade ideas by days to expiry: results", "",
         "Addendum 3 of HYPOTHESES_TRADES.md, pushed before the first run. The official open, the price the daily-file backtest "
         "sells at, against what a sale at 09:16 gets, apart for 0-1 and 2 or more sessions left to expiry. Rs lakh for one lot "
         f"unless said; dev = 2019-22, holdout = 2023 to {js['holdout_to']}. Not blind: this holdout has been looked at many times. "
         "The live log is the fresh evidence.", ""]
    for s in st.SYMS:
        b = best[s]
        if b is None:
            L.append(f"- **{s}: no trade.** No rule makes money in dev at twice its slips.")
            continue
        o = b["one"]
        L.append(f"- **{s}: {'shown' if b['pass'] else 'no trade'}.** {'' if b['pass'] else 'The best rule in dev fails the holdout: '}{b['rule']}. "
                 f"At twice its slips: dev {lk(b['net_dev'])}, holdout {lk(b['net_holdout'])} over {b['trades_holdout']} trades (NW t {b['t']:.2f}, one-sided "
                 f"p {b['p']:.3f}). At its measured slips: holdout {lk(o['net_holdout'])}, {o['won']:.0f}% won, worst {rs(o['worst'])}, max drawdown "
                 f"{rs(o['max_dd'])}, t {o['t']:.2f}. On the daily files without them: {lk(b['raw']['net_holdout'])}.")
    for s, k in (("NIFTY", "straddle"), ("BANKNIFTY", "strangle")):
        r = next(r for r in rows[s] if (r["structure"], r["stop"], r["hold"], r["min_left"]) == (k, "2x", "1", 0))
        L.append(f"- The tab's idea until now, {s} {tr.NAMES[k]} every day: holdout {lk(r['raw']['net_holdout'])} on the daily files, "
                 f"{lk(r['one']['net_holdout'])} at the measured slips, {lk(r['net_holdout'])} at twice them.")
    for s in st.SYMS:
        b = best[s]
        if b is None or not b["pass"]:
            continue
        L += ["", f"## {s}: the pick by year and with worse entries", "", "Net at the measured slips, Rs for one lot.", "",
              "| " + " | ".join(str(y) for y in b["years"].index) + " |", "|" + "---|" * len(b["years"]),
              "| " + " | ".join(rs(x) for x in b["years"]["sum"]) + " |", "",
              "Holdout, Rs lakh, with every entry lower again than measured by: " + ", ".join(f"{x:.0%} {lk(n)}" for x, n in b["worse"])
              + ". The first minute's mean is known to about one standard error of the table below, so this is the risk that counts.", "",
              f"On the {len(real[s])} FYERS days it trades: net {rs(sum(d['late'] for d in real[s]))}, {sum(d['late'] > 0 for d in real[s])} won "
              f"(daily files, same days: {rs(sum(d['daily'] for d in real[s]))})."]
    L += ["", "## The first minute", "",
          "Mean over the FYERS days with every leg. *Put back* = the 09:16 price at the index level of the opening prints; *plain* = the "
          "09:16 price itself. Both as a loss against the official open (minus = 09:16 was dearer). *Charged* = put back plus the spread "
          "over the costs' 0.25%, floored at 0; the rules below pay twice that.", "",
          "| index | structure | sessions left | days | put back (s.e.) | plain (s.e.) | days dearer at the open | charged | stops | stop slip |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for s in st.SYMS:
        for k in ("straddle", "strangle", "walls", "put", "call"):
            for i, g in enumerate(GROUPS):
                d = days[(days["index"] == s) & (days.structure == k) & (days.group == g)]
                a, b = 1 - d.put_back / d.open, 1 - d.at_0916 / d.open
                se = lambda x: x.std() / math.sqrt(len(x)) if len(x) > 1 else math.nan  # noqa: E731
                x = slip[s][k]
                borrowed = "" if x["from"][i] == s else f" (from {x['from'][i]})"
                L.append(f"| {s} | {tr.NAMES[k]} | {g} | {len(d)} | " + (f"{pc(a.mean())} ({pc(se(a))}) | {pc(b.mean())} ({pc(se(b))}) | {int((a > 0).sum())}"
                         if len(d) else "- | - | -") + f" | {pc(x['cut'][i])}{borrowed} | {x['stops'][i]} | {pc(x['stop'][i])} |")
    for s in st.SYMS:
        L += ["", f"## {s}: every rule", "",
              "Holdout net without slips, at the plain 09:16 price, at the measured slips and at twice them; the pick is made on dev at twice.", "",
              "| rule | stop | hold | days | trades | no slips | plain | measured (t) | twice (t) | won | dev at twice | dev Sharpe |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(rows[s], key=lambda r: -(r["sharpe_dev"] if math.isfinite(r["sharpe_dev"]) else -9)):
            L.append(f"| {tr.NAMES[r['structure']]}{'' if r['eligible'] else ' (out)'} | {r['stop']} | {r['hold']} | {'2+ left' if r['min_left'] else 'all'} | "
                     f"{r['trades_holdout']} | {lk(r['raw']['net_holdout'])} | {lk(r['plain']['net_holdout'])} | {lk(r['one']['net_holdout'])} ({r['one']['t']:.1f}) | "
                     f"{lk(r['net_holdout'])} ({r['t']:.1f}) | {r['won']:.0f}% | {lk(r['net_dev'])} | {r['sharpe_dev'] * math.sqrt(252):.2f} |")
    L += ["", "Every rule: results/trades_left.csv. Every FYERS day: results/trade_fills.csv.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    raise SystemExit(main())
