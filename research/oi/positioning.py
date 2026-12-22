"""research/oi/positioning.py -- OI positioning maths shared by the study and the daily monitor.

Who holds what, what was built today, and who is under water:

    participant()      NSE participant-wise OI (Client, DII, FII, Pro): long/short contracts
                       in index futures, calls and puts, net and long ratio
    build_up()         price change x OI change -> long build-up / short build-up /
                       short covering / long unwinding
    pcr(), max_pain(), walls()   on one expiry's chain
    TrappedBook        running OI-weighted entry price per contract; trapped option writers
                       and trapped futures longs/shorts in rupees

Inputs are plain pandas frames with the NSE end-of-day columns (ops/linux/bhavcopy.py COLS:
day, instrument, symbol, expiry, strike, right, close, settle, contracts, oi, ...) or the
same columns built from FYERS bars. OI is in units (shares), as both sources give it.
Pure functions, no I/O except participant(): the monitor and the study call the same code.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

TYPES = ("Client", "DII", "FII", "Pro")
LONG_BUILD, SHORT_BUILD, SHORT_COVER, LONG_UNWIND, FLAT = "long build-up", "short build-up", "short covering", "long unwinding", "flat"


# ---- participants ---------------------------------------------------------------------------

def participant(path: Path | str | bytes) -> dict[str, dict[str, float]]:
    """{type: {fut_long, fut_short, call_long, call_short, put_long, put_short}} in contracts."""
    text = path.decode("utf-8", "replace") if isinstance(path, bytes) else Path(path).read_text(errors="replace")
    rows = list(csv.reader(io.StringIO(text)))
    head = None
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        cells = [c.strip().strip('"') for c in r]
        if cells and cells[0].lower() == "client type":
            head = [c.lower() for c in cells]
            continue
        if head is None or not cells or cells[0] not in TYPES:
            continue
        g = dict(zip(head, cells))

        def num(k: str) -> float:
            for h, v in g.items():
                if h.startswith(k):
                    return float(v.replace(",", "") or 0)
            raise ValueError(f"participant file lacks column {k!r}")
        out[cells[0]] = {
            "fut_long": num("future index long"), "fut_short": num("future index short"),
            "call_long": num("option index call long"), "put_long": num("option index put long"),
            "call_short": num("option index call short"), "put_short": num("option index put short"),
        }
    if set(out) != set(TYPES):
        raise ValueError(f"participant file has {sorted(out)}")
    return out


def participant_view(p: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Per type: futures net and long ratio, options net (calls long - short - puts long + short)."""
    v = {}
    for t, x in p.items():
        fl, fs = x["fut_long"], x["fut_short"]
        v[t] = {"fut_net": fl - fs, "fut_ratio": fl / (fl + fs) if fl + fs else np.nan,
                "opt_net": x["call_long"] - x["call_short"] - x["put_long"] + x["put_short"],
                **x}
    return v


# ---- build-up --------------------------------------------------------------------------------

def build_up(dp: float, doi: float) -> str:
    if not np.isfinite(dp) or not np.isfinite(doi) or dp == 0 or doi == 0:
        return FLAT
    if doi > 0:
        return LONG_BUILD if dp > 0 else SHORT_BUILD
    return SHORT_COVER if dp > 0 else LONG_UNWIND


def build_sign(kind: str) -> int:
    """F1: OI-confirmed direction only (covering/unwinding = 0)."""
    return {LONG_BUILD: 1, SHORT_BUILD: -1}.get(kind, 0)


def market_direction(kind: str, right: str = "XX") -> int:
    """What a build-up class says about the UNDERLYING: +1 bullish, -1 bearish, 0 none.

    On a future or a call the premium moves with the index, so long build-up and short covering
    lean bullish. On a put the premium moves against it, so the same class leans the other way:
    put long build-up (puts bought, premium up) is bearish, put short build-up (puts written) is
    bullish. The label is a price x OI quadrant; this sign is an inference, not who bought."""
    base = {LONG_BUILD: 1, SHORT_COVER: 1, SHORT_BUILD: -1, LONG_UNWIND: -1}.get(kind, 0)
    return -base if str(right).upper() == "PE" else base


# ---- one expiry's chain ----------------------------------------------------------------------

def chain(day_rows: pd.DataFrame, expiry) -> pd.DataFrame:
    """Strike x (CE, PE) table of one expiry: oi, close, settle, volume."""
    o = day_rows[(day_rows.expiry == expiry) & day_rows.right.isin(["CE", "PE"])]
    t = o.pivot_table(index="strike", columns="right", values=["oi", "close", "settle", "contracts"], aggfunc="sum")
    t.columns = [f"{a}_{b.lower()}" for a, b in t.columns]
    for c in ("oi_ce", "oi_pe", "close_ce", "close_pe", "settle_ce", "settle_pe", "contracts_ce", "contracts_pe"):
        if c not in t:
            t[c] = 0.0
    return t.fillna(0.0).sort_index()


def pcr(ch: pd.DataFrame) -> float:
    c = ch.oi_ce.sum()
    return float(ch.oi_pe.sum() / c) if c > 0 else np.nan


def max_pain(ch: pd.DataFrame) -> float:
    """Strike at which option holders would be paid least at expiry."""
    if ch.empty or (ch.oi_ce.sum() + ch.oi_pe.sum()) == 0:
        return np.nan
    k = ch.index.values.astype(float)
    ce, pe = ch.oi_ce.values, ch.oi_pe.values
    pay = [(np.maximum(s - k, 0) * ce).sum() + (np.maximum(k - s, 0) * pe).sum() for s in k]
    return float(k[int(np.argmin(pay))])


def walls(ch: pd.DataFrame) -> tuple[float, float]:
    """(put wall = support, call wall = resistance): strikes with the most OI."""
    if ch.empty:
        return np.nan, np.nan
    pw = float(ch.oi_pe.idxmax()) if ch.oi_pe.max() > 0 else np.nan
    cw = float(ch.oi_ce.idxmax()) if ch.oi_ce.max() > 0 else np.nan
    return pw, cw


def near_expiry(day_rows: pd.DataFrame, day, min_days: int = 1):
    """Nearest option expiry at least min_days calendar days after `day`."""
    e = sorted(pd.to_datetime(day_rows.loc[day_rows.right.isin(["CE", "PE"]), "expiry"]).unique())
    d = pd.Timestamp(day)
    for x in e:
        if (pd.Timestamp(x) - d).days >= min_days:
            return pd.Timestamp(x).date().isoformat()
    return None


def strike_changes(today: pd.DataFrame, prev: pd.DataFrame | None, new_is_zero: bool = False) -> pd.DataFrame:
    """Per strike and side: OI, OI change, price change, build-up class.

    A strike missing from `prev` has NO change (NaN, class flat) unless `new_is_zero`: only a full
    end-of-day chain (NSE bhavcopy lists every contract) may say a missing strike was not listed and
    so held 0 OI. A partial chain (the recorder's near-ATM window) must never read a strike that just
    came into view as fresh build-up."""
    t = today.copy()
    if prev is not None and not prev.empty:
        p = prev.reindex(t.index)
        for s in ("ce", "pe"):
            base = p[f"oi_{s}"].fillna(0) if new_is_zero else p[f"oi_{s}"]
            t[f"doi_{s}"] = t[f"oi_{s}"] - base
            t[f"dp_{s}"] = t[f"close_{s}"] - p[f"close_{s}"]
    else:
        for s in ("ce", "pe"):
            t[f"doi_{s}"] = np.nan
            t[f"dp_{s}"] = np.nan
    for s in ("ce", "pe"):
        t[f"build_{s}"] = [build_up(a, b) for a, b in zip(t[f"dp_{s}"], t[f"doi_{s}"])]
    return t


# ---- trapped positions ------------------------------------------------------------------------

@dataclass
class _Pos:
    oi: float = 0.0       # units
    avg: float = 0.0      # OI-weighted entry price of what is open
    long: float = 0.0     # futures only: units booked as longs / shorts
    long_avg: float = 0.0
    short: float = 0.0
    short_avg: float = 0.0
    last: float = np.nan  # last close


def _add(n0: float, a0: float, n: float, p: float) -> tuple[float, float]:
    return n0 + n, (n0 * a0 + n * p) / (n0 + n) if n0 + n > 0 else 0.0


@dataclass
class TrappedBook:
    """Running entry prices of open interest, contract by contract, one day at a time.

    Options: new OI is booked as WRITTEN at the day's settle (every option has a writer;
    the buyer side is the mirror). Removed OI comes out at the running average.
    Futures: OI added on an up day is booked as longs, on a down day as shorts; OI removed on
    an up day comes out of shorts (covering), on a down day out of longs (unwinding)."""
    book: dict = field(default_factory=dict)

    def update(self, rows: pd.DataFrame) -> None:
        live = set()
        for r in rows.itertuples(index=False):
            key = (r.symbol, str(r.expiry), float(r.strike), r.right)
            live.add(key)
            oi = float(r.oi) if pd.notna(r.oi) else 0.0
            px = float(r.settle) if pd.notna(r.settle) and float(r.settle) > 0 else float(r.close)
            close = float(r.close) if pd.notna(r.close) and float(r.close) > 0 else px
            p = self.book.get(key)
            if p is None:
                p = self.book[key] = _Pos(last=close)
                if r.right not in ("CE", "PE") and oi > 0:      # first sight of a future: no side known
                    p.long = p.short = oi / 2
                    p.long_avg = p.short_avg = px
                    p.oi = oi
                prev_close = np.nan
            else:
                prev_close = p.last
            d = oi - p.oi
            if r.right in ("CE", "PE"):
                if d > 0:
                    p.oi, p.avg = _add(p.oi, p.avg, d, px)
                else:
                    p.oi = oi
            else:
                up = np.isfinite(prev_close) and close > prev_close
                if d > 0:
                    if up:
                        p.long, p.long_avg = _add(p.long, p.long_avg, d, px)
                    else:
                        p.short, p.short_avg = _add(p.short, p.short_avg, d, px)
                elif d < 0:
                    out = -d
                    first, second = ("short", "long") if up else ("long", "short")
                    for side in (first, second):
                        take = min(out, getattr(p, side))
                        setattr(p, side, getattr(p, side) - take)
                        out -= take
                p.oi = oi
            p.last = close
        for k in [k for k in self.book if k not in live]:   # expired / delisted
            del self.book[k]

    def options(self, symbol: str, expiry: str) -> dict[str, float]:
        """Trapped writers of one expiry: units and Rs under water, calls and puts."""
        out = {"ce_units": 0.0, "ce_rs": 0.0, "pe_units": 0.0, "pe_rs": 0.0, "ce_avg_w": np.nan, "pe_avg_w": np.nan}
        for (s, e, k, rt), p in self.book.items():
            if s != symbol or e != expiry or rt not in ("CE", "PE") or p.oi <= 0:
                continue
            loss = p.last - p.avg
            if loss > 0:
                out[f"{rt.lower()}_units"] += p.oi
                out[f"{rt.lower()}_rs"] += p.oi * loss
        return out

    def option_strikes(self, symbol: str, expiry: str) -> pd.DataFrame:
        rows = [(k, rt, p.oi, p.avg, p.last) for (s, e, k, rt), p in self.book.items()
                if s == symbol and e == expiry and rt in ("CE", "PE") and p.oi > 0]
        return pd.DataFrame(rows, columns=["strike", "right", "oi", "writers_avg", "last"])

    def futures(self, symbol: str) -> dict[str, float]:
        out = {"long_units": 0.0, "long_rs": 0.0, "short_units": 0.0, "short_rs": 0.0,
               "long_avg": np.nan, "short_avg": np.nan, "last": np.nan}
        la = sa = lw = sw = 0.0
        for (s, e, k, rt), p in sorted(self.book.items(), key=lambda kv: kv[0][1]):
            if s != symbol or rt in ("CE", "PE"):
                continue
            if p.long_avg > p.last and p.long > 0:
                out["long_units"] += p.long
                out["long_rs"] += p.long * (p.long_avg - p.last)
            if p.short_avg < p.last and p.short > 0:
                out["short_units"] += p.short
                out["short_rs"] += p.short * (p.last - p.short_avg)
            la += p.long * p.long_avg; lw += p.long
            sa += p.short * p.short_avg; sw += p.short
            if not np.isfinite(out["last"]):
                out["last"] = p.last           # nearest expiry's close
        out["long_avg"] = la / lw if lw else np.nan
        out["short_avg"] = sa / sw if sw else np.nan
        return out


# ---- one day, one index: everything the monitor shows -----------------------------------------

def snapshot(day: str, symbol: str, rows: pd.DataFrame, prev_rows: pd.DataFrame | None, book: TrappedBook,
             spot: float) -> dict:
    """The day's positioning for one index. `book` must already hold `rows` (book.update(rows))."""
    r = rows[rows.symbol == symbol]
    pr = prev_rows[prev_rows.symbol == symbol] if prev_rows is not None else None
    exp = near_expiry(r, day)
    out: dict = {"day": day, "symbol": symbol, "spot": spot, "expiry": exp}
    fut = r[r.right == "XX"].sort_values("expiry")
    if not fut.empty:
        f = fut.iloc[0]
        pf = pr[(pr.right == "XX") & (pr.expiry == f.expiry)] if pr is not None else None
        doi = float(f.oi - pf.oi.iloc[0]) if pf is not None and len(pf) else np.nan
        dp = float(f.close - pf.close.iloc[0]) if pf is not None and len(pf) else np.nan
        out["future"] = {"expiry": str(f.expiry), "close": float(f.close), "oi": float(f.oi), "doi": doi, "dp": dp,
                         "build": build_up(dp, doi), "all_oi": float(fut.oi.sum())}
    if exp:
        ch = chain(r, exp)
        pch = chain(pr, exp) if pr is not None else None
        sc = strike_changes(ch, pch, new_is_zero=True)     # NSE: the full chain
        pw, cw = walls(ch)
        out.update({"pcr": pcr(ch), "pcr_prev": pcr(pch) if pch is not None and not pch.empty else np.nan,
                    "max_pain": max_pain(ch), "put_wall": pw, "call_wall": cw})
        near = sc[(sc.index >= spot * 0.95) & (sc.index <= spot * 1.05)] if np.isfinite(spot) else sc
        tr = book.option_strikes(symbol, exp).set_index(["strike", "right"]) if book else None
        strikes = []
        for k, x in near.iterrows():
            row = {"strike": float(k)}
            for s in ("ce", "pe"):
                row.update({f"oi_{s}": float(x[f"oi_{s}"]), f"doi_{s}": float(x[f"doi_{s}"]) if np.isfinite(x[f"doi_{s}"]) else None,
                            f"close_{s}": float(x[f"close_{s}"]), f"build_{s}": x[f"build_{s}"]})
                if tr is not None and (k, s.upper()) in tr.index:
                    row[f"writers_avg_{s}"] = float(tr.loc[(k, s.upper()), "writers_avg"])
            strikes.append(row)
        out["strikes"] = strikes
        out["trapped_options"] = book.options(symbol, exp)
    out["trapped_futures"] = book.futures(symbol)
    return out


def signals(s: dict, prev: dict | None) -> dict[str, float]:
    """The pre-registered signals F1, O1, O3, O4, T1, T2 from one snapshot (research/oi/HYPOTHESES.md).
    O2 needs 60 days of PCR and is done by the caller. Values in {-1, 0, +1}, NaN when unknown."""
    sg = lambda x: float(np.sign(x)) if x is not None and np.isfinite(x) else np.nan  # noqa: E731
    out = {}
    f = s.get("future")
    out["F1"] = float(build_sign(f["build"])) if f else np.nan
    out["O1"] = sg(s.get("pcr", np.nan) - s.get("pcr_prev", np.nan))
    out["O3"] = sg(s.get("max_pain", np.nan) - s["spot"])
    pw, cw = s.get("put_wall", np.nan), s.get("call_wall", np.nan)
    out["O4"] = -sg(s["spot"] - (pw + cw) / 2) if np.isfinite(pw) and np.isfinite(cw) else np.nan
    to = s.get("trapped_options")
    out["T1"] = (1.0 if to["ce_rs"] > to["pe_rs"] else -1.0) if to and (to["ce_rs"] + to["pe_rs"]) > 0 else np.nan
    tf = s.get("trapped_futures")
    out["T2"] = (1.0 if tf["short_rs"] > tf["long_rs"] else -1.0) if tf and (tf["short_rs"] + tf["long_rs"]) > 0 else np.nan
    return out


# ---- inferred participants (research/oi/HYPOTHESES_FLOWS.md) -----------------------------------
# NSE labels only Client/DII/FII/Pro. Intraday traders, hedgers and straddle sellers are INFERRED.

SEGMENTS = {"opt": ("call_long", "call_short", "put_long", "put_short"), "fut": ("fut_long", "fut_short")}


def intraday_share(oi: dict, oi_prev: dict, vol: dict, types=TYPES, seg: str = "opt") -> float:
    """1 - |OI change| / traded, over the given participant types and segment (contracts).
    Volume that left OI unchanged was closed the same day or changed hands: a lower bound."""
    moved = traded = 0.0
    for t in types:
        for k in SEGMENTS[seg]:
            moved += abs(oi[t][k] - oi_prev[t][k])
            traded += vol[t][k]
    return 1.0 - moved / traded if traded > 0 else np.nan


def churn(oi: dict, vol: dict, types=TYPES, seg: str = "opt") -> float:
    """Traded contracts / open contracts."""
    o = sum(oi[t][k] for t in types for k in SEGMENTS[seg])
    v = sum(vol[t][k] for t in types for k in SEGMENTS[seg])
    return v / o if o > 0 else np.nan


def hedged_share(view: dict) -> float:
    """Share of a type's futures net position offset by its options net (opposite sign), e.g.
    long futures + long puts. 0 when unhedged or same sign. `view` is participant_view()[type]."""
    f, o = view["fut_net"], view["opt_net"]
    if f == 0 or np.sign(f) == np.sign(o):
        return 0.0
    return float(min(abs(f), abs(o)) / abs(f))


def straddle_pair_share(sc: pd.DataFrame) -> float:
    """From strike_changes(): new OI added on BOTH the call and the put of one strike, as a share
    of all new OI. Looks like straddles being built (or bought); spreads are not inferred."""
    ce = sc["doi_ce"].clip(lower=0).fillna(0)
    pe = sc["doi_pe"].clip(lower=0).fillna(0)
    tot = (ce + pe).sum()
    return float(2 * np.minimum(ce, pe).sum() / tot) if tot > 0 else np.nan


def fresh_oi(ch: pd.DataFrame, pch: pd.DataFrame | None) -> float:
    """Near-expiry OI change / previous OI, same expiry."""
    if pch is None or pch.empty:
        return np.nan
    p = pch.oi_ce.sum() + pch.oi_pe.sum()
    return float((ch.oi_ce.sum() + ch.oi_pe.sum() - p) / p) if p > 0 else np.nan


def zscore(history: list[float], x: float, need: int = 40) -> float:
    """x against the previous days only (last 60 of `history`, which must not contain x)."""
    h = np.array([v for v in history[-60:] if v is not None and np.isfinite(v)])
    if len(h) < need or not np.isfinite(x) or h.std(ddof=1) == 0:
        return np.nan
    return float((x - h.mean()) / h.std(ddof=1))
