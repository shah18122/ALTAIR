"""research/oi/uses.py -- what the open interest is used for, each unit counted once: short straddles, short
strangles, hedges with futures, and naked positions, opened today or carried from earlier days.

The exchange publishes how many contracts are open, never who holds them or why, and on the recorded days no
straddle seller, spread or hedger can be told from the trades (RESULTS_USES.md). So this is a definition, not a
detection: OI that rose in the same 15 minutes counts as one position, whoever opened it.

  straddles  a call and a put of one strike, within a step of the ATM
  strangles  what is left: calls at or above the ATM with puts at or below it
  hedged     what is left of that against the future's new OI, in delta units
  naked      what rose alone: calls, puts, the future. A spread (one call sold, another bought), a hedge of
             shares and legs opened further apart all look like this.

Straddles, strangles and hedges are therefore the most they can be, naked the least.

  today      opened today and still open. OI that falls closes the day's own new OI first (every earlier
             minute's in proportion), then older OI.
  carried    the split at the last close, each contract's pieces closing in proportion; when one leg of a pair
             closes, the other leg is naked. roll_day() builds it a session at a time from FYERS's minute OI.
  older      OI from before that history: not split.

The future is the one that expires with the options or next after them. Every open option has one seller: a row's
profit or loss is its sellers', at their average price, with the future's side of a hedge added.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

WINDOW = 15                          # minutes: what counts as opened together
MINUTES = 375                        # 09:15 .. 15:29
STRADDLE, STRANGLE, HEDGE, NAKED, OLDER = range(5)
ROWS = [("Short straddles", STRADDLE, "CP"), ("Short strangles", STRANGLE, "CP"), ("Hedged with futures", HEDGE, "CPF"),
        ("Naked calls", NAKED, "C"), ("Naked puts", NAKED, "P"), ("Naked futures", NAKED, "F"), ("Older, not split", OLDER, "CPF")]
FUT = "F"                            # a contract's key: "C25400", "P25400" or "F"
State = dict[str, list[float]]       # key -> units per use at a close (all of them: 0 = known to be 0)


def key(right: str, strike: float) -> str:
    return f"{right[0]}{strike:g}"


@dataclass
class Session:
    """One expiry's day: a row per minute, a column per contract, no gaps."""
    keys: list[str]
    prev: np.ndarray                 # OI at the last close
    oi: np.ndarray                   # at each minute's end
    px: np.ndarray                   # the minute's price (0 = unknown)
    spot: np.ndarray                 # the index at each minute's end
    spot_open: float


@dataclass
class Split:
    """Units per use (rows STRADDLE..OLDER) and contract; what today's were sold for, in rupees."""
    today: np.ndarray
    carried: np.ndarray
    sold_for: np.ndarray


def open_lots(prev: np.ndarray, oi: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(units opened in each minute that are still open at the end, units from before the day still open)."""
    d = np.diff(np.vstack([prev, oi]), axis=0)
    add, fall = np.clip(d, 0, None), np.clip(-d, 0, None)
    keep = np.ones((len(d) + 1, d.shape[1]))   # row i + 1: the share of the lots before minute i that it leaves open
    fresh, before = np.zeros(d.shape[1]), prev.astype(float)
    for i in range(len(d)):
        t = np.minimum(fall[i], fresh)
        keep[i + 1] = 1 - np.divide(t, fresh, out=np.zeros_like(t), where=fresh > 0)
        fresh = fresh + add[i] - t
        before = before - (fall[i] - t)
    after = np.cumprod(np.vstack([keep[2:], np.ones(d.shape[1])])[::-1], axis=0)[::-1] if len(d) else keep[1:]
    return add * after, np.maximum(before, 0)


def deltas(strikes: np.ndarray, spot: float, straddle: float) -> tuple[np.ndarray, np.ndarray]:
    """|delta| of the calls and the puts; the ATM straddle's price gives the vol (0.8 x spot x vol x sqrt(time))."""
    w = max(straddle / (0.8 * spot), 1e-4) if straddle > 0 else 0.01
    c = np.array([0.5 * (1 + math.erf((math.log(spot / k) / w + w / 2) / math.sqrt(2))) for k in strikes])
    return c, 1 - c


class Strikes:
    """The strikes of a session's contracts, and each one's call and put column (-1 where there is none)."""

    def __init__(self, keys: list[str]):
        col = {k: i for i, k in enumerate(keys)}
        self.k = np.array(sorted({float(x[1:]) for x in keys if x != FUT}))
        self.step = float(np.diff(self.k).min()) if len(self.k) > 1 else math.nan
        self.c, self.p = (np.array([col.get(key(r, k), -1) for k in self.k], dtype=int) for r in "CP")
        self.f = col.get(FUT, -1)

    @staticmethod
    def take(x: np.ndarray, at: np.ndarray) -> np.ndarray:
        return np.where(at >= 0, x[at], 0.0)

    @staticmethod
    def put(row: np.ndarray, at: np.ndarray, x: np.ndarray) -> None:
        row[at[at >= 0]] += x[at >= 0]

    def atm(self, spot: float) -> float:
        return round(spot / self.step) * self.step

    def deltas(self, spot: float, px: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        at = int(np.argmin(np.abs(self.k - self.atm(spot))))
        c, p = self.take(px, self.c)[at], self.take(px, self.p)[at]
        return deltas(self.k, spot, c + p if c > 0 and p > 0 else 0.0)


def split_today(s: Session, window: int = WINDOW) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(units opened today per use and contract, what they were sold for, units from before still open)."""
    lots, before = open_lots(s.prev, s.oi)
    units, value = np.zeros((5, len(s.keys))), np.zeros((5, len(s.keys)))
    x = Strikes(s.keys)
    for a in range(0, len(lots), window):
        w = lots[a:a + window]
        got = w.sum(axis=0)
        use = np.zeros_like(units)
        match(x, got, s.spot_open if a == 0 else s.spot[a - 1], s.px[a], use)
        units += use
        value += use * np.divide((w * s.px[a:a + window]).sum(axis=0), got, out=np.zeros_like(got), where=got > 0)
    return units, value, before


def match(x: Strikes, got: np.ndarray, spot: float, px: np.ndarray, use: np.ndarray) -> None:
    """One window: the units `got` opened in it with the index at `spot`, into `use` by what they are used for."""
    if not (np.isfinite(spot) and np.isfinite(x.step)):
        use[NAKED] = got                             # no ATM to match around
        return
    atm = x.atm(spot)
    c, p = x.take(got, x.c), x.take(got, x.p)
    both = np.where(np.abs(x.k - atm) <= 1.01 * x.step, np.minimum(c, p), 0.0)
    oc, op = np.where(x.k >= atm, c - both, 0.0), np.where(x.k <= atm, p - both, 0.0)
    m = min(oc.sum(), op.sum())
    oc, op = (oc * (m / oc.sum()), op * (m / op.sum())) if m > 0 else (oc * 0, op * 0)
    c, p, share = c - both - oc, p - both - op, 0.0
    if x.f >= 0 and got[x.f] > 0:
        dc, dp = x.deltas(spot, px)
        rest = float((c * dc + p * dp).sum())
        h = min(got[x.f], rest)
        share = h / rest if rest > 0 else 0.0
        use[HEDGE, x.f], use[NAKED, x.f] = h, got[x.f] - h
    for kind, calls, puts in ((STRADDLE, both, both), (STRANGLE, oc, op), (HEDGE, c * share, p * share),
                              (NAKED, c * (1 - share), p * (1 - share))):
        x.put(use[kind], x.c, calls)
        x.put(use[kind], x.p, puts)


def carry(state: State, keys: list[str], before: np.ndarray) -> np.ndarray:
    """The last close's split as it stands now, with `before` of each contract's units still open. (`state` is from
    15:29; the exchange's closing OI is up to a tenth lower, so it need not add up to it.)"""
    was = np.array([state.get(k, [0.0] * 5) for k in keys], dtype=float).T
    tot = was.sum(axis=0)
    u = was * np.divide(before, tot, out=np.zeros_like(tot), where=tot > 0)
    u[OLDER] += np.where(tot > 0, 0.0, before)
    x = Strikes(keys)
    calls, puts = x.c[x.c >= 0], x.p[x.p >= 0]

    def even(kind: int, one, other, a: float, b: float) -> None:
        """Two sides opened against each other, `a` and `b` of them left: what one has more is naked."""
        for at, left in ((one, a), (other, b)):
            if left > 0:
                gone = u[kind, at] * (1 - min(a, b) / left)
                u[kind, at] -= gone
                u[NAKED, at] += gone

    for i, j in zip(x.c, x.p):
        if i >= 0 and j >= 0:
            even(STRADDLE, [i], [j], u[STRADDLE, i], u[STRADDLE, j])
    even(STRANGLE, calls, puts, u[STRANGLE, calls].sum(), u[STRANGLE, puts].sum())
    opts = np.concatenate([calls, puts])
    if x.f >= 0 and was[HEDGE, x.f] > 0 and was[HEDGE, opts].sum() > 0:      # shares: options against delta units
        even(HEDGE, opts, [x.f], u[HEDGE, opts].sum() / was[HEDGE, opts].sum(), u[HEDGE, x.f] / was[HEDGE, x.f])
    return u


def split(s: Session, state: State) -> Split:
    today, sold_for, before = split_today(s)
    return Split(today, carry(state, s.keys, before), sold_for)


def rows(s: Session, x: Split, entry: np.ndarray, now: np.ndarray, spot: float, fut_entry: tuple[float, float]) -> list[dict]:
    """The table: units today and carried, the sellers' profit or loss, and rupees per point of each contract.
    `entry` is the average price of the OI from before today (the future's longs' and shorts' in `fut_entry`),
    `now` the live price; NaN = unknown, no profit or loss."""
    z, out = Strikes(s.keys), []
    p = np.where(np.isfinite(now), now, 0.0)
    was = np.where(np.isfinite(entry), entry, p)
    for name, use, sides in ROWS:
        on = np.array([k[0] in sides for k in s.keys])
        t, c = x.today[use] * on, x.carried[use] * on
        opt = on & (p > 0) & np.array([k != FUT for k in s.keys])
        points = np.where(opt, -(t + c), 0.0)
        pnl = float(np.where(opt, x.sold_for[use] - t * p + c * (was - p), 0.0).sum())
        if use == HEDGE and z.f >= 0 and p[z.f] > 0 and np.isfinite(z.step) and np.isfinite(spot):
            dc, dp = z.deltas(spot, p)       # calls sold are held against futures bought, puts against futures sold
            lc, lp = float((z.take(t + c, z.c) * dc).sum()), float((z.take(t + c, z.p) * dp).sum())
            long = lc / (lc + lp) if lc + lp > 0 else 0.5
            at, (e_long, e_short) = p[z.f], (e if np.isfinite(e) else p[z.f] for e in fut_entry)
            points[z.f] = (2 * long - 1) * (t[z.f] + c[z.f])
            pnl += (2 * long - 1) * (t[z.f] * at - x.sold_for[use, z.f])
            pnl += c[z.f] * (long * (at - e_long) + (1 - long) * (e_short - at))
        out.append({"name": name, "today": float(t.sum()), "carried": float(c.sum()),
                    "mtm": pnl if use != OLDER and sides != FUT else None,
                    "points": {k: float(v) for k, v in zip(s.keys, points) if v}})
    return out


# ---- the live day ----------------------------------------------------------------------------------------

@dataclass
class Far:
    """A strike the feed does not carry, from FYERS's option chain: OI and price at some of the day's minutes."""
    prev_oi: float
    prev_close: float
    at: list[int]                    # minutes since 09:15, rising
    oi: list[float]
    px: list[float]


def view(ld, underlying: str, state: State | None, far: dict[str, Far] | None = None) -> dict | None:
    """The page's table for a live.LiveDay's nearest expiry: `state` is the split at the last close (None: not
    known, all of it older), `far` the strikes beyond the feed. A strike in neither stays at its last close."""
    opts, futs, exp = ld.contracts(underlying)
    fut = next((f for f in futs if exp and f.expiry >= exp), None)
    if not opts:
        return None
    start = pd.Timestamp(ld.day) + pd.Timedelta(hours=9, minutes=15)
    n = int((ld.now - start) / pd.Timedelta(minutes=1)) + 1
    grid = start + pd.to_timedelta(np.arange(n), unit="min")
    if n < 1:
        return None
    live = {key(c.right, c.strike): c for c in opts} | ({FUT: fut} if fut is not None else {})
    book = ld.book.book if ld.book is not None else {}
    far = {k: f for k, f in (far or {}).items() if k not in live}
    keys = list(live) + list(far) + [k for k in (state or {}) if k not in live and k not in far and k != FUT]
    oi, px = np.full((n, len(keys)), np.nan), np.full((n, len(keys)), np.nan)
    prev, last, entry, now = (np.full(len(keys), np.nan) for _ in range(4))
    for i, k in enumerate(keys):
        if k in live:
            c = live[k]
            at = np.searchsorted(grid.values, c.s["t"])
            oi[at, i], px[at, i] = c.s["oi"], c.s["px"]
            prev[i], last[i], now[i] = c.prev_oi, c.prev_close, c.last
        elif k in far:
            f = far[k]
            ok = np.array(f.at) < n
            oi[np.array(f.at)[ok], i], px[np.array(f.at)[ok], i] = np.array(f.oi)[ok], np.array(f.px)[ok]
            prev[i], last[i], now[i] = f.prev_oi, f.prev_close, f.px[-1] if f.px else np.nan
        else:
            prev[i] = sum(state[k])
        was = book.get((underlying, exp, float(k[1:] or 0), k[0] + "E"))
        entry[i] = was.avg if was is not None and was.avg > 0 else last[i]
    prev = np.where(np.isfinite(prev), prev, first_known(oi))
    s = Session(keys, prev, forward_fill(oi, prev), forward_fill(px, np.where(np.isfinite(last), last, 0.0)),
                np.array([ld.spot_at(underlying, t + pd.Timedelta(minutes=1)) for t in grid]), ld.spot_at(underlying, start))
    x = split(s, state or {})
    was = book.get((underlying, fut.expiry, 0.0, "XX")) if fut is not None else None
    fut_entry = (was.long_avg, was.short_avg) if was is not None and was.long_avg > 0 and was.short_avg > 0 else \
        (fut.prev_close, fut.prev_close) if fut is not None else (np.nan, np.nan)
    table = rows(s, x, entry, now, ld.spot_now(underlying), fut_entry)
    for r in table:                  # the feed's contracts, for the ticks between passes
        r["d"] = {live[k].sym: [v, 0.0] for k, v in r.pop("points").items() if k in live}
    return {"expiry": exp, "strikes": len(opts) + len(far), "far": len(far),
            "today": float(x.today.sum()), "carried": float(x.carried.sum()), "rows": table}


# ---- FYERS's saved minutes -> the split at each close ----------------------------------------------------

def forward_fill(a: np.ndarray, first: np.ndarray) -> np.ndarray:
    """Each column's gaps take the value before them, `first` before the first one."""
    x = np.vstack([first, a])
    at = np.where(np.isfinite(x), np.arange(len(x))[:, None], 0)
    return x[np.maximum.accumulate(at, axis=0), np.arange(x.shape[1])][1:]


def first_known(a: np.ndarray) -> np.ndarray:
    """Each column's first value, 0 where it has none."""
    ok = np.isfinite(a)
    return np.where(ok.any(axis=0), a[ok.argmax(axis=0), np.arange(a.shape[1])], 0.0)


def read_day(folder: Path, underlying: str) -> tuple[pd.DataFrame, pd.DataFrame] | None:
    """(contracts, one-minute bars) of a saved chain day (app/fyers_chain.hpp), None where it has no OI."""
    f = [next((p for p in (folder / f"{underlying}{part}.csv", folder / f"{underlying}{part}.csv.gz") if p.is_file()), None)
         for part in ("", "_1m")]
    if None in f or "oi" not in pd.read_csv(f[1], nrows=0).columns:
        return None
    b = pd.read_csv(f[1], usecols=["ticker", "time", "high", "low", "close", "oi"])
    hm = b.time.str.slice(11, 16)
    b["minute"] = hm.str.slice(0, 2).astype(int) * 60 + hm.str.slice(3, 5).astype(int) - (9 * 60 + 15)
    b["px"] = (b.high + b.low + b.close) / 3
    return pd.read_csv(f[0]), b[(b.minute >= 0) & (b.minute < MINUTES)]


def minute_tables(contracts: pd.DataFrame, bars: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, np.ndarray]:
    """A saved day's OI and price, a row per minute and a column per ticker, and the index."""
    oi, px = (bars.pivot_table(index="minute", columns="ticker", values=v, aggfunc="last").reindex(range(MINUTES)) for v in ("oi", "px"))
    spot = bars[bars.ticker.isin(contracts.ticker[contracts.kind == "SPOT"])].drop_duplicates("minute").set_index("minute").close
    return oi, px, spot.reindex(range(MINUTES)).ffill().bfill().values.astype(float)


def day_session(contracts: pd.DataFrame, tables: tuple, expiry: str, state: State) -> Session:
    """One expiry's saved day; a contract that `state` does not hold starts from its first OI of the day."""
    oi, px, spot = tables
    g = contracts[contracts.kind.isin(["CE", "PE"]) & (contracts.expiry == expiry)]
    cols = dict(zip((key(r, float(k)) for r, k in zip(g.kind, g.strike)), g.ticker))
    cols |= {FUT: t for t in contracts[(contracts.kind == "FUT") & (contracts.expiry >= expiry)].sort_values("expiry").ticker.head(1)}
    keys = list(cols)
    o, p = (x.reindex(columns=list(cols.values())).values.astype(float) for x in (oi, px))
    prev = np.where([k in state for k in keys], [sum(state.get(k, ())) for k in keys], first_known(o))
    return Session(keys, prev, forward_fill(o, prev), forward_fill(p, np.zeros(len(keys))), spot, spot[0])


def roll_day(books: dict[str, State], day: dt.date, contracts: pd.DataFrame, bars: pd.DataFrame) -> None:
    """One session further: `books` holds each open expiry's split at the close before, then at this one."""
    d = day.isoformat()
    tables = minute_tables(contracts, bars)
    for e in [e for e in books if e <= d]:
        del books[e]                                # expired at the last close
    for e in sorted(contracts.expiry[contracts.kind.isin(["CE", "PE"]) & (contracts.expiry > d)].unique()):
        state = books.setdefault(e, {})
        s = day_session(contracts, tables, e, state)
        x = split(s, state)
        state.update({k: [float(v) for v in u] for k, u in zip(s.keys, (x.today + x.carried).T)})
