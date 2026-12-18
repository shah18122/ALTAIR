#!/usr/bin/env python3
"""research/oi/sim_legs.py -- next-session prices behind every OI study day, for the Simulator.

For each (day, index) row of results/signals_daily.csv.gz this writes the prices of the
session after it (the OI study's t+1):

    spot_open, spot_close      FYERS index open and close (the study's direction measure)
    fut_*                      NSE near-month index future: expiry, open, close
    opt_expiry, strike         the study's ATM: near expiry (>= 1 day out), strike nearest the spot open
    ce_open .. pe_close        NSE open and close of that call and put (blank when the study
                               dropped the leg: no trade that day or no open price)

-> results/legs_daily.csv.gz. ops/linux/chsim.py (Simulator > Backtest, oi_* strategies)
prices its trades from this file, so the Simulator reproduces the study's legs exactly:
short_ce = ce_open - ce_close - (1.25% of ce_open + 1 pt NIFTY / 3 pts BANKNIFTY).

    python3 research/oi/sim_legs.py          # needs the NSE cache (fetch_nse.py) and FYERS daily
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import positioning as pz  # noqa: E402
import study as st  # noqa: E402

OUT = HERE / "results" / "legs_daily.csv.gz"
COLS = ["day", "symbol", "next_day", "spot_open", "spot_close", "fut_expiry", "fut_open", "fut_close",
        "opt_expiry", "strike", "ce_open", "ce_close", "pe_open", "pe_close"]


def legs_of(rows: pd.DataFrame, sym: str, day: str, spot_open: float) -> dict:
    out: dict = {}
    f = rows[(rows.symbol == sym) & (rows.instrument == "FUTIDX") & (rows.expiry >= day)].sort_values("expiry")
    if len(f) and f.open.iloc[0] > 0:
        out.update(fut_expiry=f.expiry.iloc[0], fut_open=float(f.open.iloc[0]), fut_close=float(f.close.iloc[0]))
    x = rows[(rows.symbol == sym) & rows.right.isin(["CE", "PE"])]
    e = pz.near_expiry(x, day)
    x = x[x.expiry == e]
    if x.empty or not np.isfinite(spot_open):
        return out
    # same pick as study.option_legs
    k = x.strike.iloc[(x.strike - spot_open).abs().argsort().iloc[0]]
    out.update(opt_expiry=e, strike=float(k))
    for side, key in (("CE", "ce"), ("PE", "pe")):
        y = x[(x.strike == k) & (x.right == side)]
        if y.empty or not (y.open.iloc[0] > 0) or not (y.contracts.iloc[0] > 0):
            continue
        out[f"{key}_open"], out[f"{key}_close"] = float(y.open.iloc[0]), float(y.close.iloc[0])
    return out


def main() -> int:
    sig = pd.read_csv(HERE / "results" / "signals_daily.csv.gz", usecols=["day", "symbol", "next_day"])
    sig = sig.dropna(subset=["next_day"])
    spot = {s: st.fyers_daily(st.SPOT[s]) for s in sig.symbol.unique()}
    out = []
    for nd, g in sig.groupby("next_day", sort=True):
        f = st.CACHE / "fo" / nd[:4] / f"{nd}.csv.gz"
        rows = st.load_fo(nd) if f.is_file() else None
        for r in g.itertuples():
            sp = spot[r.symbol]
            ts = pd.Timestamp(nd)
            o = float(sp.open.get(ts, np.nan))
            c = float(sp.close.get(ts, np.nan))
            rec = {"day": r.day, "symbol": r.symbol, "next_day": nd, "spot_open": o, "spot_close": c}
            if rows is not None:
                rec.update(legs_of(rows, r.symbol, nd, o))
            out.append(rec)
    df = pd.DataFrame(out).reindex(columns=COLS).sort_values(["day", "symbol"])
    df.to_csv(OUT, index=False, float_format="%.10g", lineterminator="\n")
    print(f"{len(df)} rows -> {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
