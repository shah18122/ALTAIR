"""research/oi/live.py -- live OI positioning: who is building what right now, marked to market.

Input: the day's 1-minute bars and chain IV that `altair_store decode` makes from the recorder's
tape (bars_1m.csv, chain_iv_1m.csv) and, optionally, yesterday's book (positioning.TrappedBook
built from the NSE end-of-day files). ops/linux/oi_live.py runs it every minute in market hours
and writes data/live/oi_monitor/live.json for the desktop's "OI live" tab.

OI is anonymous: every contract has one buyer and one writer and nobody says who opened it. Every
group below is INFERRED from how OI, price, IV and volume moved, minute by minute:

  writers / buyers   options: new OI in a minute the option's IV fell = writers selling (they
                     took a lower price), IV rose = buyers paying up; IV flat or unknown: the
                     option's price move decides; still flat: "unclassified". Futures: new OI
                     on an up minute = new longs, on a down minute = new shorts.
  exits              OI that falls in an IV-up (price-up) minute = writers buying back
                     (covering), IV-down = buyers selling (unwinding): taken from that side's
                     book first, today's before older; each unit closed books its profit or
                     loss against the group's average entry (realized).
  fresh / squared    volume splits exactly into units opened and units closed: fresh =
                     (volume + OI change) / 2, squared = (volume - OI change) / 2 (every traded
                     unit has a buyer and a seller, each opening or closing), per strike, per
                     segment and minute. Most of it opens and closes the same day, so the
                     groups' books follow the net change; which side opened is not in the
                     volume.
  before today       OI open at yesterday's close, at the writers' average entry that
                     positioning.TrappedBook keeps from the NSE files (else yesterday's close).
  straddle sellers   both legs of one strike within a step of ATM gain OI in the same 15
                     minutes while the legs' IV falls (rises: straddle buyers; IV unknown: the
                     pair's premium decides). Both legs losing OI: sellers covering when IV
                     rises, buyers leaving when it falls, then the other side. Sellers leaving
                     one strike and adding at another in the same 15 minutes: a roll (25,600 ->
                     25,650 after spot moved up).
  strangle sellers   the same for an OTM call and the OTM put the same steps from ATM (1-5).
  hedgers            in the same 15 minutes, in delta units: futures longs added while the OTM
                     puts were net bought (buyers' new OI above writers': protected longs),
                     futures shorts while OTM calls were net bought (protected shorts), futures
                     longs while OTM calls were net written (covered calls). Each future once.
  intraday traders   volume that did not change OI: 1 - |OI change| / volume, today and over
                     the last 15 minutes.
  trapped            every group whose mark to market is below zero at the live price.

Mark to market is in rupees: units x (live - entry) for buyers and longs, (entry - live) for
writers and shorts. Options are marked at the mid of their last quote (else the last trade).
Groups overlap (a straddle seller is also a call writer and a put writer).

The direction forecast is the rule pre-registered in research/oi/HYPOTHESES_LIVE.md, nothing
else; research/oi/study_live.py tests it on the recorded sessions.
"""
from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

import positioning as pz

INDEX_OF = {"NIFTY": "NSE:NIFTY50-INDEX", "BANKNIFTY": "NSE:NIFTYBANK-INDEX"}
VIX = "NSE:INDIAVIX-INDEX"
WINDOW = 15          # minutes: pairs, rolls, hedges and the "last 15 minutes" columns
STRANGLE_STEPS = 5
FORECAST_LOOKBACK = 30
FORECAST_STRIKES = 5
FORECAST_TIMES = [dt.time(9, 45), dt.time(10, 15), dt.time(10, 45), dt.time(11, 15), dt.time(11, 45),
                  dt.time(12, 15), dt.time(12, 45), dt.time(13, 15), dt.time(13, 45), dt.time(14, 15),
                  dt.time(14, 45)]
MIN = pd.Timedelta(minutes=1)


# ---- books -----------------------------------------------------------------------------------

@dataclass
class Book:
    """Units open and their average entry; side +1 long, -1 short, 0 unknown (no realized)."""
    units: float = 0.0
    avg: float = 0.0
    side: int = 0
    closed: float = 0.0       # units closed today
    realized: float = 0.0     # Rs booked by the units closed today

    def add(self, n: float, px: float) -> None:
        if n <= 0 or not np.isfinite(px):
            return
        self.avg = (self.units * self.avg + n * px) / (self.units + n)
        self.units += n

    def take(self, n: float, px: float = math.nan) -> float:
        t = min(max(n, 0.0), self.units)
        if t > 0:
            self.closed += t
            if self.side and np.isfinite(px):
                self.realized += self.side * t * (px - self.avg)
        self.units -= t
        if self.units <= 1e-9:
            self.units, self.avg = 0.0, 0.0
        return t


def fresh_squared(volume: float, doi: float) -> tuple[float, float]:
    """Units opened and units closed in a window with this volume and OI change: fresh - squared =
    OI change, fresh + squared = volume. An OI move bigger than the volume (a late OI update) is
    all fresh or all squared."""
    v = max(volume if np.isfinite(volume) else 0.0, abs(doi) if np.isfinite(doi) else 0.0)
    d = doi if np.isfinite(doi) else 0.0
    return (v + d) / 2, (v - d) / 2


@dataclass
class Contract:
    sym: str
    underlying: str
    kind: str                 # call, put, future
    expiry: str
    strike: float
    prev_oi: float = math.nan
    prev_close: float = math.nan
    before: Book = field(default_factory=Book)        # options: pairs open at yesterday's close; futures: longs
    before_short: Book = field(default_factory=Book)  # futures only
    w: Book = field(default_factory=Book)             # today: writers (options), new shorts (futures)
    b: Book = field(default_factory=Book)             # today: buyers (options), new longs (futures)
    u: Book = field(default_factory=Book)             # today: unclassified
    oi: float = math.nan
    close: float = math.nan   # last traded close (build-up labels)
    last: float = math.nan    # the mark: quote mid, else last trade
    iv: float = math.nan
    delta: float = math.nan
    volume: float = 0.0
    fresh: float = 0.0
    squared: float = 0.0
    s: dict = field(default_factory=dict)             # the day's minutes as numpy arrays

    def __post_init__(self) -> None:
        self.w.side, self.b.side, self.u.side = -1, 1, 0
        self.before.side = 1 if self.kind == "future" else -1   # options: shown from the writers' side
        self.before_short.side = -1

    @property
    def right(self) -> str:
        return {"call": "CE", "put": "PE"}.get(self.kind, "XX")

    def all_avg(self) -> float:
        """Average entry of every open unit (writers' average: every option has a writer)."""
        legs = (self.before, self.before_short, self.w, self.b, self.u)
        n = sum(x.units for x in legs)
        return sum(x.units * x.avg for x in legs) / n if n > 0 else math.nan


def _f(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return math.nan
    return v if np.isfinite(v) else math.nan


# ---- inputs ----------------------------------------------------------------------------------

def load_minutes(bars: pd.DataFrame, chain: pd.DataFrame | None, day: dt.date) -> pd.DataFrame:
    """bars_1m.csv (+ chain_iv_1m.csv) -> one row per instrument and minute, bar START times in
    IST (chain rows are stamped at the END of their minute: moved back one minute). Keeps the
    decoder's pre-open snapshot rows (dated the session before) for the baseline."""
    keep = bars["underlying"].isin(list(INDEX_OF)) | bars["fyers"].isin(list(INDEX_OF.values()) + [VIX])
    b = bars[keep].copy()                       # NIFTY and BANKNIFTY only
    b["t"] = pd.to_datetime(b["time"].astype(str).str.slice(0, 19), errors="coerce")
    lo = pd.Timestamp(day) - pd.Timedelta(days=7)
    b = b[(b.t >= lo) & (b.t <= pd.Timestamp(day) + pd.Timedelta(hours=16))]
    for c in ("open", "high", "low", "close", "volume", "oi", "strike"):
        b[c] = pd.to_numeric(b[c], errors="coerce")
    b["expiry"] = b["expiry"].fillna("").astype(str)
    b["kind"] = b["kind"].astype(str)
    b["underlying"] = b["underlying"].fillna("").astype(str)
    if chain is not None and len(chain):
        c = chain.copy()
        c["t"] = pd.to_datetime(c["time"].astype(str).str.slice(0, 19), errors="coerce") - MIN
        for k in ("price", "iv", "delta"):
            c[k] = pd.to_numeric(c[k], errors="coerce")
        c = c.drop_duplicates(["t", "fyers"], keep="last")
        b = b.merge(c[["t", "fyers", "price", "iv", "delta"]], on=["t", "fyers"], how="left")
    else:
        for k in ("price", "iv", "delta"):
            b[k] = np.nan
    return b.sort_values(["fyers", "t"]).reset_index(drop=True)


def strike_step(strikes) -> float:
    k = np.unique(np.asarray([x for x in strikes if np.isfinite(x) and x > 0], dtype=float))
    if len(k) < 2:
        return math.nan
    d = np.diff(k)
    return float(np.min(d[d > 0]))


# ---- the day's books ----------------------------------------------------------------------------

class LiveDay:
    """Everything for one session: run(minutes) once, then view(index).

    `book` (positioning.TrappedBook up to yesterday, optional) gives the entry price of the OI open
    before today; without it that OI is entered at yesterday's close. The value of anything "at"
    a time t is the close of the last minute bar that started before t (at the open: the first
    bar's open, and yesterday's closing OI)."""

    def __init__(self, day: dt.date, book: pz.TrappedBook | None = None):
        self.day = day
        self.book = book
        self.c: dict[str, Contract] = {}
        self.idx: dict[str, dict] = {}
        self.now = pd.Timestamp(day) + pd.Timedelta(hours=9, minutes=14)

    # -- per contract, minute by minute
    def run(self, m: pd.DataFrame, upto: pd.Timestamp | None = None) -> "LiveDay":
        day0 = pd.Timestamp(self.day)
        start = day0 + pd.Timedelta(hours=9, minutes=15)
        end = day0 + pd.Timedelta(hours=15, minutes=30)
        if upto is not None:
            end = min(end, upto)
        latest = None
        for sym, g in m.groupby("fyers", sort=False):
            kind = str(g.kind.iloc[0])
            today = g[(g.t >= start) & (g.t < end)]
            if kind == "index":
                if len(today):
                    self.idx[sym] = {"t": today.t.values, "open": today.open.values.astype(float),
                                     "close": today.close.values.astype(float)}
                    latest = max(latest, today.t.iloc[-1]) if latest is not None else today.t.iloc[-1]
                continue
            if kind not in ("call", "put", "future"):
                continue
            r0 = g.iloc[0]
            c = Contract(sym=sym, underlying=str(r0.underlying), kind=kind, expiry=str(r0.expiry),
                         strike=_f(r0.strike) if np.isfinite(_f(r0.strike)) else 0.0)
            self._baseline(c, g[g.t < start], today)
            self._walk(c, today)
            self.c[sym] = c
            if len(today):
                latest = max(latest, today.t.iloc[-1]) if latest is not None else today.t.iloc[-1]
        if latest is not None:
            self.now = pd.Timestamp(latest)
        return self

    def _baseline(self, c: Contract, pre: pd.DataFrame, today: pd.DataFrame) -> None:
        if len(pre):
            last = pre.iloc[-1]
            c.prev_oi, c.prev_close = _f(last.oi), _f(last.close)
            c.iv = _f(last.iv)
            c.last = _f(last.price) if c.kind != "future" and np.isfinite(_f(last.price)) else c.prev_close
        key = (c.underlying, c.expiry, c.strike if c.kind != "future" else 0.0, c.right)
        p = self.book.book.get(key) if self.book is not None else None
        if not np.isfinite(c.prev_oi) and p is not None:
            c.prev_oi, c.prev_close = p.oi, p.last
        if not np.isfinite(c.prev_oi) and len(today):
            first = today.iloc[0]          # no snapshot and no NSE row: start from the first minute
            c.prev_oi = _f(first.oi) if np.isfinite(_f(first.oi)) else math.nan   # unknown, never 0
            c.prev_close = _f(first.open) if np.isfinite(_f(first.open)) else _f(first.close)
        if not np.isfinite(c.prev_close) and p is not None:
            c.prev_close = p.last
        c.oi, c.close = c.prev_oi, c.prev_close
        if not np.isfinite(c.last):
            c.last = c.prev_close
        n = c.prev_oi if np.isfinite(c.prev_oi) else 0.0
        if c.kind == "future":
            if p is not None and (p.long + p.short) > 0:
                f = p.long / (p.long + p.short)
                c.before.add(n * f, p.long_avg if p.long_avg > 0 else c.prev_close)
                c.before_short.add(n * (1 - f), p.short_avg if p.short_avg > 0 else c.prev_close)
            else:
                c.before.add(n / 2, c.prev_close)
                c.before_short.add(n / 2, c.prev_close)
        else:
            c.before.add(n, p.avg if p is not None and p.avg > 0 else c.prev_close)

    def _walk(self, c: Contract, g: pd.DataFrame) -> None:
        n = len(g)
        s = {k: np.full(n, np.nan) for k in ("open", "close", "px", "oi", "volume", "add_w", "add_b", "add_u", "removed", "delta",
                                             "iv", "fresh", "squared")}
        s["t"] = g.t.values
        s["iv0"] = c.iv
        oi0, px0, iv0 = c.oi, c.close, c.iv
        o, h, lo, cl, vo, oiv = (g[k].values.astype(float) for k in ("open", "high", "low", "close", "volume", "oi"))
        pr, ivs, de = (g[k].values.astype(float) for k in ("price", "iv", "delta"))
        for i in range(n):
            oi = oiv[i] if np.isfinite(oiv[i]) else oi0
            close = cl[i] if np.isfinite(cl[i]) else px0
            iv = ivs[i] if c.kind != "future" else math.nan
            d = oi - oi0 if np.isfinite(oi) and np.isfinite(oi0) else 0.0
            side = 0
            if c.kind != "future" and np.isfinite(iv) and np.isfinite(iv0) and abs(iv - iv0) > 1e-6:
                side = 1 if iv > iv0 else -1
            elif np.isfinite(close) and np.isfinite(px0) and close != px0:
                side = 1 if close > px0 else -1
            px = (h[i] + lo[i] + cl[i]) / 3 if np.isfinite(h[i]) and np.isfinite(lo[i]) and np.isfinite(cl[i]) and lo[i] > 0 else close
            aw = ab = au = rem = 0.0
            if d > 0:
                (c.b if side > 0 else c.w if side < 0 else c.u).add(d, px)
                aw, ab, au = (d if side < 0 else 0.0), (d if side > 0 else 0.0), (d if side == 0 else 0.0)
            elif d < 0:
                rem = -d
                if c.kind == "future":
                    order = ((c.w, c.before_short, c.u, c.b, c.before) if side > 0 else
                             (c.b, c.before, c.u, c.w, c.before_short) if side < 0 else
                             (c.u, c.before, c.before_short, c.w, c.b))
                else:
                    order = ((c.w, c.before, c.u, c.b) if side > 0 else
                             (c.b, c.before, c.u, c.w) if side < 0 else (c.u, c.before, c.w, c.b))
                left = rem
                for bk in order:
                    left -= bk.take(left, px)
                    if left <= 0:
                        break
            vol = vo[i] if np.isfinite(vo[i]) else 0.0
            fresh, squared = fresh_squared(vol, d)
            c.volume += vol
            c.fresh += fresh
            c.squared += squared
            if np.isfinite(oi):
                c.oi = oi
            if np.isfinite(close):
                c.close = close
            if c.kind != "future" and np.isfinite(pr[i]):
                c.last = pr[i]
            elif np.isfinite(close):
                c.last = close
            if np.isfinite(iv):
                c.iv = iv
                iv0 = iv
            if c.kind != "future" and np.isfinite(de[i]):
                c.delta = de[i]
            for k, v in (("open", o[i]), ("close", close), ("px", px), ("oi", oi), ("volume", vol), ("add_w", aw), ("add_b", ab),
                         ("add_u", au), ("removed", rem), ("delta", 1.0 if c.kind == "future" else de[i]), ("iv", c.iv),
                         ("fresh", fresh), ("squared", squared)):
                s[k][i] = v
            oi0 = oi if np.isfinite(oi) else oi0
            px0 = close if np.isfinite(close) else px0
        c.s = s

    # -- values at a time
    @staticmethod
    def _i(s: dict, t) -> int:
        return int(np.searchsorted(s["t"], np.datetime64(pd.Timestamp(t)), side="left")) if len(s.get("t", [])) else 0

    def oi_at(self, sym: str, t) -> float:
        c = self.c[sym]
        i = self._i(c.s, t)
        return float(c.s["oi"][i - 1]) if i > 0 else c.prev_oi

    def px_at(self, sym: str, t) -> float:
        c = self.c[sym]
        i = self._i(c.s, t)
        if i > 0:
            return float(c.s["close"][i - 1])
        if len(c.s.get("t", [])) and np.isfinite(c.s["open"][0]) and pd.Timestamp(c.s["t"][0]) <= pd.Timestamp(t):
            return float(c.s["open"][0])
        return c.prev_close if len(c.s.get("t", [])) == 0 or pd.Timestamp(c.s["t"][0]) > pd.Timestamp(t) else c.prev_close

    def spot_at(self, underlying: str, t) -> float:
        s = self.idx.get(INDEX_OF.get(underlying, underlying))
        if s is None or not len(s["t"]):
            return math.nan
        i = self._i(s, t)
        if i > 0:
            return float(s["close"][i - 1])
        return float(s["open"][0]) if pd.Timestamp(s["t"][0]) <= pd.Timestamp(t) else math.nan

    def spot_now(self, underlying: str) -> float:
        s = self.idx.get(INDEX_OF.get(underlying, underlying))
        return float(s["close"][-1]) if s is not None and len(s["t"]) else math.nan

    def first_minute(self) -> pd.Timestamp | None:
        ts = [pd.Timestamp(c.s["t"][0]) for c in self.c.values() if len(c.s.get("t", []))]
        return min(ts) if ts else None

    def window(self, sym: str, t0, t1) -> dict | None:
        """One contract's minutes starting in [t0, t1): OI change, prices, entry of new OI."""
        c = self.c[sym]
        s = c.s
        i0, i1 = self._i(s, t0), self._i(s, t1)
        if i1 <= i0:
            return None
        add = s["add_w"][i0:i1] + s["add_b"][i0:i1] + s["add_u"][i0:i1]
        px = s["px"][i0:i1]
        tot = float(np.nansum(add))
        vw = float(np.nansum(px * add) / tot) if tot > 0 else float(np.nanmean(s["close"][i0:i1]))
        dl = s["delta"][i0:i1]
        iv0 = float(s["iv"][i0 - 1]) if i0 > 0 else c.s.get("iv0", math.nan)
        return {"doi": float(s["oi"][i1 - 1] - self.oi_at(sym, t0)), "p0": self.px_at(sym, t0), "p1": float(s["close"][i1 - 1]),
                "div": float(s["iv"][i1 - 1]) - iv0 if np.isfinite(iv0) and np.isfinite(s["iv"][i1 - 1]) else math.nan,
                "vwap": vw, "add_w": float(np.nansum(s["add_w"][i0:i1])), "add_b": float(np.nansum(s["add_b"][i0:i1])),
                "volume": float(np.nansum(s["volume"][i0:i1])), "fresh": float(np.nansum(s["fresh"][i0:i1])),
                "squared": float(np.nansum(s["squared"][i0:i1])),
                "delta": float(np.nanmean(dl)) if np.isfinite(dl).any() else math.nan}

    # -- one index
    def contracts(self, underlying: str) -> tuple[list[Contract], list[Contract], str | None]:
        """(options of the nearest expiry, futures nearest first, that expiry)."""
        opts = [c for c in self.c.values() if c.underlying == underlying and c.kind in ("call", "put")]
        futs = sorted([c for c in self.c.values() if c.underlying == underlying and c.kind == "future"
                       and c.expiry >= self.day.isoformat()], key=lambda c: c.expiry)
        exps = sorted({c.expiry for c in opts if c.expiry >= self.day.isoformat()})
        if not exps:
            return [], futs, None
        return [c for c in opts if c.expiry == exps[0]], futs, exps[0]

    def windows(self) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
        t = pd.Timestamp(self.day) + pd.Timedelta(hours=9, minutes=15)
        out = []
        while t <= self.now:
            out.append((t, t + pd.Timedelta(minutes=WINDOW)))
            t += pd.Timedelta(minutes=WINDOW)
        return out

    def view(self, underlying: str) -> dict:
        opts, futs, exp = self.contracts(underlying)
        end = self.now + MIN
        spot = self.spot_now(underlying)
        vix = self.idx.get(VIX)
        step = strike_step([c.strike for c in opts])
        out: dict = {"symbol": underlying, "time": end.strftime("%H:%M"), "spot": spot,
                     "spot_open": self.spot_at(underlying, pd.Timestamp(self.day) + pd.Timedelta(hours=9, minutes=15)),
                     "vix": float(vix["close"][-1]) if vix is not None and len(vix["t"]) else None, "expiry": exp, "step": step,
                     "atm": float(round(spot / step) * step) if np.isfinite(spot) and np.isfinite(step) else None}
        out["future"] = self._future_view(futs, end)
        groups = self._groups(opts, futs)
        pairs = self._pairs(opts, step, underlying)
        hedge = self._hedgers(opts, futs, step, underlying)
        out["groups"] = groups + pairs["groups"] + hedge["groups"]
        out["straddle"] = pairs["straddle"]
        out["hedgers"] = hedge["summary"]
        out["intraday"] = self._intraday(opts, futs, end)
        out["flows"] = self._flows(opts, futs, end, out["atm"], step)
        out["strikes"] = self._strikes(opts, end)
        out["spot_fyers"] = INDEX_OF.get(underlying, underlying)
        out["px"] = {c.sym: c.last for c in opts + futs[:1] if np.isfinite(c.last)}
        out.update(self._chain_stats(opts))
        trapped = [g for g in out["groups"] if g["units"] > 0 and g["mtm"] < 0]
        out["trapped_rs"] = float(-sum(g["mtm"] for g in trapped if g["kind"] in ("writers", "buyers", "futures", "carried")))
        out["trapped"] = [g["name"] for g in sorted(trapped, key=lambda g: g["mtm"])]
        out["forecast"] = forecast(self, underlying, end)
        out["reading"] = reading(out)
        return out

    def _chain_stats(self, opts: list[Contract]) -> dict:
        if not opts:
            return {}

        def table(attr: str) -> pd.DataFrame:
            """Strike x (oi_ce, oi_pe); a side not subscribed or not yet seen stays NaN, never 0."""
            d = pd.DataFrame([{"strike": c.strike, "right": c.right, "oi": getattr(c, attr)} for c in opts])
            d = d[np.isfinite(d.oi.astype(float))]
            t = d.pivot_table(index="strike", columns="right", values="oi", aggfunc="sum") if len(d) else pd.DataFrame()
            t = t.rename(columns={"CE": "oi_ce", "PE": "oi_pe"})
            for k in ("oi_ce", "oi_pe"):
                if k not in t:
                    t[k] = np.nan
            return t

        def paired(t: pd.DataFrame) -> pd.DataFrame:
            """Only strikes with BOTH sides known: a strike whose put is not subscribed must not count as
            zero put OI in the PCR or in max pain."""
            return t.dropna(subset=["oi_ce", "oi_pe"])

        t, t0 = table("oi"), table("prev_oi")
        both, both0 = paired(t), paired(t0)
        pw, cw = pz.walls(t.fillna(0.0))           # a wall is a strike that IS there: NaN only drops out
        return {"pcr": pz.pcr(both), "pcr_open": pz.pcr(both0), "max_pain": pz.max_pain(both), "put_wall": pw, "call_wall": cw,
                "pcr_strikes": int(len(both)),
                "strikes_from": float(t.index.min()) if len(t) else math.nan,
                "strikes_to": float(t.index.max()) if len(t) else math.nan}

    def _future_view(self, futs: list[Contract], end) -> dict | None:
        if not futs:
            return None
        f = futs[0]
        doi = f.oi - f.prev_oi
        dp = f.close - f.prev_close
        t15 = end - pd.Timedelta(minutes=WINDOW)
        d15 = f.oi - self.oi_at(f.sym, t15)
        p15 = f.close - self.px_at(f.sym, t15)
        return {"fyers": f.sym, "expiry": f.expiry, "price": f.last, "prev_close": f.prev_close, "oi": f.oi, "doi": doi, "dp": dp,
                "build": pz.build_up(dp, doi), "doi_15m": d15, "dp_15m": p15, "build_15m": pz.build_up(p15, d15)}

    def _groups(self, opts: list[Contract], futs: list[Contract]) -> list[dict]:
        def grp(name: str, legs: list[tuple[Contract, Book]], sign: int, kind: str) -> dict:
            closed = {"closed": sum(bk.closed for _, bk in legs), "realized": sum(bk.realized for _, bk in legs)}
            legs = [(c, bk) for c, bk in legs if bk.units > 0 and np.isfinite(c.last)]
            units = sum(bk.units for _, bk in legs)
            if units <= 0:
                return {"name": name, "kind": kind, "units": 0.0, "entry": None, "now": None, "mtm": 0.0, "where": [], "d": {},
                        **closed}
            entry = sum(bk.units * bk.avg for _, bk in legs) / units
            nowp = sum(bk.units * c.last for c, bk in legs) / units
            mtm = sum(sign * bk.units * (c.last - bk.avg) for c, bk in legs)
            where = [{"strike": c.strike, "units": bk.units, "entry": bk.avg, "now": c.last, "mtm": sign * bk.units * (c.last - bk.avg)}
                     for c, bk in sorted(legs, key=lambda x: -x[1].units)[:3] if c.kind != "future"]
            d = {c.sym: [sign * bk.units, bk.units / units] for c, bk in legs}
            return {"name": name, "kind": kind, "units": units, "entry": entry, "now": nowp, "mtm": mtm, "where": where, "d": d,
                    **closed}
        calls = [c for c in opts if c.kind == "call"]
        puts = [c for c in opts if c.kind == "put"]
        out = [grp("Call writers today", [(c, c.w) for c in calls], -1, "writers"),
               grp("Put writers today", [(c, c.w) for c in puts], -1, "writers"),
               grp("Call buyers today", [(c, c.b) for c in calls], 1, "buyers"),
               grp("Put buyers today", [(c, c.b) for c in puts], 1, "buyers")]
        if futs:
            f = futs[0]
            out += [grp("Futures longs today", [(f, f.b)], 1, "futures"),
                    grp("Futures shorts today", [(f, f.w)], -1, "futures")]
        out += [grp("Call writers before today", [(c, c.before) for c in calls], -1, "carried"),
                grp("Put writers before today", [(c, c.before) for c in puts], -1, "carried")]
        if futs:
            f = futs[0]
            out += [grp("Futures longs before today", [(f, f.before)], 1, "carried"),
                    grp("Futures shorts before today", [(f, f.before_short)], -1, "carried")]
        return out

    # -- 15-minute windows: straddles, strangles, rolls
    def _pairs(self, opts: list[Contract], step: float, underlying: str) -> dict:
        by = {(c.strike, c.kind): c for c in opts}
        books = {"ss": {}, "sb": {}, "gs": {}, "gb": {}}   # straddle sellers/buyers, strangle sellers/buyers
        rolls, centres, latest = [], [], None
        empty = {"straddle": {"centre": None, "centre_first": None, "latest": None, "centres": [], "rolls": []}, "groups": []}
        if not np.isfinite(step) or not opts:
            return empty | {"groups": self._pair_groups(books, by)}

        def legs_of(key, strangle: bool):
            return (by.get((key[1], "call")), by.get((key[0], "put"))) if strangle else (by.get((key, "call")), by.get((key, "put")))

        def pair_step(key, strangle: bool, may_add: bool, t0, t1) -> tuple[float, float]:
            ce, pe = legs_of(key, strangle)
            if ce is None or pe is None:
                return 0.0, 0.0
            a, b = self.window(ce.sym, t0, t1), self.window(pe.sym, t0, t1)
            if a is None or b is None:
                return 0.0, 0.0
            # IV of the two legs fell = sellers, rose = buyers (a big move lifts a pair's premium
            # with no buyer in it, so the premium decides only when IV is unknown).
            div = np.nanmean([a["div"], b["div"]]) if np.isfinite(a["div"]) or np.isfinite(b["div"]) else math.nan
            if np.isfinite(div) and div != 0:
                down = div < 0
            else:
                prem0, prem1 = a["p0"] + b["p0"], a["p1"] + b["p1"]
                if not (np.isfinite(prem0) and np.isfinite(prem1)):
                    return 0.0, 0.0
                down = prem1 <= prem0
            sell, buy = (books["gs"], books["gb"]) if strangle else (books["ss"], books["sb"])
            if may_add and a["doi"] > 0 and b["doi"] > 0:
                n = min(a["doi"], b["doi"])
                (sell if down else buy).setdefault(key, Book()).add(n, a["vwap"] + b["vwap"])
                return (n if down else 0.0), 0.0
            if a["doi"] < 0 and b["doi"] < 0:
                # IV up: sellers covering; IV down: buyers leaving. Each side's book first, then the other.
                n = min(-a["doi"], -b["doi"])
                first, second = (buy, sell) if down else (sell, buy)
                got1 = first[key].take(n) if key in first else 0.0
                got2 = second[key].take(n - got1) if key in second else 0.0
                return 0.0, (got1 if first is sell else got2)
            return 0.0, 0.0

        for t0, t1 in self.windows():
            s0 = self.spot_at(underlying, t0)
            if not np.isfinite(s0):
                continue
            atm = round(s0 / step) * step
            near = [atm - step, atm, atm + step]
            keys = sorted(set(near) | {k for k, bk in books["ss"].items() if bk.units > 0} | {k for k, bk in books["sb"].items() if bk.units > 0})
            added_at, removed_at = {}, {}
            for k in keys:
                a, r = pair_step(k, False, k in near, t0, t1)
                if a > 0:
                    added_at[k] = a
                if r > 0:
                    removed_at[k] = r
            if added_at:
                latest = max(added_at, key=added_at.get)      # where straddles are being written now
            if added_at and removed_at:
                ko, kn = max(removed_at, key=removed_at.get), max(added_at, key=added_at.get)
                if ko != kn:
                    rolls.append({"time": min(t1, self.now + MIN).strftime("%H:%M"), "from": ko, "to": kn,
                                  "units": min(removed_at[ko], added_at[kn]), "spot": s0})
            sym_keys = [(atm - j * step, atm + j * step) for j in range(1, STRANGLE_STEPS + 1)]
            gkeys = list(dict.fromkeys(sym_keys + [k for k, bk in books["gs"].items() if bk.units > 0]
                                       + [k for k, bk in books["gb"].items() if bk.units > 0]))
            for k in gkeys:
                pair_step(k, True, k in sym_keys, t0, t1)
            live = {k: bk.units for k, bk in books["ss"].items() if bk.units > 0}
            if live:
                centres.append({"time": min(t1, self.now + MIN).strftime("%H:%M"), "strike": max(live, key=live.get)})
        return {"straddle": {"centre": centres[-1]["strike"] if centres else None,
                             "centre_first": centres[0]["strike"] if centres else None, "latest": latest,
                             "centres": centres, "rolls": rolls},
                "groups": self._pair_groups(books, by)}

    @staticmethod
    def _pair_groups(books: dict, by: dict) -> list[dict]:
        def mtm(name: str, bk: dict, sign: int, strangle: bool) -> dict:
            units = entry = nowv = val = 0.0
            where = []
            d: dict = {}
            for key, x in bk.items():
                ce, pe = (by.get((key[1], "call")), by.get((key[0], "put"))) if strangle else (by.get((key, "call")), by.get((key, "put")))
                if x.units <= 0 or ce is None or pe is None or not (np.isfinite(ce.last) and np.isfinite(pe.last)):
                    continue
                prem = ce.last + pe.last
                units += x.units
                entry += x.units * x.avg
                nowv += x.units * prem
                val += sign * x.units * (prem - x.avg)
                for leg in (ce, pe):
                    d.setdefault(leg.sym, [0.0, 0.0])
                    d[leg.sym][0] += sign * x.units
                    d[leg.sym][1] += x.units
                where.append({"strike": f"{key[0]:.0f}/{key[1]:.0f}" if strangle else key, "units": x.units, "entry": x.avg,
                              "now": prem, "mtm": sign * x.units * (prem - x.avg)})
            where.sort(key=lambda w: -w["units"])
            d = {k: [v[0], v[1] / units] for k, v in d.items()} if units else {}
            return {"name": name, "kind": "pairs", "units": units, "entry": entry / units if units else None,
                    "now": nowv / units if units else None, "mtm": val, "where": where[:4], "d": d}
        return [mtm("Straddle sellers", books["ss"], -1, False), mtm("Straddle buyers", books["sb"], 1, False),
                mtm("Strangle sellers", books["gs"], -1, True), mtm("Strangle buyers", books["gb"], 1, True)]

    def _hedgers(self, opts: list[Contract], futs: list[Contract], step: float, underlying: str) -> dict:
        names = {"protected_longs": "Hedged longs (fut + puts bought)", "protected_shorts": "Hedged shorts (fut + calls bought)",
                 "covered_calls": "Covered calls (fut + calls written)"}
        recs = {k: [] for k in names}
        gross = {"fut": 0.0}
        f = futs[0] if futs else None
        if f is not None and opts and np.isfinite(step):
            for t0, t1 in self.windows():
                fw = self.window(f.sym, t0, t1)
                s0 = self.spot_at(underlying, t0)
                if fw is None or not np.isfinite(s0):
                    continue
                atm = round(s0 / step) * step
                # Net new flow on the OTM side, in delta units: buyers' new OI minus writers'.
                legs = {"put": [], "call": []}
                for c in opts:
                    if not ((c.kind == "put" and c.strike < atm) or (c.kind == "call" and c.strike > atm)):
                        continue
                    lw = self.window(c.sym, t0, t1)
                    if lw is None or not np.isfinite(lw["delta"]):
                        continue
                    legs[c.kind].append((c, lw["add_b"] - lw["add_w"], abs(lw["delta"]), lw["vwap"]))
                net = {k: sum(n * d for _, n, d, _ in v) for k, v in legs.items()}
                free = {"long": fw["add_b"], "short": fw["add_w"]}     # each future unit counted once
                gross["fut"] += fw["add_b"] + fw["add_w"]
                for key, side, leg, want, fsign in (("protected_longs", "long", "put", 1, 1), ("protected_shorts", "short", "call", 1, -1),
                                                    ("covered_calls", "long", "call", -1, 1)):
                    dl = want * net[leg]               # > 0: the OTM side was net bought (want 1) / written (want -1)
                    h = min(free[side], dl)
                    if h <= 0:
                        continue
                    free[side] -= h
                    k = h / dl
                    recs[key].append({"units": h, "fut_entry": fw["vwap"], "fsign": fsign,
                                      "legs": [(c, abs(n) * k, px, want) for c, n, _, px in legs[leg] if np.sign(n) == want]})
        groups, summary = [], {}
        for key, name in names.items():
            units = sum(r["units"] for r in recs[key])
            val = 0.0
            d: dict = {}
            if f is not None:
                for r in recs[key]:
                    val += r["fsign"] * r["units"] * (f.last - r["fut_entry"])
                    val += sum(sg * n * (c.last - px) for c, n, px, sg in r["legs"] if np.isfinite(c.last))
                    d.setdefault(f.sym, [0.0, 1.0])[0] += r["fsign"] * r["units"]
                    for c, n, px, sg in r["legs"]:
                        if np.isfinite(c.last):
                            d.setdefault(c.sym, [0.0, 0.0])[0] += sg * n
            groups.append({"name": name, "kind": "hedgers", "units": units,
                           "entry": sum(r["units"] * r["fut_entry"] for r in recs[key]) / units if units else None,
                           "now": f.last if units and f is not None else None, "mtm": val if units else 0.0, "where": [],
                           "d": d if units else {}})
            summary[key] = units
        summary["share_of_new_futures"] = sum(summary[k] for k in names) / gross["fut"] if gross["fut"] > 0 else None
        return {"summary": summary, "groups": groups}

    def _intraday(self, opts: list[Contract], futs: list[Contract], end) -> dict:
        out = {}
        t15 = end - pd.Timedelta(minutes=WINDOW)
        for seg, cs in (("options", opts), ("futures", futs[:1])):
            vol = sum(c.volume for c in cs)
            moved = sum(abs(c.oi - c.prev_oi) for c in cs if np.isfinite(c.oi) and np.isfinite(c.prev_oi))
            v15 = m15 = 0.0
            for c in cs:
                i0 = self._i(c.s, t15)
                if len(c.s.get("t", [])) > i0:
                    v15 += float(np.nansum(c.s["volume"][i0:]))
                    m15 += abs(c.oi - self.oi_at(c.sym, t15))
            out[f"{seg}_day"] = max(0.0, 1 - moved / vol) if vol > 0 else None
            out[f"{seg}_15m"] = max(0.0, 1 - m15 / v15) if v15 > 0 else None
            out[f"{seg}_volume"] = vol
        return out

    def _flows(self, opts: list[Contract], futs: list[Contract], end, atm, step: float) -> dict:
        """Fresh vs squared units, today and the last 15 minutes: calls and puts (every recorded
        strike, and the 5 each side of the ATM), the near future. net = (fresh - squared) / volume."""
        t15 = end - pd.Timedelta(minutes=WINDOW)
        near = (lambda c: atm is not None and np.isfinite(step) and abs(c.strike - atm) <= 5 * step + 1e-9)
        segs = {"calls": [c for c in opts if c.kind == "call"], "puts": [c for c in opts if c.kind == "put"],
                "calls_atm": [c for c in opts if c.kind == "call" and near(c)],
                "puts_atm": [c for c in opts if c.kind == "put" and near(c)], "futures": futs[:1]}
        out = {}
        for seg, cs in segs.items():
            f = sq = f15 = sq15 = 0.0
            for c in cs:
                f, sq = f + c.fresh, sq + c.squared
                i0 = self._i(c.s, t15)
                if len(c.s.get("t", [])) > i0:
                    f15 += float(np.nansum(c.s["fresh"][i0:]))
                    sq15 += float(np.nansum(c.s["squared"][i0:]))
            out[seg] = {"fresh": f, "squared": sq, "net": (f - sq) / (f + sq) if f + sq > 0 else None,
                        "fresh_15m": f15, "squared_15m": sq15, "net_15m": (f15 - sq15) / (f15 + sq15) if f15 + sq15 > 0 else None}
        return out

    def _strikes(self, opts: list[Contract], end) -> list[dict]:
        rows: dict = {}
        t15 = end - pd.Timedelta(minutes=WINDOW)
        for c in sorted(opts, key=lambda c: c.strike):
            s = c.right.lower()
            r = rows.setdefault(c.strike, {"strike": c.strike})
            doi, dp = c.oi - c.prev_oi, c.close - c.prev_close
            d15, p15 = c.oi - self.oi_at(c.sym, t15), c.close - self.px_at(c.sym, t15)
            avg = c.all_avg()
            i0 = self._i(c.s, t15)
            has = len(c.s.get("t", [])) > i0
            r.update({f"sym_{s}": c.sym, f"fresh_{s}": c.fresh, f"squared_{s}": c.squared,
                      f"fresh15_{s}": float(np.nansum(c.s["fresh"][i0:])) if has else 0.0,
                      f"squared15_{s}": float(np.nansum(c.s["squared"][i0:])) if has else 0.0})
            r.update({f"oi_{s}": c.oi, f"doi_{s}": doi, f"doi15_{s}": d15, f"price_{s}": c.last, f"prev_{s}": c.prev_close,
                      f"build_{s}": pz.build_up(dp, doi), f"build15_{s}": pz.build_up(p15, d15), f"avg_{s}": avg, f"iv_{s}": c.iv,
                      f"writers_{s}": c.w.units, f"buyers_{s}": c.b.units, f"volume_{s}": c.volume,
                      f"under_{s}": bool(np.isfinite(avg) and np.isfinite(c.last) and c.last > avg)})
        return list(rows.values())


# ---- direction forecast (research/oi/HYPOTHESES_LIVE.md) ---------------------------------------

def forecast(day: LiveDay, underlying: str, t: pd.Timestamp) -> dict:
    """D = sign(F + W) from the 30 minutes before t; the call is for t -> t+30."""
    t0 = t - pd.Timedelta(minutes=FORECAST_LOOKBACK)
    opts, futs, _ = day.contracts(underlying)
    out = {"t": t.strftime("%H:%M"), "F": None, "W": None, "D": None, "spot": day.spot_at(underlying, t)}
    s0 = day.spot_at(underlying, t0)
    first = day.first_minute()
    if not np.isfinite(s0) or not np.isfinite(out["spot"]) or first is None or first > t0:
        return out                                   # the session did not cover the 30 minutes
    if futs and futs[0].s.get("t") is not None and len(futs[0].s["t"]):
        f = futs[0]
        doi = day.oi_at(f.sym, t) - day.oi_at(f.sym, t0)
        dp = day.px_at(f.sym, t) - day.px_at(f.sym, t0)
        out["F"] = pz.build_sign(pz.build_up(dp, doi))
    step = strike_step([c.strike for c in opts])
    if np.isfinite(step) and opts:
        atm = round(s0 / step) * step
        near = [c for c in opts if abs(c.strike - atm) <= FORECAST_STRIKES * step + 1e-9]
        if near:
            dput = sum(day.oi_at(c.sym, t) - day.oi_at(c.sym, t0) for c in near if c.kind == "put")
            dcall = sum(day.oi_at(c.sym, t) - day.oi_at(c.sym, t0) for c in near if c.kind == "call")
            x = dput - dcall
            if np.isfinite(x):
                out["W"] = int(np.sign(x))
                out["put_minus_call_oi"] = float(x)
    if out["F"] is not None and out["W"] is not None:
        out["D"] = int(np.sign(out["F"] + out["W"]))
    return out


def day_forecasts(day: LiveDay, underlying: str) -> list[dict]:
    """Every pre-registered forecast time of the session so far, with its outcome when known."""
    out = []
    end = day.now + MIN
    for tt in FORECAST_TIMES:
        t = pd.Timestamp.combine(day.day, tt)
        if t > end:
            break
        f = forecast(day, underlying, t)
        t1 = t + pd.Timedelta(minutes=FORECAST_LOOKBACK)
        s1 = day.spot_at(underlying, t1) if t1 <= end else math.nan
        s0, sb = f["spot"], day.spot_at(underlying, t - pd.Timedelta(minutes=FORECAST_LOOKBACK))
        f.update({"day": day.day.isoformat(), "symbol": underlying, "spot_after": s1,
                  "move": s1 - s0 if np.isfinite(s1) and np.isfinite(s0) else math.nan,
                  "momentum": int(np.sign(s0 - sb)) if np.isfinite(s0) and np.isfinite(sb) else None})
        out.append(f)
    return out


def reading(v: dict) -> str:
    """One short line: who is building and who is hurting."""
    parts = []
    f = v.get("future")
    if f and f.get("build_15m") not in (None, pz.FLAT):
        parts.append(f"futures {f['build_15m']} (15m)")
    new = [g for g in v.get("groups", []) if g["units"] > 0 and g["kind"] in ("writers", "buyers")]
    if new:
        g = max(new, key=lambda g: g["units"] * (g["entry"] or 0))
        parts.append(f"most new option money: {g['name'].replace(' today', '').lower()}")
    fl = v.get("flows") or {}
    said = []
    for seg, word in (("calls", "calls"), ("puts", "puts"), ("futures", "futures")):
        n = (fl.get(seg) or {}).get("net_15m")
        if n is not None and abs(n) >= 0.1:            # at least 55% of the volume one way
            said.append(f"{word} {100 * (1 + abs(n)) / 2:.0f}% {'fresh' if n > 0 else 'squared'}")
    if said:
        parts.append("15m: " + ", ".join(said))
    st = v.get("straddle") or {}
    if st.get("rolls"):
        r = st["rolls"][-1]
        parts.append(f"straddles rolled {r['from']:.0f}->{r['to']:.0f} at {r['time']}")
    if v.get("trapped"):
        parts.append(f"most trapped: {v['trapped'][0].lower()}")
    return "; ".join(parts)
