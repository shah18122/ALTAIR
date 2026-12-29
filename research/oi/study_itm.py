#!/usr/bin/env python3
"""research/oi/study_itm.py -- what the index did after a big new position in an in-the-money option, and what selling the
other side right after it earned (HYPOTHESES_ITM.md; the event is itm_orders.py, as the OI live tab shows it).

    ALTAIR_DATA=<altair-data> research/oi/study_itm.py      -> RESULTS_ITM.md, results/itm_events.csv
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "quant")]
import itm_orders as io             # noqa: E402
import timeframes as tf             # noqa: E402
from common import holm             # noqa: E402

FROM, UNTIL = "2026-11-04", "2026-12-24"
NOT_WHOLE = {"2026-11-10", "2026-12-01"}         # no session on tape
FYERS_DAYS = ("2026-11-25", "2026-11-26", "2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04")
INDEX = {"NIFTY": "NSE:NIFTY50-INDEX", "BANKNIFTY": "NSE:NIFTYBANK-INDEX"}
HORIZONS = {"30 min": 30, "60 min": 60, "15:25": io.SESSION}
SHOWN = {"15 min": 15} | HORIZONS
READINGS = {"any": "A, any", "bought": "B, more bought than sold"}
DRAWS = 10_000


def recorded(root: Path, day: str) -> dict:
    """{index: (options of the nearest expiry, the index's minute closes)} from the recorder's minute files."""
    b = pd.read_csv(root / "bars" / "2026" / f"{day}.csv.gz")
    b = b[b.time.astype(str).str[:10] == day]
    b["n"] = io.minute_of(pd.to_datetime(b.time.str[:19]))
    f = pd.read_csv(root / "flow" / "2026" / f"{day}.csv.gz")
    f = f[f.time.astype(str).str[:10] == day]
    f = f.assign(n=io.minute_of(pd.to_datetime(f.time.str[:19]))).rename(columns={"buy_vol": "bought", "sell_vol": "sold"})
    out = {}
    for s, sym in INDEX.items():
        o = b[(b.underlying == s) & b.kind.isin(["call", "put"])]
        o = o[o.expiry == o.expiry.min()].merge(f[["fyers", "n", "bought", "sold"]], on=["fyers", "n"], how="left")
        out[s] = (o, b[b.fyers == sym].drop_duplicates("n", keep="last").set_index("n").close)
    return out


def from_fyers(root: Path, day: str) -> dict:
    """The same for BANKNIFTY from FYERS's own history: OI but no trade side."""
    d = root / "fyers_oi" / "chain" / day
    b, meta = pd.read_csv(d / "BANKNIFTY_1m.csv.gz"), pd.read_csv(d / "BANKNIFTY.csv.gz")
    b["n"] = io.minute_of(pd.to_datetime(b.time.str[:19]))
    m = meta[meta.kind.isin(["CE", "PE"])]
    m = m[m.expiry == m.expiry.min()].assign(kind=lambda x: x.kind.map({"CE": "call", "PE": "put"}))
    o = b.merge(m[["ticker", "kind", "strike", "expiry"]], on="ticker").rename(columns={"ticker": "fyers"})
    return {"BANKNIFTY": (o, b[b.ticker == INDEX["BANKNIFTY"]].drop_duplicates("n", keep="last").set_index("n").close)}


class Day(io.Day):
    """One index and session of the test; side: the recording has the trade side."""

    def __init__(self, s: str, day: str, opt: pd.DataFrame, spot: pd.Series, side: bool):
        super().__init__(s, opt, spot)
        self.day, self.side, self.raw = day, side, (opt, spot)

    def net(self, n: int, h: int, kind: str) -> float:
        r = self.sale(n, h, kind)
        return r["net"] if r else math.nan


def measure(days: list[Day]) -> pd.DataFrame:
    """A row an event: what the index did over each horizon, against the same minute of the other sessions, and the sale."""
    rows = []
    for d in days:
        others = [x for x in days if x is not d]
        for e in d.events:
            n, sg, kind = e["n"] + 1, e["says"], "put" if e["says"] > 0 else "call"
            r = {"index": d.s, "day": d.day, "time": io.clock(e["n"]), **e,
                 "side": bool(d.side), "is_bought": bool(d.side and e["bought"] > e["sold"])}
            for name, h in SHOWN.items():
                base = np.array([x.move(n, h) for x in others])
                r[f"move {name}"] = sg * d.move(n, h)
                r[f"base {name}"] = sg * np.nanmean(base)
                r[f"base hit {name}"] = float(np.nanmean(np.where(np.isfinite(base), sg * base > 0, np.nan)))
                if name in HORIZONS:
                    r[f"sale {name}"] = d.net(n, h, kind)
                    r[f"sale base {name}"] = float(np.nanmean([x.net(n, h, kind) for x in others]))
            rows.append(r)
    return pd.DataFrame(rows)


def p_above_zero(x: np.ndarray, day: np.ndarray, rng) -> float:
    """One-sided: the share of bootstrap means at or below zero, whole days drawn."""
    g = pd.DataFrame({"x": x, "d": day}).dropna().groupby("d").x.agg(["sum", "size"]).to_numpy(float)
    if len(g) < 3:
        return 1.0
    pick = g[rng.integers(0, len(g), (DRAWS, len(g)))].sum(axis=1)
    return float((pick[:, 0] / pick[:, 1] <= 0).mean())


def score(ev: pd.DataFrame) -> pd.DataFrame:
    """The 12 tests of the index's move, and the sale next to each."""
    rng, rows = np.random.default_rng(28), []
    for reading in READINGS:
        for s in INDEX:
            x = ev[(ev["index"] == s) & (ev.is_bought | (reading == "any"))]
            for name in SHOWN:
                m, b = x[f"move {name}"], x[f"base {name}"]
                r = {"reading": reading, "index": s, "horizon": name, "events": int(m.notna().sum()), "days": x.day.nunique(),
                     "hits": int((m > 0).sum()), "base_hit": x[f"base hit {name}"].mean(), "move": m.mean(), "excess": (m - b).mean(),
                     "p": p_above_zero((m - b).to_numpy(float), x.day.to_numpy(), rng)}
                if name in HORIZONS:
                    q = x[f"sale {name}"]
                    r |= {"sales": int(q.notna().sum()), "net": q.sum(), "won": int((q > 0).sum()), "worst": q.min(),
                          "net_base": x[f"sale base {name}"][q.notna()].sum()}
                rows.append(r)
    t = pd.DataFrame(rows)
    main = t.horizon.isin(HORIZONS)
    t.loc[main, "holm"] = holm(t.p[main].to_numpy(float))
    t["holds"] = main & (t.excess > 0) & (t.holm < 0.05)
    t["trade"] = t.holds & (t.net > 0) & (t.net > t.net_base)
    return t


def report(ev: pd.DataFrame, t: pd.DataFrame, n_days: dict) -> str:
    rs = lambda x: f"{x:,.0f}" if math.isfinite(x) else "-"  # noqa: E731
    L = ["# After a big new position in an in-the-money option: results", "",
         f"HYPOTHESES_ITM.md, pushed before the run. {n_days['NIFTY']} sessions of NIFTY and {n_days['BANKNIFTY']} of BANKNIFTY, {FROM} to {UNTIL}; "
         "28 December, the day that raised the question, is not in it. A call event says up, a put event down; moves are signed that way.", ""]
    good = t[t.holds]
    L.append("**Nothing holds.** None of the 12 readings beats the same minute of other days after Holm." if not len(good) else
             "**Holds:** " + "; ".join(f"{r.index_} {READINGS[r.reading]}, {r.horizon}" for r in good.rename(columns={"index": "index_"}).itertuples()) + ".")
    L.append("**No trade idea:** no reading that holds also earns by selling the other side." if not t.trade.any() else
             "**Trade idea:** " + "; ".join(f"{r.index_} {READINGS[r.reading]}, {r.horizon}" for r in t[t.trade].rename(columns={"index": "index_"}).itertuples()) + ".")
    L += ["", "## The index after the event", "",
          "Right = moved the way the event says; usual = how often the index moves that way from the same minutes on the other sessions. "
          "Extra = the mean move less the usual one.", "",
          "| index | reading | until | events (days) | right | usual | mean move | extra | p | Holm |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in t.rename(columns={"index": "index_"}).itertuples():
        L.append(f"| {r.index_} | {READINGS[r.reading]} | {r.horizon} | {r.events} ({r.days}) | {r.hits} ({r.hits / max(r.events, 1):.0%}) | {r.base_hit:.0%} | "
                 f"{r.move:+.3f}% | {r.excess:+.3f}% | {r.p:.3f} | {'shown only' if not math.isfinite(r.holm) else f'{r.holm:.2f}'} |")
    L += ["", "## Selling the other side", "",
          "One lot of the at-the-money put after a call event, call after a put event, a minute after the event; bought back at the horizon or at "
          "twice its price; all charges and 0.25 % slippage a side (more than the quoted half-spread at these hours). Usual = the same sale at the same "
          "minutes on the other sessions.", "", "| index | reading | until | sales | net Rs | usual | won | worst |", "|---|---|---|---|---|---|---|---|"]
    for r in t[t.horizon.isin(HORIZONS)].rename(columns={"index": "index_"}).itertuples():
        L.append(f"| {r.index_} | {READINGS[r.reading]} | {r.horizon} | {r.sales:.0f} | {rs(r.net)} | {rs(r.net_base)} | {r.won:.0f} | {rs(r.worst)} |")
    L += ["", "## Every event", "", "Lots; bought / sold = traded at the ask / at the bid in the three minutes. Moves signed by the event.", "",
          "| index | day | known at | option | new | OI before | bought / sold | 15 min | 30 min | 60 min | 15:25 |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in ev.sort_values(["index", "day", "n"]).to_dict("records"):
        side = f"{r['bought']:,.0f} / {r['sold']:,.0f}" if r["side"] else "-"
        L.append(f"| {r['index']} | {r['day']} | {r['time']} | {r['strike']:.0f} {'CE' if r['kind'] == 'call' else 'PE'} | {r['new']:,.0f} | {r['before']:,.0f} | {side} | "
                 + " | ".join(f"{r[f'move {h}']:+.2f}%" if math.isfinite(r[f"move {h}"]) else "-" for h in SHOWN) + " |")
    return "\n".join(L + [""])


def p_by_day(x: pd.Series, day: pd.Series) -> float:
    """One-sided p of a mean above zero by a t-test on the days' sums: with few days the bootstrap is too kind."""
    g = (x - x.mean()).groupby(day).sum()
    return float(stats.t.sf(x.sum() / math.sqrt(len(g) / (len(g) - 1) * (g ** 2).sum()), len(g) - 1))


def after(ev: pd.DataFrame, days: dict[str, list[Day]]) -> str:
    """Looked at after the run: the reading that held with a stricter test, and with other sizes and windows."""
    b = ev[ev.is_bought]
    p = {s: p_by_day(x["move 30 min"] - x["base 30 min"], x.day) for s, x in b.groupby("index")}
    L = ["## After the run (not registered)", "",
         "**A lead, not proof.** The bootstrap flatters so few days: a t-test on the days' sums gives reading B at 30 minutes "
         f"p {p['BANKNIFTY']:.3f} in BANKNIFTY and {p['NIFTY']:.3f} in NIFTY, before any correction for 12 tries. And the extra move fades when the "
         "order is counted over another window or size (registered: 3 minutes, 700 lots BANKNIFTY, 15,000 NIFTY):", "",
         "| index | window | smallest size | | | largest size |", "|---|---|---|---|---|---|"]
    for s, sizes in (("BANKNIFTY", (300, 500, 700, 900)), ("NIFTY", (6000, 10000, 15000, 20000))):
        for w in (2, 3, 5):
            cells = []
            for lots in sizes:
                x = []
                for d in (d for d in days[s] if d.side):
                    for e in io.events(*d.raw, s, tf.LOT[s], w, lots):
                        if e["bought"] > e["sold"] and e["n"] + 1 < io.CLOSE:
                            n = e["n"] + 1
                            x.append(e["says"] * (d.move(n, 30) - np.nanmean([o.move(n, 30) for o in days[s] if o is not d])))
                cells.append(f"{lots:,} lots: {np.nanmean(x):+.3f}% ({len(x)})" if x else "-")
            L.append(f"| {s} | {w} min | " + " | ".join(cells) + " |")
    return "\n".join(["", *L, ""])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=Path(os.environ.get("ALTAIR_DATA", "/srv/altair-data")))
    ap.add_argument("--example", metavar="DAY", help="only print one day's events (28 December), outside the test")
    a = ap.parse_args()
    if a.example:
        for s, (o, spot) in recorded(a.data, a.example).items():
            d = Day(s, a.example, o, spot, True)
            for e in d.events:
                print(s, a.example, e, {h: round(d.move(e["n"] + 1, m), 3) for h, m in SHOWN.items()})
        return 0
    days = {s: [] for s in INDEX}
    for f in sorted((a.data / "bars" / "2026").glob("*.csv.gz")):
        day = f.name[:10]
        if FROM <= day <= UNTIL and day not in NOT_WHOLE and f.stat().st_size > 5000:
            for s, (o, spot) in recorded(a.data, day).items():
                days[s].append(Day(s, day, o, spot, True))
    for day in FYERS_DAYS:
        for s, (o, spot) in from_fyers(a.data, day).items():
            days[s].append(Day(s, day, o, spot, False))
    ev = pd.concat([measure(sorted(d, key=lambda x: x.day)) for d in days.values()], ignore_index=True)
    t = score(ev)
    ev.drop(columns=["fyers", "says"]).to_csv(HERE / "results" / "itm_events.csv", index=False, float_format="%.5g", lineterminator="\n")
    (HERE / "RESULTS_ITM.md").write_text(report(ev, t, {s: len(d) for s, d in days.items()}) + after(ev, days))
    print({s: len(d) for s, d in days.items()}, "sessions;", len(ev), "events")
    print(t.to_string(index=False, float_format=lambda x: f"{x:.3g}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
