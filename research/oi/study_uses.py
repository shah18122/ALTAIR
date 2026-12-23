#!/usr/bin/env python3
"""research/oi/study_uses.py -- can the data say what a position was opened for, and how steady is the split the
OI live tab shows (uses.py)? RESULTS_USES.md.

  sides     does a contract's IV (the future's price) rise in the minutes buyers opened its OI? The traded side
            is every trade against its quote (flow_1m).
  pairs     are a call and a put of one strike opened in the same minutes, more than the strikes next to them, by
            traded side? A straddle seller sells both.
  splits    the day's new OI by use, with the legs matched within 5, 15 and 30 minutes, on every strike and on
            the ones the live feed carries.

Order flow is read against the same minute only, never against what prices did next: the test registered in
HYPOTHESES_ENGINE.md stays locked.

    python3 research/oi/study_uses.py --data <altair-data>        -> the tables, results/uses_checks.csv
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live                          # noqa: E402
import uses                          # noqa: E402

STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0}
NEAR = 5                             # strikes each side of the ATM
CLEAR = 0.1                          # a minute has a side when one is ahead by a tenth of its volume
NOON = 165                           # minutes from 09:15
OPTIONS = ["call", "put"]


def recorded(data: Path) -> list[str]:
    return sorted(p.name[:10] for p in (data / "flow").glob("*/*.csv.gz") if (data / "bars" / p.parent.name / p.name).is_file())


def minutes(data: Path, day: str) -> pd.DataFrame:
    """A recorded day's contracts by minute, with the changes in OI, price and IV and `side`: +1 buyers, -1 sellers."""
    bars, iv, flow = (pd.read_csv(data / kind / day[:4] / f"{day}.csv.gz", low_memory=False) for kind in ("bars", "chain_iv", "flow"))
    m = live.load_minutes(bars, iv, dt.date.fromisoformat(day))
    ahead = (flow.buy_vol - flow.sell_vol) / (flow.buy_vol + flow.sell_vol).where(lambda v: v > 0)
    flow = pd.DataFrame({"t": pd.to_datetime(flow.time.astype(str).str.slice(0, 19)), "fyers": flow.fyers,
                         "side": np.where(ahead.abs() > CLEAR, np.sign(ahead), 0.0)})
    m = m.merge(flow, on=["t", "fyers"], how="left")
    m = m[(m.t >= f"{day} 09:15") & (m.t < f"{day} 15:30")].sort_values(["fyers", "t"])
    m[["d_oi", "d_px", "d_iv"]] = m.groupby("fyers")[["oi", "close", "iv"]].diff()
    return m


def sides(m: pd.DataFrame) -> list[dict]:
    out = []
    for u in STEP:
        for what, kinds, by in (("options, by IV", OPTIONS, "d_iv"), ("futures, by price", ["future"], "d_px")):
            g = m[(m.underlying == u) & m.kind.isin(kinds) & (m.d_oi > 0) & (m.side.abs() == 1) & m[by].notna() & (m[by] != 0)]
            if len(g):
                out.append({"index": u, "new OI": what, "right %": 100 * np.average(np.sign(g[by]) == g.side, weights=g.d_oi)})
    return out


def pairs(m: pd.DataFrame, day: str) -> list[dict]:
    """Of a call's and a put's new OI that day, the part opened in the same minutes: one strike, and less its neighbours'."""
    out = []
    for u, step in STEP.items():
        o = m[(m.underlying == u) & m.kind.isin(OPTIONS)]
        o = o[(o.expiry == o.expiry[o.expiry >= day].min()) & (o.d_oi > 0) & (o.side.abs() == 1)]
        spot = m[m.fyers == live.INDEX_OF[u]].drop_duplicates("t").set_index("t").close
        o = o[o.t.isin(spot.index)]
        o = o.assign(off=np.rint(o.strike / step) - np.rint(spot.reindex(o.t).values / step))
        when = {}                    # (kind, side) -> strikes from the ATM x minutes, a row's OI adding up to 1
        for k, g in o[o.off.abs() <= NEAR].groupby(["kind", "side"]):
            x = g.pivot_table(index="off", columns="t", values="d_oi", aggfunc="sum").reindex(index=range(-NEAR, NEAR + 1), columns=spot.index)
            when[k] = x.div(x.sum(axis=1, min_count=1), axis=0).fillna(0).where(x.notna().any(axis=1), np.nan).values
        for name, call, put in (("both sold", -1, -1), ("both bought", 1, 1), ("one sold, one bought", -1, 1), ("one sold, one bought", 1, -1)):
            if ("call", call) in when and ("put", put) in when:
                v = np.minimum(when["call", call][:, None], when["put", put][None]).sum(axis=2)
                near = [v[i, i] - np.nanmean([v[i - 1, i], v[i + 1, i], v[i, i - 1], v[i, i + 1]]) for i in range(1, 2 * NEAR)]
                out.append({"day": day, "index": u, "call and put": name, "together %": 100 * np.nanmean(np.diag(v)),
                            "more than next strikes": 100 * np.nanmean(near)})
    return out


def expiry_of(day: str, u: str) -> str:
    """The expiry traded that day: NIFTY's Tuesday, BANKNIFTY's last Tuesday of the month."""
    d = dt.date.fromisoformat(day)
    e = d + dt.timedelta((1 - d.weekday()) % 7)
    while u == "BANKNIFTY" and (e + dt.timedelta(7)).month == e.month:
        e += dt.timedelta(7)
    return e.isoformat()


def splits(data: Path, feed: dict[str, set[str]]) -> list[dict]:
    """FYERS's saved days whose own expiry is still in them (it lists no expired contract)."""
    out = []
    for f in sorted((data / "fyers_oi" / "chain").iterdir()):
        for u in STEP:
            got, e = uses.read_day(f, u), expiry_of(f.name, u)
            if got is None or e not in set(got[0].expiry):
                continue
            c, tables = got[0], uses.minute_tables(*got)
            for on, k in (("all", c), ("the feed's", c[~c.kind.isin(["CE", "PE"]) | c.ticker.isin(feed.get(f.name, ()))])):
                if on != "all" and f.name not in feed:
                    continue
                s = uses.day_session(k, tables, e, {})
                for at, n in (("12:00", NOON), ("close", uses.MINUTES)):
                    for w in (5, 15, 30):
                        x = uses.split_today(replace(s, oi=s.oi[:n], px=s.px[:n], spot=s.spot[:n]), w)[0]
                        out.append({"day": f.name, "index": u, "at": at, "strikes": on, "minutes": w, "lakh": x.sum() / 1e5} | {
                            name: 100 * x[use][[q[0] in right for q in s.keys]].sum() / x.sum() for name, use, right in uses.ROWS if use != uses.OLDER})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, required=True, help="the altair-data clone")
    data = ap.parse_args().data
    who, both, feed = [], [], {}
    for day in recorded(data):
        m = minutes(data, day)
        feed[day] = set(m.fyers)
        who += sides(m)
        both += pairs(m, day)
    show = lambda title, x: print(f"\n{title}\n{x.round(1).to_string()}")  # noqa: E731
    show("The traded side of new OI, told by the minute's IV or price", pd.DataFrame(who).groupby(["index", "new OI"])["right %"].agg(["mean", "size"]))
    p = pd.DataFrame(both).groupby(["day", "index", "call and put"], as_index=False).mean()
    p = p.groupby(["index", "call and put"])[["together %", "more than next strikes"]].agg(["mean", "std", "size"])
    more = p["more than next strikes"]
    show("A call and a put of one strike opened in the same minutes",
         pd.DataFrame({"together %": p["together %"]["mean"], "more than next strikes": more["mean"], "t": more["mean"] / (more["std"] / np.sqrt(more["size"])), "days": more["size"]}))
    x = pd.DataFrame(splits(data, feed))
    x.round(2).to_csv(HERE / "results" / "uses_checks.csv", index=False)
    by = ["index", "at", "strikes", "minutes"]
    mean = lambda q: q.groupby(by).mean(numeric_only=True).assign(days=q.groupby(by).size())  # noqa: E731
    show("The day's new OI by use, %: the window", mean(x[x.strikes == "all"]))
    show("The day's new OI by use, %: the strikes, on the recorded days", mean(x[(x.minutes == uses.WINDOW) & x.day.isin(feed)]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
