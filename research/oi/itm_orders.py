"""research/oi/itm_orders.py -- a big new position in an in-the-money option (HYPOTHESES_ITM.md): the event and the paper
sale after it, one definition for the study (study_itm.py) and for OI Live (ops/linux/oi_live.py).

An event: the OI of a call at least one strike in the money, or of a put likewise, grows by LOTS within three minutes.
Later ones of the same side within half an hour are the same event. A call event says up, a put event down, and it counts
as a call on the index only when more was bought at the ask than sold at the bid (RESULTS_ITM.md: without that, nothing).
The sale: one lot of the at-the-money option of the other side for HOLD minutes. Paper: this places nothing.
"""
from __future__ import annotations

import csv
import datetime as dt
import math
from pathlib import Path

import numpy as np
import pandas as pd

import live
import timeframes as tf

LOTS = {"NIFTY": 15000, "BANKNIFTY": 700}     # new lots in WINDOW minutes; both come about 1.6 times a day
STEP = {"NIFTY": 50.0, "BANKNIFTY": 100.0}    # one strike
WINDOW, SAME = 3, 30                          # minutes
SESSION = 375                                 # minutes 09:15 .. 15:29, numbered from 0
CLOSE = 369                                   # the minute that ends at 15:25
HOLD = 30                                     # minutes: the horizon that held
STALE = 5                                     # minutes: an option without a trade for longer has no price
SAYS = {"call": 1, "put": -1}
RIGHT = {"call": "CE", "put": "PE"}
EVENTS = Path(__file__).resolve().parent / "results" / "itm_events.csv"
COLS = ["day", "symbol", "t", "option", "new", "before", "bought", "sold", "follow", "made", "spot", "move30", "right", "move60",
        "move1525", "sale", "entry", "exit", "how", "net"]


def minute_of(t: pd.Series) -> pd.Series:
    """The minute's number in the session (bar START times)."""
    return t.dt.hour * 60 + t.dt.minute - 555


def clock(n: int) -> str:
    """When minute n ends, HH:MM."""
    return f"{(556 + n) // 60:02d}:{(556 + n) % 60:02d}"


def grid(opt: pd.DataFrame, col: str, fill: bool) -> pd.DataFrame:
    """Session minutes x contract. fill: carry the last value on (OI, prices); else 0 where nothing traded."""
    g = opt.pivot_table(index="n", columns="fyers", values=col, aggfunc="last").reindex(range(SESSION))
    return g.ffill() if fill else g.fillna(0.0)


def events(opt: pd.DataFrame, spot: pd.Series, underlying: str, lot: int, window: int = WINDOW, lots: float | None = None) -> list[dict]:
    """opt: one index's options of one expiry and day, a row a minute (n, fyers, kind, strike, volume, oi and, where the trade
    side is known, bought and sold), quantities in units. spot: the index's close by minute number.
    Every event in time order; `n` is the minute at whose end it is known. Sizes in lots."""
    opt = opt[(opt.n >= 0) & (opt.n < SESSION)]
    if not len(opt):
        return []
    lots = LOTS[underlying] if lots is None else lots
    oi = grid(opt, "oi", True)
    meta = opt.drop_duplicates("fyers").set_index("fyers")[["kind", "strike"]].reindex(oi.columns)
    new = (oi - oi.shift(window)) / lot
    sums = {c: grid(opt, c, False).rolling(window, min_periods=1).sum() / lot for c in ("volume", "bought", "sold") if c in opt}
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
        for n in np.flatnonzero((np.nan_to_num(big, nan=-1.0) >= lots).any(axis=1)):
            if n - last <= SAME:
                continue
            last = int(n)
            j = int(np.nanargmax(big[n]))
            c = cols[j]
            e = {"n": last, "kind": kind, "says": sign, "strike": float(k[j]), "fyers": c, "spot": float(s[n]), "new": float(big[n, j]),
                 "before": float(oi[c].iloc[n - window]) / lot}
            out.append(e | {x: float(g[c].iloc[n]) for x, g in sums.items()})
    return sorted(out, key=lambda e: (e["n"], e["kind"]))


class Day:
    """One index and session, options of one expiry: the index and the option prices by minute, and the events."""

    def __init__(self, underlying: str, opt: pd.DataFrame, spot: pd.Series):
        opt = opt[(opt.n >= 0) & (opt.n < SESSION)]
        self.s = underlying
        self.spot = spot.reindex(range(SESSION)).ffill().to_numpy(float)
        self.events = events(opt, spot, underlying, tf.LOT[underlying])
        self.close, self.high = grid(opt, "close", True), grid(opt, "high", False)
        traded = grid(opt[opt.volume > 0].assign(at=lambda x: x.n), "at", True)
        self.age = pd.DataFrame(np.arange(SESSION)[:, None] - traded.to_numpy(float), columns=traded.columns)
        self.meta = opt.drop_duplicates("fyers").set_index("fyers")[["kind", "strike"]]

    def move(self, n: int, h: int) -> float:
        """The index's move in % from the close of minute n over h minutes, to 15:25 at the latest."""
        return 100 * (self.spot[min(n + h, CLOSE)] / self.spot[n] - 1) if n < CLOSE else math.nan

    def atm(self, n: int, kind: str) -> str | None:
        """The `kind` whose strike is nearest the index at the close of minute n."""
        k = self.meta[self.meta.kind == kind]
        return (k.strike - self.spot[n]).abs().idxmin() if len(k) and math.isfinite(self.spot[n]) else None

    def sale(self, n: int, h: int, kind: str, now: int = SESSION) -> dict | None:
        """One lot of the at-the-money `kind` sold at the close of minute n, bought back h minutes later, at 15:25 or at twice its
        price; all charges and 0.25 % slippage a side. now: the last whole minute there is; before the way out the price then.
        None without a price."""
        c = self.atm(n, kind) if n < CLOSE and n <= now else None
        if c is None or c not in self.age or not self.age[c].iloc[n] <= STALE:
            return None
        px, end = self.close[c], min(n + h, CLOSE)
        o, at, how = float(px.iloc[n]), min(end, now), "time" if now >= end else None
        x = float(px.iloc[at])
        hit = np.flatnonzero(self.high[c].iloc[n + 1:at + 1].to_numpy(float) >= 2 * o)
        if len(hit):                                     # seen at that minute's end: its close, and never better than the stop
            at, how = n + 1 + int(hit[0]), "stop"
            x = max(2 * o, float(px.iloc[at]))
        lot = tf.LOT[self.s]
        return {"strike": float(self.meta.strike[c]), "right": RIGHT[kind], "entry": o, "entry_t": clock(n), "px": x,
                "exit_t": clock(at) if how else None, "how": how, "net": (o - x - tf.charges(o, x, lot, False)) * lot}


# ---- OI Live -----------------------------------------------------------------------------------------

def today(day: dt.date, underlying: str, m: pd.DataFrame, now: pd.Timestamp | None) -> list[dict]:
    """The session's events so far, oldest first, from live.load_minutes' rows. now: when the tape was read (its running minute is
    left out); None = the day is whole."""
    opened = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=15)
    last = SESSION - 1 if now is None else min(int((now - opened) // live.MIN) - 1, SESSION - 1)
    x = m[(m.t >= opened) & (m.t <= opened + last * live.MIN)]
    x = x.assign(n=minute_of(x.t))
    o = x[(x.underlying == underlying) & x.kind.isin(list(SAYS))]
    o = o[o.expiry == o.expiry.min()]
    spot = x[x.fyers == live.INDEX_OF[underlying]].drop_duplicates("n", keep="last").set_index("n").close
    if not len(o) or not len(spot):
        return []
    d, out = Day(underlying, o, spot), []
    for e in (e for e in d.events if e["n"] <= last):                   # later minutes only carry the last ones on
        n, other = e["n"] + 1, "put" if e["says"] > 0 else "call"       # the study starts at the close of the minute after
        end = min(n + HOLD, CLOSE)
        over = {h: d.move(n, h) if last >= min(n + h, CLOSE) else math.nan for h in (30, 60, SESSION)}
        c = d.atm(min(n, last), other)
        out.append({"t": clock(e["n"]), "strike": e["strike"], "right": RIGHT[e["kind"]], "says": e["says"], "new": e["new"], "before": e["before"],
                    "bought": e.get("bought"), "sold": e.get("sold"), "follow": e.get("bought", 0.0) > e.get("sold", 0.0),
                    "spot": d.spot[min(n, last)], "pts": d.spot[min(end, last)] - d.spot[n] if n < min(last, CLOSE) else None,
                    "done": last >= end, "out_t": clock(end), "move30": over[30], "move60": over[60], "move1525": over[SESSION],
                    "other": None if c is None else f"{d.meta.strike[c]:g} {RIGHT[other]}", "sale": d.sale(n, HOLD, other, last)})
    return out


def tested(path: Path = EVENTS) -> dict[str, dict]:
    """{index: the study's cases like those OI Live alerts on: how many, how many went that way in HOLD minutes, the sales' net}."""
    t = pd.read_csv(path)
    return {u: {"n": len(g), "right": int((g["move 30 min"] > 0).sum()), "net": float(g["sale 30 min"].sum())}
            for u, g in t[t.is_bought].groupby("index")}


def read_log(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def log_orders(path: Path, day: dt.date, underlying: str, orders: list[dict], made: str) -> list[dict]:
    """Every event is written down when it is first seen (`made`), its outcome once it is there. Returns the whole log."""
    num = lambda v, f: format(v, f) if v is not None and math.isfinite(v) else ""  # noqa: E731
    rows = {(r["day"], r["symbol"], r["t"], r["option"][-2:]): r for r in read_log(path)}
    before = [dict(r) for r in rows.values()]
    for e in orders:
        k = (day.isoformat(), underlying, e["t"], e["right"])
        s = e["sale"] or {}
        out = bool(s.get("how"))
        rows[k] = {"day": k[0], "symbol": underlying, "t": e["t"], "option": f"{e['strike']:g} {e['right']}", "new": num(e["new"], ".0f"),
                   "before": num(e["before"], ".0f"), "bought": num(e["bought"], ".0f"), "sold": num(e["sold"], ".0f"), "follow": str(int(e["follow"])),
                   "made": rows[k]["made"] if k in rows else made, "spot": num(e["spot"], ".2f"), "move30": num(e["move30"], ".4f"),
                   "right": str(int(e["says"] * e["move30"] > 0)) if math.isfinite(e["move30"]) else "", "move60": num(e["move60"], ".4f"),
                   "move1525": num(e["move1525"], ".4f"), "sale": f"{s['strike']:g} {s['right']}" if s else "", "entry": num(s.get("entry"), ".2f"),
                   "exit": num(s["px"], ".2f") if out else "", "how": f"{s['how']} {s['exit_t']}" if out else "", "net": num(s["net"], ".2f") if out else ""}
    new = sorted(rows.values(), key=lambda r: (r["day"], r["symbol"], r["t"], r["option"]))
    if new != before:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
            w.writeheader()
            w.writerows(new)
        tmp.replace(path)
    return new


def record(rows: list[dict], underlying: str) -> dict:
    """The live log's cases with more bought than sold whose HOLD minutes are over."""
    r = [x for x in rows if x["symbol"] == underlying and x["follow"] == "1" and x["right"] != ""]
    return {"n": len(r), "right": sum(x["right"] == "1" for x in r), "net": sum(float(x["net"] or 0) for x in r)}


def said(e: dict) -> str:
    """One event in the tab's market lines."""
    head = f"{e['t']} {e['strike']:g} {e['right']} +{e['new']:,.0f} lots"
    if not e["follow"]:
        return f"{head}, {'mostly sold' if e['sold'] else 'side unknown'}: no call"
    t = f"{head}, mostly bought: {'up' if e['says'] > 0 else 'down'}"
    if e["pts"] is not None:
        t += f", index {e['pts']:+,.0f} {'in 30 min' if e['done'] else 'since'}"
    return t + (f", paper {rupees(e['sale']['net'])}" if e["sale"] and e["pts"] is not None else "")


def rupees(x: float) -> str:
    return f"{'-' if x < 0 else '+'}\u20b9{abs(x):,.0f}"


def alert(day: dt.date, underlying: str, e: dict, proof: dict | None, log: dict) -> dict:
    """The box on every page while the event's half hour runs: what came, what the index did since, how often that was right."""
    title = f"{underlying}: big buying in {e['strike']:g} {e['right']}, +{e['new']:,.0f} lots in {WINDOW} min at {e['t']}"
    if e["pts"] is not None:
        title += f" \u00b7 index {e['pts']:+,.0f} since"
    t = []
    if proof:
        t.append(f"{proof['right']} of {proof['n']} like it went {'up' if e['says'] > 0 else 'down'} in {HOLD} min"
                 + (f" (live {log['right']} of {log['n']})" if log["n"] else ""))
    s = e["sale"]
    if s is None and e["pts"] is None and e["other"]:                    # its price is this minute's close
        t.append(f"paper: sell the {e['other']} now, out {e['out_t']}")
    elif s is not None:
        t.append(f"paper: {s['strike']:g} {s['right']} sold {s['entry']:,.0f}, {'stopped' if s['how'] else 'now'} {s['px']:,.0f} ({rupees(s['net'])})"
                 + ("" if s["how"] else f", out {e['out_t']}"))
    return {"id": f"{day} {underlying} {e['t']} {e['right']}", "says": e["says"], "title": title, "text": " \u00b7 ".join(t),
            "until": f"{day}T{e['out_t']}:00+05:30"}
