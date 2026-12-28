"""research/oi/trade_idea.py -- today's option-selling trade idea for the OI live tab (ops/linux/oi_live.py).

Which rule, on which days, and whether an index gets an idea at all, come from results/trade_picks.json
(study_trades_left.py, HYPOTHESES_TRADES.md addendum 3: the backtest at what a 09:16 sale gets, by days to
expiry); the strikes from trades.py, the definition the backtest ran. Sell only, on paper: nothing here
places an order.

Timing, as a person can trade it: strikes picked at the index's official open, which the tape has as the
last pre-open price (09:08-09:09; equal to it on 28 of 28 recorded index days), so they are known before
09:15; every leg sold at its price at 09:16 (the end of the first minute; a leg first traded later is sold
at the end of that minute, up to 09:20); a leg is bought back at twice its price as soon as a later minute
trades there (at that minute's open when it opened above); the rest at 15:25. Costs: timeframes.charges,
one lot. A leg whose strike the live feed does not carry is read from FYERS's minute history (`fetch`).
The day's result is appended to data/research/oi/live/trade_ideas.csv: the forward record the daily-file
backtest cannot give.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

import live
import option_paths as op           # s1.atm, s1.implied: the backtest's own
import timeframes as tf
import trades as tr

HERE = Path(__file__).resolve().parent
PICKS = HERE / "results" / "trade_picks.json"
HOLIDAYS = HERE.parents[1] / "config" / "nse_holidays.csv"
# Minute bars are stamped at their START: the 09:15 bar ends at 09:16, the 15:24 bar at 15:25.
PRE_OPEN, OPEN_KNOWN, FIRST, LAST_ENTRY, EXIT = "09:00", "09:10", "09:15", "09:20", "15:25"
MIN = pd.Timedelta(minutes=1)
COLS = ["day", "symbol", "rule", "expiry", "legs", "entry", "exit", "how", "gross", "costs", "net", "spot_open",
        "iv", "eod_day", "made"]


def picks(path: Path = PICKS) -> dict:
    return json.loads(path.read_text()) if path.is_file() else {}


def holidays(path: Path = HOLIDAYS) -> list[np.datetime64]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text().splitlines():
        x = line.split(",")[0].strip()
        if x and not x.startswith("#") and x != "date":
            out.append(np.datetime64(x))
    return out


def sessions(a: dt.date, b: dt.date, hol: list) -> int:
    """Trading sessions from a to b, both included."""
    return int(np.busday_count(a, b + dt.timedelta(days=1), holidays=np.array(hol, dtype="datetime64[D]")))


def evening(rows: pd.DataFrame, file_day: dt.date, day: dt.date, underlying: str, hol: list) -> dict | None:
    """The contract, one standard deviation to expiry and the listed strikes, from the NSE file of the
    last session (file_day), for a trade entered on `day`: what the backtest knows on the evening of t."""
    o = rows[(rows.instrument == "OPTIDX") & (rows.symbol == underlying)]
    if underlying == "NIFTY":
        exps = o.expiry.unique()
    else:
        exps = rows[(rows.instrument == "FUTIDX") & (rows.symbol == underlying)].expiry.unique()
    exps = sorted(e for e in exps if dt.date.fromisoformat(str(e)[:10]) >= day)
    if not exps:
        return None
    label = exps[0]
    E = dt.date.fromisoformat(str(label)[:10])
    g = o[o.expiry == label]
    a = op.s1.atm(g)
    if a is None:
        return None
    K, C, P = a
    # as study_trades: T counts the sessions from the evening's close to expiry
    n_file = max(sessions(file_day + dt.timedelta(days=1), E, hol), 1)
    iv = op.s1.implied(K + C - P, K, C + P, n_file / 252)
    n_t = max(sessions(day, E, hol), 1)
    return {"expiry": str(label)[:10], "iv": iv, "sessions": n_t, "strikes": np.sort(g.strike.unique()).astype(float),
            "mv": iv * math.sqrt(n_t / 252) if np.isfinite(iv) else math.nan,
            "call_oi": dict(zip(g[g.right == "CE"].strike.astype(float), g[g.right == "CE"].oi.astype(float))),
            "put_oi": dict(zip(g[g.right == "PE"].strike.astype(float), g[g.right == "PE"].oi.astype(float)))}


NO_FILL = {"entry": math.nan, "entry_t": None, "stop": math.nan, "now": math.nan, "exit": None, "exit_t": None, "how": None}


def _hm(t) -> str:
    return pd.Timestamp(t).strftime("%H:%M")


def index_open(m: pd.DataFrame, underlying: str, day: dt.date, now: pd.Timestamp) -> float:
    """The index's official open: its last price of the pre-open session (final from 09:10), else the
    first price from 09:15. NaN while neither is known."""
    g = m[(m.fyers == live.INDEX_OF[underlying]) & (m.t >= pd.Timestamp(day)) & (m.close > 0)].sort_values("t")
    hm = g.t.dt.strftime("%H:%M")
    pre, first = g[(hm >= PRE_OPEN) & (hm < FIRST)], g[(hm >= FIRST) & (g.open > 0)]
    if len(pre) and (len(first) or _hm(now) >= OPEN_KNOWN):
        return float(pre.close.iloc[-1])
    return float(first.open.iloc[0]) if len(first) else math.nan


def leg_state(bars: pd.DataFrame, stop_mult: float | None, now: pd.Timestamp) -> dict:
    """One leg from its minute bars of the day (START stamps) as known at `now`: entry, stop, exit, now.
    The entry minute counts once it is over; a stop counts as soon as it trades."""
    b = bars[(bars.hm >= FIRST) & (bars.hm < EXIT)]
    traded = b[(b.volume.fillna(0) > 0) & (b.close > 0) & (b.t + MIN <= now)]
    out = dict(NO_FILL)
    last = b[b.close > 0]
    if len(last):
        out["now"] = float(last.close.iloc[-1])
    if not len(traded) or traded.hm.iloc[0] > LAST_ENTRY:
        return out
    i0 = traded.index[0]
    out["entry"] = float(traded.close.iloc[0])
    out["entry_t"] = _hm(b.t[i0] + MIN)
    if stop_mult is not None:
        out["stop"] = out["entry"] * stop_mult
        for t, o, h in zip(b.t[b.index > i0], b.open[b.index > i0], b.high[b.index > i0]):
            fill = tr.stop_fill(out["stop"], o, h, False)
            if fill is not None:
                out.update(exit=fill, exit_t=_hm(t), how="stop")
                return out
    if _hm(now) >= EXIT and len(last):            # out at the last price before 15:25
        out.update(exit=float(last.close.iloc[-1]), exit_t=EXIT, how="close")
    return out


BACKTEST = ("trades_holdout", "net_holdout", "net_measured", "won_measured", "worst_measured", "net_double", "thin",
            "fyers_days", "fyers_net", "fyers_won")
Fetch = Callable[[str, str, str, float], "tuple[str, pd.DataFrame] | None"]


def idea(day: dt.date, underlying: str, m: pd.DataFrame, eod_rows: pd.DataFrame | None, eod_day: dt.date | None,
         pick: dict | None, hol: list, now: pd.Timestamp | None = None, fetch: Fetch | None = None) -> dict:
    """Today's idea for one index from the day's minute frame (live.load_minutes) and the last NSE file, as
    known at `now` (IST; the end of the minutes when not given). fetch(index, expiry, right, strike) ->
    (FYERS symbol, its minutes today: t, open, high, low, close, volume) serves a leg the feed does not
    carry. state: waiting (no open yet), planned (strikes known, sells at 09:16), open, done, none (the rule
    does not trade), no price, no data."""
    out = {"suggest": bool(pick and pick.get("suggest")), "state": "none", "legs": [], "lot": tf.LOT[underlying]}
    if not out["suggest"]:
        out["why"] = "no option-selling rule makes money at real fills"
        return out
    out.update(name=tr.NAMES[pick["structure"]], rule=pick["rule"], structure=pick["structure"], stop=pick["stop"],
               backtest={k: pick.get(k) for k in BACKTEST})
    if eod_rows is None or eod_day is None:
        out.update(state="no data", why="no NSE close of the last session to pick the strikes from")
        return out
    ev = evening(eod_rows, eod_day, day, underlying, hol)
    if ev is None:
        out.update(state="no data", why=f"no usable option chain in the NSE file of {eod_day}")
        return out
    out.update(expiry=ev["expiry"], iv=ev["iv"], eod_day=eod_day.isoformat())
    left = ev["sessions"] - 1                             # sessions left to expiry after today
    if left < pick.get("min_left", 0):
        out["why"] = "not on expiry day" if left == 0 else "not the day before expiry"
        return out
    d0 = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15)
    now = now if now is not None else (m.t.max() + MIN if len(m) else pd.Timestamp(day))
    now = min(now, pd.Timestamp(day) + pd.Timedelta(hours=23, minutes=59))   # a pass for a past day knows all of it
    so = index_open(m, underlying, day, now)
    if not math.isfinite(so):
        out.update(state="waiting", why="strikes are picked at the open")
        return out
    out["spot_open"] = so
    rv = math.nan                       # the *_ivrv rules need the HAR forecast; no pick uses it
    lg = tr.legs(pick["structure"], so, ev["strikes"], ev["mv"], ev["call_oi"], ev["put_oi"], math.nan, ev["iv"], rv)
    if lg is None:
        out.update(state="none", why="the rule does not trade today")
        return out
    chain = m[(m.underlying == underlying) & (m.expiry.str[:10] == ev["expiry"]) & m.kind.isin(["call", "put"])]
    stop_mult = tr.STOPS[pick["stop"]]
    gross = costs = 0.0
    missing = []
    for right, k in lg:
        g = chain[(chain.kind == ("call" if right == "CE" else "put")) & (chain.strike == k)]
        leg = {"right": right, "strike": k, "sym": str(g.fyers.iloc[0]) if len(g) else None, "feed": bool(len(g))}
        if not len(g):                                    # not one of the feed's strikes
            got = fetch(underlying, ev["expiry"], right, k) if fetch is not None and now >= d0 + MIN else None
            if got is not None:
                leg["sym"], g = got
            else:
                missing.append(f"{k:g} {right}")
        g = g[g.t >= d0].sort_values("t").reset_index(drop=True)
        leg.update(leg_state(g.assign(hm=g.t.dt.strftime("%H:%M")), stop_mult, now) if len(g) else NO_FILL)
        out["legs"].append(leg)
        en, px = leg["entry"], leg["exit"] if leg["exit"] is not None else leg["now"]
        if math.isfinite(en) and math.isfinite(px):
            gross += (en - px) * tf.LOT[underlying]
            costs += tf.charges(en, px, tf.LOT[underlying], False) * tf.LOT[underlying]
    if now < d0 + MIN:
        out.update(state="planned", why="sells at the 09:16 price")
    elif missing:
        out.update(state="no price", why=f"no FYERS price for {' and '.join(missing)}")
    elif not all(math.isfinite(x["entry"]) for x in out["legs"]):
        late = now >= d0 + 6 * MIN
        out.update(state="none" if late else "planned",
                   why="a leg had no trade by 09:20" if late else "a leg has not traded yet")
    else:
        out["state"] = "done" if all(x["exit"] is not None for x in out["legs"]) else "open"
        out.update(gross=gross, costs=costs, net=gross - costs)
    return out


def read_log(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def log_done(path: Path, day: dt.date, underlying: str, x: dict, made: str) -> None:
    """The day's finished idea -> one row per (day, index); a rerun replaces its row."""
    if x.get("state") != "done":
        return
    rows = [r for r in read_log(path) if (r["day"], r["symbol"]) != (day.isoformat(), underlying)]
    rows.append({"day": day.isoformat(), "symbol": underlying, "rule": x["rule"], "expiry": x["expiry"],
                 "legs": " + ".join(f"{g['strike']:g} {g['right']}" for g in x["legs"]),
                 "entry": " + ".join(f"{g['entry']:g}" for g in x["legs"]),
                 "exit": " + ".join(f"{g['exit']:.2f}" for g in x["legs"]),
                 "how": " + ".join(f"{g['how']} {g['exit_t']}" for g in x["legs"]), "gross": f"{x['gross']:.2f}",
                 "costs": f"{x['costs']:.2f}", "net": f"{x['net']:.2f}", "spot_open": f"{x['spot_open']:.2f}",
                 "iv": f"{x['iv']:.4f}", "eod_day": x["eod_day"], "made": made})
    rows.sort(key=lambda r: (r["day"], r["symbol"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    tmp.replace(path)


def record(path: Path, underlying: str, day: dt.date, rule: str | None = None) -> dict:
    """The forward record of the rule before `day`: finished ideas, total net, days won."""
    r = [x for x in read_log(path) if x["symbol"] == underlying and x["day"] < day.isoformat() and rule in (None, x["rule"])]
    nets = [float(x["net"]) for x in r]
    return {"days": len(nets), "net": sum(nets), "won": sum(n > 0 for n in nets),
            "since": min((x["day"] for x in r), default=None)}
