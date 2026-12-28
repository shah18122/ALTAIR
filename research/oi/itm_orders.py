"""research/oi/itm_orders.py -- a big new position in an in-the-money option (HYPOTHESES_ITM.md): one definition for the
study (study_itm.py) and the OI live tab (ops/linux/oi_live.py).

An event: the OI of a call at least one strike in the money, or of a put likewise, grows by LOTS within three minutes.
Later ones of the same side within half an hour are the same event. A call event says up, a put event down.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

LOTS = {"NIFTY": 15000, "BANKNIFTY": 700}     # new lots in WINDOW minutes; both come about 1.6 times a day
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0}    # one strike
WINDOW, SAME = 3, 30                          # minutes
SESSION = 375                                 # minutes 09:15 .. 15:29, numbered from 0
SAYS = {"call": 1, "put": -1}


def minute_of(t: pd.Series) -> pd.Series:
    """The minute's number in the session (bar START times)."""
    return t.dt.hour * 60 + t.dt.minute - 555


def grid(opt: pd.DataFrame, col: str, fill: bool) -> pd.DataFrame:
    """Session minutes x contract. fill: carry the last value on (OI, prices); else 0 where nothing traded."""
    g = opt.pivot_table(index="n", columns="fyers", values=col, aggfunc="last").reindex(range(SESSION))
    return g.ffill() if fill else g.fillna(0.0)


def events(opt: pd.DataFrame, spot: pd.Series, underlying: str, lot: int) -> list[dict]:
    """opt: one index's options of one expiry and day, a row a minute (n, fyers, kind, strike, volume, oi and, where the trade
    side is known, bought and sold), quantities in units. spot: the index's close by minute number.
    Every event in time order; `n` is the minute at whose end it is known."""
    opt = opt[(opt.n >= 0) & (opt.n < SESSION)]
    if not len(opt):
        return []
    oi = grid(opt, "oi", True)
    meta = opt.drop_duplicates("fyers").set_index("fyers")[["kind", "strike"]].reindex(oi.columns)
    new = (oi - oi.shift(WINDOW)) / lot
    sums = {c: grid(opt, c, False).rolling(WINDOW, min_periods=1).sum() / lot for c in ("volume", "bought", "sold") if c in opt}
    s = spot.reindex(range(SESSION)).ffill().to_numpy(float)
    out = []
    for kind, sign in SAYS.items():
        cols = meta.index[meta.kind == kind]
        if not len(cols):
            continue
        k = meta.strike[cols].to_numpy(float)
        inside = sign * (s[:, None] - k[None, :]) >= STEP[underlying]
        big = np.where(inside, new[cols].to_numpy(float), np.nan)
        last = -SAME - 1
        for n in np.flatnonzero((np.nan_to_num(big, nan=-1.0) >= LOTS[underlying]).any(axis=1)):
            if n - last <= SAME:
                continue
            last = int(n)
            j = int(np.nanargmax(big[n]))
            c = cols[j]
            e = {"n": last, "kind": kind, "says": sign, "strike": float(k[j]), "fyers": c, "spot": float(s[n]), "new": float(big[n, j]),
                 "before": float(oi[c].iloc[n - WINDOW]) / lot}
            out.append(e | {x: float(g[c].iloc[n]) for x, g in sums.items()})
    return sorted(out, key=lambda e: (e["n"], e["kind"]))
