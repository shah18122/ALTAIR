"""research/oi/engine.py -- the market intelligence reading of the OI live tab: every signal from ONE
snapshot of the recorder's tape, each with the numbers it came from.

INPUTS (ops/linux/oi_live.py decodes today's tape with `altair_store decode` each minute):
  bars_1m.csv      price, volume and OI of every instrument, minute by minute (bar START, IST)
  chain_iv_1m.csv  each option's price (mid, else last), Black-76 IV and delta on the parity
                   forward of its expiry (minute END)
  vol_1m.csv       per expiry: spot, the parity forward, days to expiry, ATM IV, realized vol
  depth_1m.csv     five-level book per minute: OBI at the touch / five levels / weighted, spread,
                   OFI -- RESTING liquidity
  flow_1m.csv      aggressor buy and sell volume per minute (Lee-Ready) -- EXECUTED trades
plus prior sessions' 1-minute and daily bars of the near future and the index (trend warm-up,
yesterday's high, low and close) and the engine's own end-of-day history (PCR and realized-vol
percentiles), all read by load_hist / load_history.

WHAT IT GIVES, per index: integrity (stale, missing, unsynchronized), overview, per-timeframe
trend with a pullback / structure-break reading, dynamic support and resistance, OI classes per
contract and window with evidence and confidence, ITM/ATM/OTM buckets, delta-weighted OI, dealer
gamma (stated assumption), the PCR family, a put-call parity check, order flow, and a weighted
score with every part's raw value, direction, score, weight, contribution, confidence and time.

OBSERVED vs INFERRED. OI, volume, prices, book sizes and aggressor volume are observed. Who opened
a contract and what it says about direction are inferred (every contract has a buyer and a
writer); the reading says which is which.

THE SCORE IS DESCRIPTIVE. No trend configuration beat always-up / always-down out of sample
(research/mtf/RESULTS.md, 0 of 80) and the score's own replay test (HYPOTHESES_ENGINE.md,
study_engine.py -> RESULTS_ENGINE.md) found no edge; the reading's status quotes that test's
results/engine_tests.csv. It is shown with its parts and never traded. Every threshold and weight
is in config/market_engine.json.

INTEGRITY RULES. A value that did not update is stale (its age is shown), never 0. A change is the
current snapshot minus the reference snapshot, never a sum of deltas, so a minute read twice or a
pass run twice cannot count anything twice; duplicate (minute, symbol) rows keep the last. The
index, the future and the options must share the snapshot minute, else the reading says
"unsynchronized". A missing book or flow file leaves that part out of the score, and says so.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

import live
import positioning as pz

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "config" / "market_engine.json"
SERIES = {"NIFTY": "nifty", "BANKNIFTY": "banknifty"}
RATE = 0.0557          # analytics/inr_rate.hpp kInrRiskFreeRate
MIN = pd.Timedelta(minutes=1)
OPEN, CLOSE = dt.time(9, 15), dt.time(15, 30)
DESCRIPTIVE = ("descriptive, not tested: no trend configuration beat always-up/down out of sample "
               "(research/mtf/RESULTS.md); not traded")
TESTED = ROOT / "research" / "oi" / "results" / "engine_tests.csv"
_tested: dict = {}
GEX_NOTE = "assumes dealers are short every option: not observable"


def load_config(path: Path | None = None) -> dict:
    with open(path or CONFIG) as f:
        return json.load(f)


def _fin(x) -> bool:
    try:
        return bool(np.isfinite(x))
    except TypeError:
        return False


def _sgn(x) -> int:
    return int(np.sign(x)) if _fin(x) else 0


def _hm(t) -> str | None:
    return None if t is None or pd.isna(t) else pd.Timestamp(t).strftime("%H:%M")


def fresh_squared(volume: float, doi: float) -> tuple[float, float]:
    """live.fresh_squared, but an unknown OI change gives unknown, never 'all volume squared'."""
    if not _fin(doi):
        return math.nan, math.nan
    return live.fresh_squared(volume, doi)


# ---- one instrument's minutes -----------------------------------------------------------------

class Series:
    """One instrument's bars, sorted by start time. The value AT a time tau is the last bar that
    started before tau (it is known at tau); none = NaN (unknown), never 0."""

    def __init__(self, g: pd.DataFrame):
        r0 = g.iloc[0]
        self.sym = str(r0.fyers)
        self.kind = str(r0.kind)
        self.underlying = str(r0.underlying)
        self.expiry = str(r0.expiry)
        self.strike = float(r0.strike) if _fin(r0.strike) else 0.0
        self.right = "CE" if self.kind == "call" else "PE" if self.kind == "put" else ""
        self.t = g.t.values.astype("datetime64[ns]")
        for c in ("open", "high", "low", "close", "volume", "oi", "iv", "delta", "price"):
            setattr(self, c, g[c].to_numpy(dtype=float) if c in g else np.full(len(g), np.nan))
        self.open_src: str | None = None      # where the open snapshot (yesterday's close) came from

    COLS = ("open", "high", "low", "close", "volume", "oi", "iv", "delta", "price")

    def set_open(self, start: pd.Timestamp, oi: float, close: float) -> bool:
        """Yesterday's closing OI and price from another source (the NSE end-of-day file) as the
        snapshot just before the open, for a contract whose tape has no usable pre-open row. A row
        one minute before `start`, after any earlier row and before every bar of the session; no
        volume, no IV. False (and nothing changes) when the tape already has a pre-open OI."""
        if _fin(self.at("oi", start)) or not _fin(oi):
            return False
        t = np.datetime64(pd.Timestamp(start) - MIN)
        i = int(np.searchsorted(self.t, t, side="left"))
        if i < len(self.t) and self.t[i] == t:
            return False
        self.t = np.insert(self.t, i, t)
        row = {"open": close, "high": close, "low": close, "close": close, "volume": math.nan, "oi": oi,
               "iv": math.nan, "delta": math.nan, "price": math.nan}
        for c in self.COLS:
            setattr(self, c, np.insert(getattr(self, c), i, row[c]))
        return True

    def idx(self, tau) -> int:
        return int(np.searchsorted(self.t, np.datetime64(pd.Timestamp(tau)), side="left")) - 1

    def at(self, col: str, tau) -> float:
        i = self.idx(tau)
        return float(getattr(self, col)[i]) if i >= 0 else math.nan

    def px_at(self, tau) -> float:
        """The option's mid when the chain had one, else the last trade."""
        i = self.idx(tau)
        if i < 0:
            return math.nan
        p = self.price[i]
        return float(p) if _fin(p) else float(self.close[i])

    def vol_between(self, t0, t1) -> float:
        a = np.searchsorted(self.t, np.datetime64(pd.Timestamp(t0)), side="left")
        b = np.searchsorted(self.t, np.datetime64(pd.Timestamp(t1)), side="left")
        return float(np.nansum(self.volume[a:b]))

    def last_t(self, before=None) -> pd.Timestamp | None:
        """Start of the last bar (that started before `before`)."""
        if not len(self.t):
            return None
        if before is None:
            return pd.Timestamp(self.t[-1])
        i = self.idx(before)
        return pd.Timestamp(self.t[i]) if i >= 0 else None


class Side:
    """Per-minute rows of depth_1m.csv or flow_1m.csv for one symbol, summed over a window of bar
    starts [t0, t1). depth rows are stamped at the minute's END: moved back one minute."""

    def __init__(self, t: np.ndarray, cols: dict[str, np.ndarray]):
        self.t = t
        self.cols = cols

    def sums(self, t0, t1) -> dict[str, float] | None:
        a = np.searchsorted(self.t, np.datetime64(pd.Timestamp(t0)), side="left")
        b = np.searchsorted(self.t, np.datetime64(pd.Timestamp(t1)), side="left")
        if b <= a:
            return None
        return {k: float(np.nansum(v[a:b])) for k, v in self.cols.items()}


def _sides(df: pd.DataFrame | None, time_col: str, shift: pd.Timedelta, cols: list[str]) -> dict[str, Side]:
    if df is None or not len(df):
        return {}
    d = df.copy()
    d["t"] = pd.to_datetime(d[time_col].astype(str).str.slice(0, 19), errors="coerce") - shift
    d = d.dropna(subset=["t"]).drop_duplicates(["t", "fyers"], keep="last").sort_values(["fyers", "t"])
    out = {}
    for sym, g in d.groupby("fyers", sort=False):
        out[str(sym)] = Side(g.t.values.astype("datetime64[ns]"),
                             {c: pd.to_numeric(g[c], errors="coerce").to_numpy(dtype=float) for c in cols})
    return out


def book_of(sides: dict[str, Side], sym: str, t0, t1) -> dict:
    """Resting liquidity over [t0, t1): mean weighted 5-level OBI, touch OBI, spread (bps), OFI / |OFI|."""
    s = sides.get(sym)
    r = s.sums(t0, t1) if s is not None else None
    if not r or r["books"] <= 0:
        return {"obi": math.nan, "obi_touch": math.nan, "spread_bps": math.nan, "ofi": math.nan, "books": 0}
    return {"obi": r["obi5w_sum"] / r["books"], "obi_touch": r["obi1_sum"] / r["books"],
            "spread_bps": r["spread_bps_sum"] / r["books"],
            "ofi": r["ofi5"] / r["ofi5_abs"] if r["ofi5_abs"] > 0 else math.nan, "books": int(r["books"])}


def aggressor_of(sides: dict[str, Side], sym: str, t0, t1) -> dict:
    """Executed trades over [t0, t1): (buy - sell) / (buy + sell) and the buy share."""
    s = sides.get(sym)
    r = s.sums(t0, t1) if s is not None else None
    if not r or r["buy_vol"] + r["sell_vol"] <= 0:
        return {"imbalance": math.nan, "buy_share": math.nan, "buy": 0.0, "sell": 0.0,
                "unclassified": r["unclassified_vol"] if r else 0.0}
    b, s_ = r["buy_vol"], r["sell_vol"]
    return {"imbalance": (b - s_) / (b + s_), "buy_share": b / (b + s_), "buy": b, "sell": s_,
            "unclassified": r["unclassified_vol"]}


# ---- the snapshot ------------------------------------------------------------------------------

class Snap:
    """One index's instruments: the index, its near future and the options of the nearest expiry."""

    def __init__(self, day: dt.date, m: pd.DataFrame, underlying: str):
        self.day = day
        self.underlying = underlying
        self.start = pd.Timestamp.combine(day, OPEN)
        self.end = pd.Timestamp.combine(day, CLOSE)
        m = m.drop_duplicates(["t", "fyers"], keep="last").sort_values(["fyers", "t"], kind="stable")
        idx_sym = live.INDEX_OF[underlying]
        mine = m[(m.underlying == underlying) | (m.fyers == idx_sym)]
        self.index: Series | None = None
        futs: list[Series] = []
        opts: list[Series] = []
        for _, g in mine.groupby("fyers", sort=False):
            s = Series(g)
            if s.sym == idx_sym or s.kind == "index":
                if s.sym == idx_sym:
                    self.index = s
            elif s.kind == "future" and s.expiry >= day.isoformat():
                futs.append(s)
            elif s.kind in ("call", "put") and s.expiry >= day.isoformat():
                opts.append(s)
        futs.sort(key=lambda s: s.expiry)
        self.future = futs[0] if futs else None
        exps = sorted({s.expiry for s in opts})
        self.expiry = exps[0] if exps else None
        self.options = sorted([s for s in opts if s.expiry == self.expiry], key=lambda s: (s.strike, s.right))
        self.step = live.strike_step([s.strike for s in self.options])
        lasts = [s.last_t() for s in (self.index, self.future) if s is not None and s.last_t() is not None
                 and s.last_t() >= self.start]
        self.last_start = max(lasts) if lasts else None        # the newest bar of the index or future
        self.now = min(self.last_start + MIN, self.end) if lasts else None

    def refs(self) -> dict[str, pd.Timestamp]:
        """Reference snapshot times: previous pass (one minute), 5 and 15 minutes back, and the open
        (yesterday's closing OI and price: the session's starting point). Never before the open."""
        n = self.now
        return {"prev": max(n - MIN, self.start), "5m": max(n - 5 * MIN, self.start),
                "15m": max(n - 15 * MIN, self.start), "open": self.start}

    def spot(self, tau=None) -> float:
        tau = self.now if tau is None else tau
        for s in (self.index, self.future):
            if s is not None and _fin(s.at("close", tau)):
                return s.at("close", tau)
        return math.nan


# ---- formulas ----------------------------------------------------------------------------------

def change(s: Series, t0, t1) -> dict:
    """Everything that moved between two snapshots: OI, premium (mid, else last), volume, IV, delta."""
    oi1, oi0 = s.at("oi", t1), s.at("oi", t0)
    p1, p0 = s.px_at(t1), s.px_at(t0)
    v = s.vol_between(t0, t1)
    doi = oi1 - oi0 if _fin(oi1) and _fin(oi0) else math.nan
    dp = p1 - p0 if _fin(p1) and _fin(p0) else math.nan
    fr, sq = fresh_squared(v, doi)
    iv1, iv0 = s.at("iv", t1), s.at("iv", t0)
    d1, d0 = s.at("delta", t1), s.at("delta", t0)
    return {"oi": oi1, "oi_ref": oi0, "doi": doi, "doi_pct": 100 * doi / oi0 if _fin(doi) and oi0 > 0 else math.nan,
            "px": p1, "px_ref": p0, "dp": dp, "dp_pct": 100 * dp / p0 if _fin(dp) and p0 > 0 else math.nan,
            "volume": v, "fresh": fr, "squared": sq,
            "div": iv1 - iv0 if _fin(iv1) and _fin(iv0) else math.nan,
            "ddelta": d1 - d0 if _fin(d1) and _fin(d0) else math.nan, "delta": d1, "delta_ref": d0}


def doi_z(s: Series, doi: float, t0, t1, start, min_history: int) -> tuple[float, int]:
    """dOI in robust standard deviations of this contract's one-minute OI changes today (before t1),
    scaled by sqrt(window minutes). (z, minutes of history); z NaN with too little history."""
    a = np.searchsorted(s.t, np.datetime64(pd.Timestamp(start)), side="left")
    b = np.searchsorted(s.t, np.datetime64(pd.Timestamp(t1)), side="left")
    oi = s.oi[a:b]
    oi = oi[np.isfinite(oi)]
    d = np.diff(oi)
    if len(d) < min_history or not _fin(doi):
        return math.nan, len(d)
    sigma = 1.4826 * float(np.median(np.abs(d - np.median(d))))
    if sigma <= 0:
        sigma = float(np.mean(np.abs(d)))          # OI that rarely moves: the mean move
    mins = max((pd.Timestamp(t1) - pd.Timestamp(t0)) / MIN, 1.0)
    if sigma <= 0:
        return (math.copysign(math.inf, doi) if doi != 0 else 0.0), len(d)
    return doi / (sigma * math.sqrt(mins)), len(d)


ACTOR = {(1, 1): pz.LONG_BUILD, (-1, 1): pz.SHORT_BUILD, (1, -1): pz.SHORT_COVER, (-1, -1): pz.LONG_UNWIND}
OPENER = {pz.LONG_BUILD: "buyers opened", pz.SHORT_BUILD: "writers opened", pz.SHORT_COVER: "writers covered",
          pz.LONG_UNWIND: "buyers exited"}


def side_of(dp: float, div: float, aggr: float, option: bool, cfg: dict) -> tuple[int, str | None]:
    """Who pushed: +1 buyers, -1 sellers, from the best evidence there is. The aggressor imbalance
    (executed trades) first; for an option, then its IV change (buyers lift IV, writers press it),
    because its premium mostly follows the index through delta; last, the premium itself."""
    c = cfg["oi"]
    if _fin(aggr) and abs(aggr) >= c.get("aggressor_min", 0.1):
        return _sgn(aggr), "aggressor"
    if option and _fin(div) and abs(div) >= c.get("iv_min", 0.0005):
        return _sgn(div), "iv"
    if _fin(dp) and dp != 0:
        return _sgn(dp), "premium"
    return 0, None


def classify(ch: dict, z: float, n_hist: int, right: str, book: dict, aggr: dict, cfg: dict) -> dict:
    """OI class with evidence and confidence.

    OBSERVED: the OI change (its size in robust sd, `z`) and the price x OI quadrant of the premium
    (`quadrant`). INFERRED: who pushed (side_of: aggressor, else IV for an option, else premium)
    and so the class -- new OI with buyers pushing = long build-up, with sellers = short build-up;
    OI falling with buyers = short covering, with sellers = long unwinding -- and its market
    direction: buyers of calls and sellers of puts lean bullish, the rest bearish (a future reads
    like a call). Confidence starts at base_confidence when |z| >= z_min and moves with each other
    piece of evidence (book OBI, aggressor, IV, premium) that agrees or disagrees with that side."""
    c = cfg["oi"]
    option = bool(right)
    quadrant = pz.build_up(ch["dp"], ch["doi"])
    side, source = side_of(ch["dp"], ch["div"], aggr.get("imbalance", math.nan), option, cfg)
    label = ACTOR.get((side, _sgn(ch["doi"])), pz.FLAT)
    direction = side * (-1 if right == "PE" else 1) if label != pz.FLAT else 0
    out = {"label": label, "quadrant": quadrant, "actor": OPENER.get(label), "side_from": source,
           "direction": direction, "certain": False, "confidence": 0.0, "z": z, "checks": {},
           "evidence": {k: ch[k] for k in ("dp", "dp_pct", "doi", "doi_pct", "volume", "fresh", "squared", "div")}}
    if label == pz.FLAT:
        out["why"] = ("no change in OI" if _fin(ch["doi"]) and ch["doi"] == 0 else "no evidence of who pushed"
                      if _fin(ch["doi"]) else "unknown: a snapshot is missing")
        return out
    if not _fin(z):
        out["confidence"] = c["weak_confidence"]
        out["why"] = f"only {n_hist} minutes of OI history (needs {c['min_history']}): uncertain"
        return out
    if abs(z) < c["z_min"]:
        out["confidence"] = c["weak_confidence"]
        out["why"] = f"OI change {z:+.1f} sd, under {c['z_min']:.0f}: uncertain"
        return out
    out["certain"] = True
    conf = c["base_confidence"]
    agree, against = [], []
    ev = (("book", book.get("obi", math.nan)), ("aggressor", aggr.get("imbalance", math.nan)),
          ("iv", ch["div"] if option else math.nan), ("premium", ch["dp"]))
    for name, v in ev:
        if name == source or not _fin(v) or v == 0:
            out["checks"][name] = None
            continue
        ok = _sgn(v) == side
        out["checks"][name] = bool(ok)
        conf += c["agree_bonus"] if ok else -c["disagree_penalty"]
        (agree if ok else against).append(name)
    out["confidence"] = float(min(max(conf, 0.0), 1.0))
    bits = [f"OI {ch['doi']:+,.0f} ({z:+.1f} sd)", f"{OPENER[label]} (from {source})"]
    if quadrant not in (label, pz.FLAT):
        bits.append(f"price x OI says {quadrant}")
    if agree:
        bits.append(" and ".join(agree) + " agree")
    if against:
        bits.append(" and ".join(against) + " disagree")
    out["why"] = "; ".join(bits)
    return out


def bucket(strike: float, right: str, atm: float, step: float, band: int) -> str:
    """ATM: within `band` steps of the strike nearest the forward. ITM/OTM by right."""
    if not (_fin(atm) and _fin(step)) or abs(strike - atm) <= band * step + 1e-9:
        return "ATM"
    below = strike < atm
    return ("ITM" if below else "OTM") if right == "CE" else ("OTM" if below else "ITM")


def ratio(num: float, den: float) -> float:
    return num / den if _fin(num) and _fin(den) and den > 0 else math.nan


def pcr_from(rows: list[tuple[float, str, float]], atm: float, step: float, band: int,
             volumes: list[float] | None = None) -> dict:
    """PCRs over the strikes whose call AND put OI are both known (a side that is not subscribed is
    unknown, not zero), so both sides always cover the same strikes: the OI PCR, the ITM / ATM / OTM
    PCRs (the bucket's puts over the bucket's calls) and, with volumes, the volume PCR. rows:
    (strike, "CE"/"PE", OI). The desktop's oi_engine_detail::paired_pcr is the same rule
    (research/oi/fixtures/engine_formulas.json pins both)."""
    by: dict[float, dict] = {}
    for i, (k, r, oi) in enumerate(rows):
        if _fin(oi):
            by.setdefault(k, {})[r] = (oi, volumes[i] if volumes is not None else math.nan)
    both = {k: v for k, v in by.items() if "CE" in v and "PE" in v}
    out = {"pcr": ratio(sum(v["PE"][0] for v in both.values()), sum(v["CE"][0] for v in both.values())),
           "strikes": len(both)}
    for b in ("ITM", "ATM", "OTM"):
        ce = sum(v["CE"][0] for k, v in both.items() if bucket(k, "CE", atm, step, band) == b)
        pe = sum(v["PE"][0] for k, v in both.items() if bucket(k, "PE", atm, step, band) == b)
        out[f"pcr_{b.lower()}"] = ratio(pe, ce)
    if volumes is not None:
        out["volume_pcr"] = ratio(sum(v["PE"][1] for v in both.values()), sum(v["CE"][1] for v in both.values()))
    return out


def pcr_table(snap: Snap, tau, atm: float, cfg: dict, t0=None) -> dict:
    """pcr_from on the snapshot at tau; with t0 the volume PCR over [t0, tau)."""
    rows = [(s.strike, s.right, s.at("oi", tau)) for s in snap.options]
    vols = [s.vol_between(t0, tau) for s in snap.options] if t0 is not None else None
    return pcr_from(rows, atm, snap.step, cfg["atm_band_steps"], vols)


def b76_gamma(f: float, k: float, years: float, vol: float, rate: float = RATE) -> float:
    """Black-76 gamma per unit of the forward (analytics/greeks.hpp)."""
    if not (f > 0 and k > 0 and years > 0 and vol > 0):
        return math.nan
    sd = vol * math.sqrt(years)
    d1 = (math.log(f / k) + 0.5 * sd * sd) / sd
    return math.exp(-rate * years) * math.exp(-0.5 * d1 * d1) / (math.sqrt(2 * math.pi) * f * sd)


def risk_reversal(snap: "Snap", tau, ref, target: float = 0.25) -> dict:
    """The call with delta nearest +target and the put nearest -target at tau (both with an IV at tau
    and at ref): their IV difference now and at ref, on the SAME two contracts (a sticky-strike
    change). Rising = calls bid against puts. At one strike put-call parity makes the call and put IV
    equal, so only the skew between strikes says anything the forward does not."""
    def pick(right, want):
        best = None
        for s in snap.options:
            if s.right != right:
                continue
            d, iv0, iv1 = s.at("delta", tau), s.at("iv", ref), s.at("iv", tau)
            if _fin(d) and _fin(iv0) and _fin(iv1) and iv0 > 0 and iv1 > 0:
                gap = abs(d - want)
                if best is None or gap < best[0]:
                    best = (gap, s, iv0, iv1, d)
        return best
    c, p = pick("CE", target), pick("PE", -target)
    if c is None or p is None:
        return {"rr": math.nan, "rr_ref": math.nan, "change": math.nan, "call": None, "put": None}
    rr, rr0 = c[3] - p[3], c[2] - p[2]
    return {"rr": rr, "rr_ref": rr0, "change": rr - rr0, "call": c[1].strike, "put": p[1].strike,
            "call_delta": c[4], "put_delta": p[4]}


def parity_forward(quotes: list[tuple[float, float, float]], years: float, rate: float = RATE, n: int = 5) -> dict:
    """analytics/parity_forward.hpp in Python: the median of K + (C - P) e^{rT} over the n strikes
    nearest the strike where |C - P| is smallest. quotes: (strike, call, put), both legs > 0."""
    q = [(k, c, p) for k, c, p in quotes if _fin(k) and k > 0 and _fin(c) and c > 0 and _fin(p) and p > 0]
    if not q or not _fin(years) or years <= 0:
        return {"forward": math.nan, "strikes_used": 0, "anchor": math.nan, "spread": math.nan}
    anchor = min(q, key=lambda x: abs(x[1] - x[2]))[0]
    q = sorted(q, key=lambda x: (abs(x[0] - anchor), x[0]))[:n]
    f = sorted(k + (c - p) * math.exp(rate * years) for k, c, p in q)
    mid = len(f) // 2
    fwd = f[mid] if len(f) % 2 else 0.5 * (f[mid - 1] + f[mid])
    return {"forward": fwd, "strikes_used": len(f), "anchor": anchor, "spread": 0.5 * (f[-1] - f[0])}


def parity_deviation(c: float, p: float, f: float, k: float, years: float, rate: float = RATE) -> float:
    """(C - P) - e^{-rT}(F - K): what one strike misses put-call parity by, on the expiry's forward."""
    if not all(_fin(x) for x in (c, p, f, k, years)):
        return math.nan
    return (c - p) - math.exp(-rate * years) * (f - k)


# ---- price bars, trend and levels -------------------------------------------------------------

def tf_bars(d: pd.DataFrame, tf: int, now: pd.Timestamp | None = None) -> pd.DataFrame:
    """1-minute bars (t = start) -> `tf`-minute bars anchored at 09:15, completed ones only
    (end <= now). Columns t (start), end, open, high, low, close, volume."""
    if d is None or not len(d):
        return pd.DataFrame(columns=["t", "end", "open", "high", "low", "close", "volume"])
    day = d.t.dt.normalize()
    mins = d.t.dt.hour * 60 + d.t.dt.minute - (OPEN.hour * 60 + OPEN.minute)
    key = day + pd.to_timedelta((mins // tf) * tf + OPEN.hour * 60 + OPEN.minute, unit="m")
    g = d.groupby(key, sort=True)
    b = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last(),
                      "volume": g.volume.sum(min_count=1) if "volume" in d else np.nan})
    b.index.name = "t"
    b = b.reset_index()
    b["end"] = b.t + pd.Timedelta(minutes=tf)
    session_end = b.t.dt.normalize() + pd.Timedelta(hours=CLOSE.hour, minutes=CLOSE.minute)
    b["end"] = b[["end"]].assign(cap=session_end).min(axis=1)
    if now is not None:
        b = b[b.end <= now]
    return b.reset_index(drop=True)


def daily_bars(d: pd.DataFrame) -> pd.DataFrame:
    g = d.groupby(d.t.dt.normalize(), sort=True)
    b = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last()})
    b.index.name = "t"
    return b.reset_index()


def ema(x: np.ndarray, n: int) -> np.ndarray:
    return pd.Series(x).ewm(span=n, adjust=False).mean().to_numpy()


def atr(h: np.ndarray, l: np.ndarray, c: np.ndarray, n: int) -> np.ndarray:
    pc = np.r_[c[0], c[:-1]] if len(c) else c
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    return pd.Series(tr).rolling(n, min_periods=n).mean().to_numpy()


def swings(h: np.ndarray, l: np.ndarray, k: int) -> tuple[list[tuple[int, float, int]], list[tuple[int, float, int]]]:
    """Fractal swing highs and lows: (bar, price, bar it is confirmed on = bar + k). The same rule as
    research/mtf/study.py's structure()."""
    hi, lo = [], []
    for j in range(k, len(h) - k):
        if h[j] == h[j - k:j + k + 1].max() and h[j] > h[j - k:j].max():
            hi.append((j, float(h[j]), j + k))
        if l[j] == l[j - k:j + k + 1].min() and l[j] < l[j - k:j].min():
            lo.append((j, float(l[j]), j + k))
    return hi, lo


def structure_series(h: np.ndarray, l: np.ndarray, k: int) -> np.ndarray:
    """+1 higher highs and higher lows, -1 lower highs and lower lows, 0 otherwise (research/mtf)."""
    n = len(h)
    st = np.zeros(n)
    hi, lo = swings(h, l, k)
    sh, sl = [], []
    hi_at = {c: p for _, p, c in hi}
    lo_at = {c: p for _, p, c in lo}
    for i in range(n):
        if i in hi_at:
            sh.append(hi_at[i])
        if i in lo_at:
            sl.append(lo_at[i])
        if len(sh) >= 2 and len(sl) >= 2:
            if sh[-1] > sh[-2] and sl[-1] > sl[-2]:
                st[i] = 1
            elif sh[-1] < sh[-2] and sl[-1] < sl[-2]:
                st[i] = -1
    return st


def trend_label(s: float, cfg: dict) -> str:
    t = cfg["trend"]
    if not _fin(s):
        return "unknown"
    if s >= t["strong"]:
        return "strong bull"
    if s >= t["call"]:
        return "bull"
    if s <= -t["strong"]:
        return "strong bear"
    if s <= -t["call"]:
        return "bear"
    return "neutral"


def trend_score(b: pd.DataFrame, cfg: dict) -> dict:
    """The tested classifier (research/mtf/HYPOTHESES.md) on completed bars: 0.4 x clip((close -
    EMA21) / ATR14, -1, 1) + 0.3 x sign(EMA9 - EMA21) + 0.3 x swing structure."""
    t = cfg["trend"]
    if len(b) < t["atr"] + 1:
        return {"score": math.nan, "label": "unknown", "bars": int(len(b)), "why": f"{len(b)} bars, needs {t['atr'] + 1}"}
    c, h, l = b.close.to_numpy(float), b.high.to_numpy(float), b.low.to_numpy(float)
    ef, es = ema(c, t["ema_fast"]), ema(c, t["ema_slow"])
    a = atr(h, l, c, t["atr"])
    pos = float(np.clip((c[-1] - es[-1]) / a[-1], -1, 1)) if a[-1] > 0 else 0.0
    st = structure_series(h, l, t["fractal_k"])
    s = t["w_pos"] * pos + t["w_ema"] * float(np.sign(ef[-1] - es[-1])) + t["w_struct"] * float(st[-1])
    return {"score": s, "label": trend_label(s, cfg), "pos": pos, "ema": int(np.sign(ef[-1] - es[-1])),
            "structure": int(st[-1]), "close": float(c[-1]), "ema_slow": float(es[-1]), "atr": float(a[-1]),
            "bar_end": _hm(b.end.iloc[-1]) if "end" in b else None, "bars": int(len(b))}


def trend(fut_1m: pd.DataFrame, fut_1d: pd.DataFrame | None, now: pd.Timestamp, cfg: dict) -> dict:
    """Every timeframe's score on the near future, then the reading: lower timeframes against the
    structure timeframe are a PULLBACK while its last swing low (uptrend) / high (downtrend) holds,
    a STRUCTURE BREAK once taken. Never an average."""
    t = cfg["trend"]
    tfs = []
    by = {}
    for tf in t["timeframes"]:
        b = tf_bars(fut_1m, tf, now)
        r = trend_score(b, cfg)
        r["tf"] = f"{tf}m"
        tfs.append(r)
        by[tf] = (r, b)
    if t.get("daily") and fut_1d is not None and len(fut_1d):
        d = fut_1d[fut_1d.t.dt.normalize() < now.normalize()]
        r = trend_score(d.assign(end=d.t + pd.Timedelta(days=1)), cfg)
        r["tf"] = "1d"
        r["bar_end"] = d.t.iloc[-1].strftime("%d-%b") if len(d) else None
        tfs.append(r)
    out = {"tfs": tfs, "note": "research/mtf: none of these beat always-up/down out of sample"}
    stf = t["structure_tf"]
    if stf not in by or not _fin(by[stf][0]["score"]):
        out.update(reading="no higher-timeframe reading yet", state="unknown")
        return out
    hr, hb = by[stf]
    lower = [by[x][0]["score"] for x in t["timeframes"] if x < stf]
    done = fut_1m[fut_1m.t + MIN <= now]
    price = float(done.close.iloc[-1]) if len(done) else math.nan
    hi, lo = swings(hb.high.to_numpy(float), hb.low.to_numpy(float), t["fractal_k"])
    last_lo = lo[-1][1] if lo else math.nan
    last_hi = hi[-1][1] if hi else math.nan
    out.update(structure_tf=f"{stf}m", swing_low=last_lo, swing_high=last_hi, price=price)
    out.update(trend_state(hr["score"], lower, price, last_lo, last_hi, stf, cfg))
    return out


def trend_state(higher: float, lower: list[float], price: float, swing_low: float, swing_high: float, stf: int,
                cfg: dict) -> dict:
    """The reading of the structure timeframe's score against the lower ones'. Lower timeframes that
    point against an established higher-timeframe trend are a PULLBACK while price holds the higher
    timeframe's last swing low (in an uptrend) or swing high (in a downtrend), and a STRUCTURE BREAK
    once price is through it. A score counts only beyond the `call` threshold; the lower
    timeframes' direction is the sign of the sum of their signs (a vote, not an average)."""
    call = cfg["trend"]["call"]
    hdir = _sgn(higher) if _fin(higher) and abs(higher) >= call else 0
    votes = [_sgn(x) for x in lower if _fin(x) and abs(x) >= call]
    ldir = _sgn(sum(votes)) if votes else 0
    word = "up" if ldir > 0 else "down" if ldir < 0 else "mixed"
    if hdir == 0:
        return {"state": "none", "reading": f"no {stf}m trend: lower timeframes {word}"}
    trend_word = "up" if hdir > 0 else "down"
    if ldir == 0 or ldir == hdir:
        return {"state": "aligned",
                "reading": f"{stf}m {trend_word}trend, lower timeframes {'agree' if ldir == hdir else 'mixed'}"}
    level, side = (swing_low, "low") if hdir > 0 else (swing_high, "high")
    broke = _fin(level) and _fin(price) and (price < level if hdir > 0 else price > level)
    if broke:
        return {"state": "structure break",
                "reading": f"structure break: price {price:,.1f} {'below' if hdir > 0 else 'above'} the {stf}m swing {side} {level:,.1f}"}
    return {"state": "pullback",
            "reading": (f"pullback in a {stf}m {trend_word}trend: swing {side} {level:,.1f} holds" if _fin(level)
                        else f"pullback in a {stf}m {trend_word}trend")}


def levels(spot_1m: pd.DataFrame, now: pd.Timestamp, atr15: float, prev: dict, vwap: float, walls: list[dict],
           cfg: dict) -> dict:
    """Dynamic support and resistance in INDEX points, recomputed from the session's bars every pass.

    Candidates: confirmed 5m / 15m fractal swings of today, yesterday's high / low / close, the near
    future's session VWAP less the basis, and the biggest put / call OI strikes. Candidates within
    zone_atr_mult x ATR(15m) merge into one zone. Strength = source base + touches + 2 x rejections
    (each decayed by its age, half-life half_life_min) + 3 x the strike's share of its side's OI.
    A zone breaks on break_bars consecutive 5m closes beyond it by break_atr_mult x ATR, flips once a
    later 1m bar retests it from the new side and closes there, and a break that closes back is
    active again (a failed break)."""
    c = cfg["sr"]
    if not _fin(atr15) or atr15 <= 0 or spot_1m is None or not len(spot_1m):
        return {"support": [], "resistance": [], "broken": [], "atr15": atr15, "why": "no ATR(15m) yet"}
    today = spot_1m[(spot_1m.t >= now.normalize() + pd.Timedelta(hours=9, minutes=15)) & (spot_1m.t < now)]
    cands: list[dict] = []
    for tf, base in ((5, 1.0), (15, 1.5)):
        b = tf_bars(today, tf, now)
        hi, lo = swings(b.high.to_numpy(float), b.low.to_numpy(float), c["fractal_k"])
        for j, p, conf in hi:
            cands.append({"level": p, "src": f"{tf}m swing high", "t": b.end.iloc[conf], "base": base, "role": -1})
        for j, p, conf in lo:
            cands.append({"level": p, "src": f"{tf}m swing low", "t": b.end.iloc[conf], "base": base, "role": 1})
    start = now.normalize() + pd.Timedelta(hours=9, minutes=15)
    for k, name in (("high", "yesterday's high"), ("low", "yesterday's low"), ("close", "yesterday's close")):
        if _fin(prev.get(k)):
            cands.append({"level": float(prev[k]), "src": name, "t": start, "base": 1.0, "role": 0})
    if _fin(vwap):
        cands.append({"level": float(vwap), "src": "VWAP (future, less basis)", "t": now, "base": 1.0, "role": 0})
    for w in walls:
        cands.append({"level": float(w["strike"]), "src": w["src"], "t": start, "base": 3.0 * w["share"],
                      "role": 1 if w["side"] == "put" else -1})
    if not cands:
        return {"support": [], "resistance": [], "broken": [], "atr15": atr15}
    tol = c["zone_atr_mult"] * atr15
    cands.sort(key=lambda x: x["level"])
    zones: list[list[dict]] = []
    for x in cands:
        if zones and x["level"] - zones[-1][-1]["level"] <= tol:
            zones[-1].append(x)
        else:
            zones.append([x])
    b5 = tf_bars(today, 5, now)
    close5 = dict(zip(b5.end, b5.close.to_numpy(float)))
    h1, l1, c1 = today.high.to_numpy(float), today.low.to_numpy(float), today.close.to_numpy(float)
    t1 = today.t.to_numpy()
    spot = float(c1[-1]) if len(c1) else math.nan
    out = []
    for z in zones:
        w = np.array([max(x["base"], 0.1) for x in z])
        lv = float(np.average([x["level"] for x in z], weights=w))
        lo_, hi_ = lv - tol / 2, lv + tol / 2
        formed = min(pd.Timestamp(x["t"]) for x in z)
        # Role at formation: swings say it; the rest by where price stood.
        roles = [x["role"] for x in z if x["role"] != 0]
        i0 = int(np.searchsorted(t1, np.datetime64(formed), side="left"))
        ref_px = float(c1[i0 - 1]) if i0 > 0 else (float(c1[0]) if len(c1) else spot)
        role = _sgn(sum(roles)) if roles and sum(roles) != 0 else (1 if ref_px > lv else -1)
        tt = c["touch_atr_mult"] * atr15
        bt = c["break_atr_mult"] * atr15
        touches = rejections = 0.0
        last_touch = None
        inside = False
        state, broke_at, flip_at = "active", None, None
        run = back = 0
        # One pass in time order over the 1m bars since the zone formed. A touch is a bar reaching the
        # zone (within touch_atr_mult x ATR) after a bar that did not; a rejection is a touch that
        # closes back on the side the zone defends. At each completed 5m bar: break_bars closes
        # beyond the zone by break_atr_mult x ATR break it; after a break, a 1m bar that comes back
        # to the zone and closes on the new side flips it; break_bars 5m closes back behind it undo
        # the break (a failed break: active again).
        for i in range(i0, len(c1)):
            end = pd.Timestamp(t1[i]) + MIN
            near = h1[i] >= lo_ - tt and l1[i] <= hi_ + tt
            wt = 0.5 ** (((now - pd.Timestamp(t1[i])) / MIN) / c["half_life_min"])
            if near:
                if not inside:
                    touches += wt
                last_touch = end
                defend = role if state == "active" else -role if state == "flipped" else 0
                if defend > 0 and l1[i] <= hi_ and c1[i] > hi_:
                    rejections += wt
                elif defend < 0 and h1[i] >= lo_ and c1[i] < lo_:
                    rejections += wt
                if state == "broken" and end > broke_at and ((role < 0 and c1[i] > hi_) or (role > 0 and c1[i] < lo_)):
                    state, flip_at = "flipped", end
            inside = near
            if end in close5 and end > formed:
                cl = close5[end]
                beyond = (role < 0 and cl > hi_ + bt) or (role > 0 and cl < lo_ - bt)
                behind = (role < 0 and cl < lo_) or (role > 0 and cl > hi_)
                run = run + 1 if beyond else 0
                if state == "active":
                    if run >= c["break_bars"]:
                        state, broke_at, back = "broken", end, 0
                else:
                    back = back + 1 if behind else 0
                    if back >= c["break_bars"]:
                        state, broke_at, flip_at, back, run = "active", None, None, 0, 0
        if state == "active" and (now - formed) / MIN <= c["new_min"]:
            state = "new"
        oi_term = sum(3.0 * x.get("base", 0) for x in z if "wall" in x["src"])
        strength = sum(x["base"] for x in z if "wall" not in x["src"]) + touches + 2 * rejections + oi_term
        now_role = role if state in ("active", "new") else -role if state == "flipped" else role
        out.append({"level": round(lv, 2), "zone": [round(lo_, 2), round(hi_, 2)],
                    "sources": sorted({x["src"] for x in z}), "strength": round(float(strength), 2),
                    "first_seen": _hm(formed) if formed >= start else "yesterday", "last_touched": _hm(last_touch),
                    "touches": round(touches, 2), "rejections": round(rejections, 2), "state": state,
                    "broken_at": _hm(broke_at), "flipped_at": _hm(flip_at),
                    "role": "support" if now_role > 0 else "resistance",
                    "distance": round(lv - spot, 2) if _fin(spot) else None})
    sup = [z for z in out if z["state"] != "broken" and z["role"] == "support" and z["level"] <= spot + tol]
    res = [z for z in out if z["state"] != "broken" and z["role"] == "resistance" and z["level"] >= spot - tol]
    brk = [z for z in out if z["state"] == "broken"]
    n = c["max_per_side"]
    pick = lambda zs, rev: sorted(sorted(zs, key=lambda z: -z["strength"])[:n], key=lambda z: z["level"], reverse=rev)  # noqa: E731
    return {"support": pick(sup, True), "resistance": pick(res, False), "broken": pick(brk, False), "atr15": atr15,
            "zone_width": tol, "all": len(out)}


# ---- history -----------------------------------------------------------------------------------

def _read_bars(p: Path) -> pd.DataFrame | None:
    try:
        d = pd.read_csv(p)
    except (OSError, ValueError, pd.errors.ParserError):
        return None
    if "time" not in d or not len(d):
        return None
    d["t"] = pd.to_datetime(d["time"].astype(str).str.slice(0, 19), errors="coerce")
    for k in ("open", "high", "low", "close", "volume"):
        d[k] = pd.to_numeric(d[k], errors="coerce") if k in d else np.nan
    return d.dropna(subset=["t", "close"])[["t", "open", "high", "low", "close", "volume"]]


def load_hist(day: dt.date, underlying: str, roots: list[Path], sessions: int = 5, daily: int = 60) -> dict:
    """Prior sessions' bars of the index and the near future, from the first root that has each day:
    <root>/<spot|fut>/<series>/<1m|1d>/<day>.csv (FYERS candles, laid out like dataset/; the server's
    data/store/fyers, then data/store/tape_bars, then an altair-data candles/ clone) and history.csv
    for daily bars."""
    name = SERIES[underlying]
    out = {}
    for seg in ("spot", "fut"):
        for tf, n in (("1m", sessions), ("1d", daily)):
            frames, got, d = [], 0, day - dt.timedelta(days=1)
            if tf == "1d":
                for r in roots:
                    h = r / seg / name / tf / "history.csv"
                    if h.is_file():
                        x = _read_bars(h)
                        if x is not None:
                            frames.append(x)
                        break
            tries = 0
            while got < n and tries < n * 3:
                tries += 1
                if d.weekday() < 5:
                    for r in roots:
                        p = r / seg / name / tf / f"{d.isoformat()}.csv"
                        if p.is_file():
                            x = _read_bars(p)
                            if x is not None and len(x):
                                frames.append(x)
                                got += 1
                                break
                d -= dt.timedelta(days=1)
            if frames:
                x = pd.concat(frames).drop_duplicates("t", keep="last").sort_values("t")
                if tf == "1d":
                    x["t"] = x.t.dt.normalize()
                    x = x.drop_duplicates("t", keep="last")
                out[f"{seg}_{tf}"] = x[x.t < pd.Timestamp(day)].reset_index(drop=True)
    return out


def load_history(path: Path) -> pd.DataFrame | None:
    try:
        return pd.read_csv(path)
    except (OSError, ValueError, pd.errors.ParserError):
        return None


def history_row(day: dt.date, underlying: str, m: pd.DataFrame, vol: pd.DataFrame | None) -> dict | None:
    """One session's closing near-ATM OI PCR (strikes with both sides) and its realized-vol (15m)
    mean and 90th percentile: the 60-session percentiles read them."""
    snap = Snap(day, m, underlying)
    if snap.now is None:
        return None
    f = snap.spot()
    atm = round(f / snap.step) * snap.step if _fin(f) and _fin(snap.step) else math.nan
    p = pcr_table(snap, snap.now, atm, {"atm_band_steps": 1})
    row = {"day": day.isoformat(), "underlying": underlying, "pcr_close": p["pcr"], "pcr_strikes": p["strikes"],
           "rv15_mean": math.nan, "rv15_p90": math.nan}
    if vol is not None and len(vol):
        v = vol[(vol.underlying == underlying)]
        r = pd.to_numeric(v.get("rv_15m"), errors="coerce").dropna() if "rv_15m" in v else pd.Series(dtype=float)
        if len(r):
            row["rv15_mean"], row["rv15_p90"] = float(r.mean()), float(np.percentile(r, 90))
    return row


def tested(path: Path = TESTED) -> dict[str, dict]:
    """The score's replay test (study_engine.py, primary tests on the TEST sessions) per index:
    {"passes": bool, "sessions": n, "tests": [{"h", "n", "hit", "base", "verdict"}]}; {} without the file."""
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return {}
    if _tested.get("key") != (str(path), mtime):
        try:
            t = pd.read_csv(path)
            t = t[(t.family == "primary") & (t.set == "TEST")]
            out = {}
            for u, g in t.groupby("index"):
                g = g.sort_values("h")
                out[str(u)] = {"passes": bool(g.passes.astype(str).str.lower().eq("true").any()),
                               "sessions": int(pd.to_numeric(g.get("sessions"), errors="coerce").max())
                               if "sessions" in g and pd.to_numeric(g.sessions, errors="coerce").notna().any() else None,
                               "tests": [{"h": int(r.h), "n": int(r.n), "hit": float(r.hit), "base": float(r.B),
                                          "verdict": str(r.verdict)} for r in g.itertuples()]}
        except (OSError, ValueError, KeyError, AttributeError, pd.errors.ParserError):
            out = {}
        _tested.update(key=(str(path), mtime), out=out)
    return _tested["out"]


def status_text(t: dict | None) -> str:
    """What the tab says under the score: its replay result, or that it is untested."""
    if not t or not t.get("tests"):
        return DESCRIPTIVE
    days = f" ({t['sessions']} sessions)" if t.get("sessions") else ""
    each = ", ".join(f"{r['h']}m {100 * r['hit']:.0f}% vs {100 * r['base']:.0f}%" for r in t["tests"] if _fin(r["hit"]))
    # The replay had no order-flow files, so it tested the score without that part; the live score's own
    # test waits for 40 sessions (study_engine.py --flow).
    head = ("replay" if t["passes"] else "no edge in replay") + " without order flow"
    return f"{head}{days}: hit vs always up/down {each}; descriptive, not traded"


def percentile_of(x: float, past: np.ndarray) -> float:
    past = past[np.isfinite(past)]
    if not _fin(x) or not len(past):
        return math.nan
    return float(100.0 * np.mean(past <= x))


# ---- the reading --------------------------------------------------------------------------------

def _vol_row(vol: pd.DataFrame | None, underlying: str, expiry: str | None, now) -> dict:
    if vol is None or not len(vol) or expiry is None:
        return {}
    v = vol[(vol.underlying == underlying) & (vol.expiry.astype(str) == expiry)].copy()
    if not len(v):
        return {}
    v["t"] = pd.to_datetime(v.time.astype(str).str.slice(0, 19), errors="coerce")
    v = v[v.t <= now].sort_values("t")
    if not len(v):
        return {}
    r = v.iloc[-1]
    g = lambda k: float(pd.to_numeric(r.get(k), errors="coerce")) if k in r else math.nan  # noqa: E731
    out = {k: g(k) for k in ("spot", "india_vix", "days_to_expiry", "forward", "atm_strike", "atm_iv", "rv_15m", "rv_60m")}
    out["time"] = _hm(r.t)
    old = v[v.t <= now - 15 * MIN]
    out["forward_15m"] = float(pd.to_numeric(old.iloc[-1].forward, errors="coerce")) if len(old) else math.nan
    return out


def _part(name, raw, s, weight, conf, as_of, why) -> dict:
    """One score part. No score (missing data) = no confidence either."""
    s = float(np.clip(s, -1, 1)) if _fin(s) else math.nan
    conf = float(conf) if _fin(s) and _fin(conf) else math.nan
    return {"name": name, "raw": raw, "direction": _sgn(s), "score": s, "weight": weight, "confidence": conf,
            "contribution": math.nan, "as_of": as_of, "why": why}


def reading(day: dt.date, underlying: str, m: pd.DataFrame, chain: pd.DataFrame | None = None,
            vol: pd.DataFrame | None = None, depth: pd.DataFrame | None = None, flow: pd.DataFrame | None = None,
            hist: dict | None = None, history: pd.DataFrame | None = None, wall: pd.Timestamp | None = None,
            cfg: dict | None = None, open_oi: dict | None = None, open_day: str | None = None) -> dict | None:
    """The engine's reading of one index at the latest snapshot in `m` (live.load_minutes output).
    open_oi: {fyers symbol: (OI, close)} at the last close from the NSE end-of-day file (open_day),
    used for a contract whose tape has no pre-open snapshot (else its "open" changes are unknown)."""
    cfg = cfg or load_config()
    hist = hist or {}
    snap = Snap(day, m, underlying)
    if snap.now is None:
        return None
    for s in snap.options + [x for x in (snap.future,) if x is not None]:
        if _fin(s.at("oi", snap.start)):
            s.open_src = "tape"
        elif open_oi and s.sym in open_oi and s.set_open(snap.start, *map(float, open_oi[s.sym])):
            s.open_src = "NSE close"
    now, refs = snap.now, snap.refs()
    as_of = _hm(now)
    done = now if wall is None else min(now, pd.Timestamp(wall).floor("min"))   # bars ending by `done` are complete
    books = _sides(depth, "time_end", MIN, ["books", "obi1_sum", "obi5_sum", "obi5w_sum", "spread_bps_sum", "ofi5", "ofi5_abs"])
    flows = _sides(flow, "time", pd.Timedelta(0), ["buy_vol", "sell_vol", "unclassified_vol"])
    vr = _vol_row(vol, underlying, snap.expiry, now)
    spot = snap.spot()
    dte = vr.get("days_to_expiry", math.nan)
    if not _fin(dte) and snap.expiry:
        dte = (pd.Timestamp(snap.expiry) + pd.Timedelta(hours=15, minutes=30) - now) / pd.Timedelta(days=1)
    years = dte / 365.0 if _fin(dte) else math.nan
    # The expiry's forward: the median parity forward of the options' mids at this snapshot (the
    # decoder's rule), else vol_1m's, else spot.
    quotes = []
    for k in sorted({s.strike for s in snap.options}):
        ce = next((s for s in snap.options if s.strike == k and s.right == "CE"), None)
        pe = next((s for s in snap.options if s.strike == k and s.right == "PE"), None)
        if ce is not None and pe is not None:
            ic, ip = ce.idx(now), pe.idx(now)
            if ic >= 0 and ip >= 0 and ce.t[ic] == pe.t[ip] and _fin(ce.price[ic]) and _fin(pe.price[ip]):
                quotes.append((k, float(ce.price[ic]), float(pe.price[ip])))
    pf = parity_forward(quotes, years)
    fwd, fsrc = pf["forward"], f"put-call parity, {pf['strikes_used']} strikes"
    if not _fin(fwd):
        fwd, fsrc = vr.get("forward", math.nan), "put-call parity (vol_1m)"
    if not _fin(fwd):
        fwd, fsrc = spot, "spot (no parity forward)"
    step = snap.step
    atm = round(fwd / step) * step if _fin(fwd) and _fin(step) else math.nan
    near_exp = _fin(dte) and dte <= cfg["near_expiry_days"]

    # -- integrity
    stale, missing = [], []
    for s in snap.options + [x for x in (snap.future,) if x is not None]:
        lt = s.last_t(now)
        if lt is None or lt < snap.start:
            missing.append(s.sym)
            continue
        age = (now - (lt + MIN)) / MIN
        if age > cfg["stale_after_min"]:
            stale.append({"sym": s.sym, "age_min": round(float(age), 1)})
    il = snap.index.last_t(now) + MIN if snap.index is not None and snap.index.last_t(now) is not None else None
    fl = snap.future.last_t(now) + MIN if snap.future is not None and snap.future.last_t(now) is not None else None
    unsync = il is not None and fl is not None and abs((il - fl) / MIN) > cfg["sync_tolerance_min"]
    # How old the newest index / future bar is at the wall clock (in market hours; after the close the
    # feed is expected to stop: the age is frozen at the close, and the index's closing ticks after
    # 15:30 count as fresh, so it is never negative).
    feed_age = (max(0.0, (min(pd.Timestamp(wall), snap.end) - snap.last_start) / MIN)
                if wall is not None else math.nan)
    integrity = {"as_of": as_of, "index_at": _hm(il), "future_at": _hm(fl), "unsynchronized": bool(unsync),
                 "feed_age_min": feed_age, "feed_stale": bool(_fin(feed_age) and feed_age > cfg["feed_stale_after_min"]),
                 "stale": sorted(stale, key=lambda x: -x["age_min"])[:20], "stale_n": len(stale),
                 "missing": missing, "options": len(snap.options),
                 "open_from_nse": sum(1 for s in snap.options if s.open_src == "NSE close"),
                 "open_nse_day": open_day if any(s.open_src == "NSE close" for s in snap.options) else None,
                 "open_unknown": [s.sym for s in snap.options if s.open_src is None],
                 "rule": "no update = stale (age shown), never 0 OI; changes are snapshot differences"}
    if unsync:
        integrity["why"] = f"index at {_hm(il)}, future at {_hm(fl)}"

    # -- contracts: classes per window
    contracts = []
    for s in ([snap.future] if snap.future is not None else []) + snap.options:
        row = {"sym": s.sym, "kind": s.kind, "strike": s.strike or None, "right": s.right or None,
               "bucket": bucket(s.strike, s.right, atm, step, cfg["atm_band_steps"]) if s.right else None,
               "last": _hm(lt + MIN) if (lt := s.last_t(now)) is not None and lt >= snap.start else None,
               "open_src": s.open_src, "w": {}}
        for name, t0 in refs.items():
            ch = change(s, t0, now)
            z, nh = doi_z(s, ch["doi"], t0, now, snap.start, cfg["oi"]["min_history"])
            bk = book_of(books, s.sym, t0, now)
            ag = aggressor_of(flows, s.sym, t0, now)
            cl = classify(ch, z, nh, s.right, bk, ag, cfg)
            row["w"][name] = {**{k: ch[k] for k in ("oi", "doi", "doi_pct", "px", "dp", "dp_pct", "volume", "fresh",
                                                     "squared", "div", "delta", "ddelta")},
                              "class": cl["label"], "quadrant": cl["quadrant"], "actor": cl["actor"],
                              "side_from": cl["side_from"], "certain": cl["certain"], "direction": cl["direction"],
                              "confidence": cl["confidence"], "z": cl["z"], "why": cl["why"],
                              "obi": bk["obi"], "aggressor": ag["imbalance"]}
        contracts.append(row)
    near = [c for c in contracts if c["right"] and _fin(atm) and _fin(step)
            and abs(c["strike"] - atm) <= cfg["near_atm_steps"] * step + 1e-9]
    # Every option's OI at each snapshot and its premium now: the desktop moves the buckets and the
    # PCR from here tick by tick (the same rules: oi_engine_detail in desktop/oi_engine_view.hpp).
    chain_rows = [{"sym": s.sym, "strike": s.strike, "right": s.right, "px": s.px_at(now), "open_src": s.open_src,
                   "oi": {"now": s.at("oi", now), **{name: s.at("oi", t0) for name, t0 in refs.items()}}}
                  for s in snap.options]

    # -- accumulation (15m, near ATM). State: one direction holds >= accumulation_share of the
    # confident OI change (|dOI| x confidence) over at least accumulation_min_contracts contracts.
    # Score: the confident net change over ALL near-ATM OI change, sum(dir x conf x |dOI|) /
    # sum(|dOI|), so a few confident contracts among many moving ones, or low confidence, score small.
    acc = {"bull": 0.0, "bear": 0.0, "n": 0, "all": 0.0, "conf_w": 0.0, "w": 0.0}
    for c in near:
        w = c["w"]["15m"]
        if not _fin(w["doi"]):
            continue
        acc["all"] += abs(w["doi"])
        if w["certain"] and w["direction"]:
            acc["bull" if w["direction"] > 0 else "bear"] += abs(w["doi"]) * w["confidence"]
            acc["n"] += 1
            acc["conf_w"] += abs(w["doi"]) * w["confidence"]
            acc["w"] += abs(w["doi"])
    tot = acc["bull"] + acc["bear"]
    acc_share = {"bull": acc["bull"] / tot if tot > 0 else math.nan, "bear": acc["bear"] / tot if tot > 0 else math.nan,
                 "contracts": acc["n"], "contracts_known": sum(1 for c in near if _fin(c["w"]["15m"]["doi"])),
                 "score": (acc["bull"] - acc["bear"]) / acc["all"] if acc["all"] > 0 else math.nan,
                 "confidence": acc["conf_w"] / acc["w"] if acc["w"] > 0 else math.nan}
    share, nmin = cfg["oi"]["accumulation_share"], cfg["oi"].get("accumulation_min_contracts", 2)
    acc_share["state"] = ("no confident OI change" if tot <= 0 else
                          f"{acc['n']} confident contract{'s' if acc['n'] != 1 else ''}: too few" if acc["n"] < nmin else
                          "bullish accumulation" if acc_share["bull"] >= share else
                          "bearish accumulation" if acc_share["bear"] >= share else "mixed")

    # -- buckets
    buckets = {}
    for name in ("prev", "5m", "15m", "open"):
        t0 = refs[name]
        bs = {}
        for b in ("ITM", "ATM", "OTM"):
            for r in ("CE", "PE"):
                cs = [s for s in snap.options if s.right == r and bucket(s.strike, r, atm, step, cfg["atm_band_steps"]) == b]
                chs = [change(s, t0, now) for s in cs]
                oi1 = sum(x["oi"] for x in chs if _fin(x["oi"]))
                pairs = [x for x in chs if _fin(x["oi"]) and _fin(x["oi_ref"])]
                oi0 = sum(x["oi_ref"] for x in pairs)
                d = sum(x["doi"] for x in pairs)
                bks = [book_of(books, s.sym, t0, now) for s in cs]
                ags = [aggressor_of(flows, s.sym, t0, now) for s in cs]
                buy = sum(a["buy"] for a in ags)
                sell = sum(a["sell"] for a in ags)
                bs[f"{b}_{r}"] = {"contracts": len(cs), "known": len(pairs), "oi": oi1, "oi_ref": oi0 if pairs else math.nan,
                                  "doi": d if pairs else math.nan,
                                  "doi_pct": 100 * d / oi0 if pairs and oi0 > 0 else math.nan,
                                  "volume": sum(x["volume"] for x in chs),
                                  "dp_pct": float(np.nanmean([x["dp_pct"] for x in chs])) if any(_fin(x["dp_pct"]) for x in chs) else math.nan,
                                  "div": float(np.nanmean([x["div"] for x in chs])) if any(_fin(x["div"]) for x in chs) else math.nan,
                                  "ddelta": float(np.nanmean([x["ddelta"] for x in chs])) if any(_fin(x["ddelta"]) for x in chs) else math.nan,
                                  "obi": float(np.nanmean([x["obi"] for x in bks])) if any(_fin(x["obi"]) for x in bks) else math.nan,
                                  "aggressor": (buy - sell) / (buy + sell) if buy + sell > 0 else math.nan}
        buckets[name] = bs
    shift = None
    b15 = buckets["15m"]
    tot1 = sum(b15[k]["oi"] for k in b15)
    tot0 = sum(b15[k]["oi_ref"] for k in b15 if _fin(b15[k]["oi_ref"]))
    if tot1 > 0 and tot0 > 0:
        atm1 = 100 * (b15["ATM_CE"]["oi"] + b15["ATM_PE"]["oi"]) / tot1
        atm0 = 100 * (np.nansum([b15["ATM_CE"]["oi_ref"], b15["ATM_PE"]["oi_ref"]])) / tot0
        otm1 = 100 * (b15["OTM_CE"]["oi"] + b15["OTM_PE"]["oi"]) / tot1
        otm0 = 100 * (np.nansum([b15["OTM_CE"]["oi_ref"], b15["OTM_PE"]["oi_ref"]])) / tot0
        shift = {"atm_share": atm1, "atm_share_15m": atm0, "otm_share": otm1, "otm_share_15m": otm0, "flag": None}
        pp = cfg["oi"]["shift_pp"]
        if atm1 - atm0 <= -pp and otm1 - otm0 >= pp:
            shift["flag"] = f"OI moving from ATM to OTM ({atm0:.1f}% -> {atm1:.1f}% ATM in 15m)"
        elif atm1 - atm0 >= pp and otm1 - otm0 <= -pp:
            shift["flag"] = f"OI moving from OTM to ATM ({atm0:.1f}% -> {atm1:.1f}% ATM in 15m)"

    # -- delta-weighted OI and dealer gamma
    dw = {}
    for name in ("15m", "open"):
        t0 = refs[name]
        calls = puts = pos = mkt = 0.0
        for s in snap.options:
            ch = change(s, t0, now)
            if _fin(ch["oi"]) and _fin(ch["delta"]):
                if s.right == "CE":
                    calls += ch["oi"] * ch["delta"]
                else:
                    puts += ch["oi"] * ch["delta"]
            if _fin(ch["doi"]) and _fin(ch["delta_ref"]):
                pos += ch["doi"] * ch["delta_ref"]
            if _fin(ch["oi"]) and _fin(ch["ddelta"]):
                mkt += ch["oi"] * ch["ddelta"]
        dw[name] = {"calls": calls, "puts": puts, "net": calls + puts, "from_positions": pos, "from_market": mkt}
    num = den = cw = allw = 0.0
    for c in contracts:
        if not c["right"]:
            continue
        w = c["w"]["15m"]
        if not (_fin(w["doi"]) and _fin(w["delta"])):
            continue
        x = abs(w["doi"]) * abs(w["delta"])
        allw += x
        if w["certain"] and w["direction"]:
            num += w["direction"] * x * w["confidence"]
            den += x * w["confidence"]
            cw += x
    d_conf = den / cw if cw > 0 else math.nan
    dwoi = {"now": dw.get("open", {}), "15m": dw.get("15m", {}),
            "directional_15m": num / allw if allw > 0 and cw > 0 else math.nan,
            "note": "OI x Black-76 delta (calls +, puts -); who holds it is not observable. directional_15m: "
                    "sum(direction x confidence x |dOI| x |delta|) over confident classes / sum(|dOI| x |delta|) "
                    "over every option (inferred)."}
    gex, by_k = 0.0, []
    for s in snap.options:
        oi, iv = s.at("oi", now), s.at("iv", now)
        g = b76_gamma(fwd, s.strike, years, iv) if _fin(oi) and _fin(iv) else math.nan
        if _fin(g):
            units = oi * g * 0.01 * fwd           # delta change of the open OI for a 1% move, index units
            gex += units
            by_k.append((s.strike, units))
    gamma = {"hedge_per_1pct": gex, "note": GEX_NOTE + "; short gamma: dealers buy rallies and sell dips",
             "top_strikes": [k for k, _ in sorted(by_k, key=lambda x: -x[1])[:3]]}

    # -- PCR family
    pnow = pcr_table(snap, now, atm, cfg, t0=snap.start)
    p15v = pcr_table(snap, now, atm, cfg, t0=refs["15m"])
    pc = {"now": pnow, "volume_15m": p15v.get("volume_pcr")}
    for name in ("prev", "15m", "open"):
        p0 = pcr_table(snap, refs[name], atm, cfg)
        pc[f"change_{name}"] = pnow["pcr"] - p0["pcr"] if _fin(pnow["pcr"]) and _fin(p0["pcr"]) else math.nan
    strikes_pcr = []
    for k in sorted({s.strike for s in snap.options}):
        if _fin(atm) and _fin(step) and abs(k - atm) <= cfg["near_atm_steps"] * step + 1e-9:
            ce = next((s.at("oi", now) for s in snap.options if s.strike == k and s.right == "CE"), math.nan)
            pe = next((s.at("oi", now) for s in snap.options if s.strike == k and s.right == "PE"), math.nan)
            strikes_pcr.append({"strike": k, "pcr": ratio(pe, ce)})
    pc["strikes"] = strikes_pcr
    past = history[(history.underlying == underlying) & (history.day < day.isoformat())] if history is not None and len(history) else None
    pn = cfg["pcr"]
    if past is not None and len(past) >= pn["min_sessions"]:
        pc["percentile"] = percentile_of(pnow["pcr"], past.tail(pn["percentile_sessions"]).pcr_close.to_numpy(float))
        pc["sessions"] = int(min(len(past), pn["percentile_sessions"]))
    else:
        pc["percentile"] = math.nan
        pc["sessions"] = int(len(past)) if past is not None else 0
    dspot15 = spot - snap.spot(refs["15m"]) if _fin(spot) else math.nan
    if _fin(pc["change_15m"]) and _fin(dspot15) and pc["change_15m"] != 0:
        rising = pc["change_15m"] > 0
        up = dspot15 >= 0
        pc["reading"] = ("rising PCR with price up: puts written under the market" if rising and up else
                         "rising PCR with price down: puts bought on the way down" if rising else
                         "falling PCR with price up: calls bought / puts covered" if up else
                         "falling PCR with price down: calls written over the market")
    if _fin(pc["percentile"]) and pc["percentile"] >= pn["extreme_pct"]:
        pc["extreme"] = f"high: {pc['percentile']:.0f}th percentile of {pc['sessions']} sessions"
    elif _fin(pc["percentile"]) and pc["percentile"] <= 100 - pn["extreme_pct"]:
        pc["extreme"] = f"low: {pc['percentile']:.0f}th percentile of {pc['sessions']} sessions"

    # -- put-call parity on the expiry's forward
    par = {"forward": fwd, "forward_source": fsrc, "forward_spread": pf["spread"], "strikes": [], "flags": []}
    if chain is not None and len(chain) and snap.expiry and _fin(years):
        ch = chain[(chain.underlying == underlying) & (chain.expiry.astype(str) == snap.expiry)].copy()
        ch["t"] = pd.to_datetime(ch.time.astype(str).str.slice(0, 19), errors="coerce") - MIN
        ch = ch[ch.t < now]
        ch["price"] = pd.to_numeric(ch.price, errors="coerce")
        ch["strike"] = pd.to_numeric(ch.strike, errors="coerce")
        pz_ = cfg["parity"]
        last_ts = sorted(ch.t.unique())[-pz_["persist_min"]:]
        for k in sorted(ch.strike.dropna().unique()):
            if not (_fin(atm) and _fin(step) and abs(k - atm) <= cfg["near_atm_steps"] * step + 1e-9):
                continue
            devs, tol_ok, why = [], [], set()
            for tt in last_ts:
                r = ch[(ch.t == tt) & (ch.strike == k)]
                ce, pe = r[r.right == "CE"], r[r.right == "PE"]
                if not len(ce) or not len(pe):
                    continue
                c_, p_ = float(ce.price.iloc[-1]), float(pe.price.iloc[-1])
                dev = parity_deviation(c_, p_, fwd, k, years)
                hs = 0.0
                for leg, px in ((ce, c_), (pe, p_)):
                    sym = str(leg.fyers.iloc[-1])
                    bk = book_of(books, sym, tt, tt + MIN)
                    if _fin(bk["spread_bps"]):
                        hs += bk["spread_bps"] / 1e4 * px / 2
                        if bk["spread_bps"] / 100 > pz_["wide_spread_pct"]:
                            why.add("wide spread")
                    else:            # no book this minute: assume fallback_spread_pct of the price
                        hs += max(pz_["tick_rs"], pz_.get("fallback_spread_pct", 0.25) / 100 * px / 2)
                        why.add("spread assumed (no book)")
                    if str(leg.price_from.iloc[-1]) != "mid":
                        why.add("stale leg (last trade, no quote)")
                devs.append(dev)
                tol_ok.append(_fin(dev) and abs(dev) <= hs + pz_["extra_rs"])
            if not devs:
                continue
            row = {"strike": k, "dev": devs[-1], "minutes": len(devs)}
            if len(devs) >= pz_["persist_min"] and not any(tol_ok):
                f15 = vr.get("forward_15m", math.nan)
                if _fin(f15) and abs(fwd - f15) > 0.002 * fwd:
                    why.add("carry/forward moved")
                if unsync:
                    why.add("unsynchronized snapshot")
                row["flag"] = True
                par["flags"].append({"strike": k, "dev": devs[-1], "why": sorted(why) or ["persistent"]})
            par["strikes"].append(row)

    # -- order flow
    fl = {}
    fut = snap.future
    vol_med = math.nan
    if fut is not None:
        f5 = tf_bars(pd.DataFrame({"t": pd.to_datetime(fut.t), "open": fut.open, "high": fut.high, "low": fut.low,
                                   "close": fut.close, "volume": fut.volume})[lambda d: d.t >= snap.start], 5, now)
        if len(f5) > 1:
            vol_med = float(np.nanmedian(f5.volume.to_numpy(float)[-cfg["flow"]["volume_median_bars"] - 1:-1]))
        for name, t0 in (("5m", refs["5m"]), ("15m", refs["15m"])):
            bk, ag = book_of(books, fut.sym, t0, now), aggressor_of(flows, fut.sym, t0, now)
            ch = change(fut, t0, now)
            fl[name] = {"dp": ch["dp"], "volume": ch["volume"], "obi": bk["obi"], "ofi": bk["ofi"], "obi_touch": bk["obi_touch"],
                        "aggressor": ag["imbalance"], "buy_share": ag["buy_share"], "buy": ag["buy"], "sell": ag["sell"]}
        x = fl["5m"]
        a = cfg["flow"]
        vbig = _fin(vol_med) and x["volume"] > vol_med
        if _fin(x["dp"]) and x["dp"] > 0 and _fin(x["buy_share"]) and x["buy_share"] > a["aggressor_share"] and _fin(x["ofi"]) and x["ofi"] > 0 and vbig:
            fl["state"] = "aggressive buying"
        elif _fin(x["dp"]) and x["dp"] < 0 and _fin(x["buy_share"]) and x["buy_share"] < 1 - a["aggressor_share"] and _fin(x["ofi"]) and x["ofi"] < 0 and vbig:
            fl["state"] = "aggressive selling"
        elif not _fin(x["aggressor"]) and not _fin(x["obi"]):
            fl["state"] = "no book or trade-side data"
        else:
            fl["state"] = "balanced"
        fl["volume_median_5m"] = vol_med
    atm_ce = next((s for s in snap.options if s.right == "CE" and s.strike == atm), None)
    atm_pe = next((s for s in snap.options if s.right == "PE" and s.strike == atm), None)
    oc = aggressor_of(flows, atm_ce.sym, refs["5m"], now)["imbalance"] if atm_ce else math.nan
    op = aggressor_of(flows, atm_pe.sym, refs["5m"], now)["imbalance"] if atm_pe else math.nan
    fl["atm_calls_aggressor"], fl["atm_puts_aggressor"] = oc, op

    # -- levels and trend
    spot_1m = None
    if snap.index is not None:
        today_idx = pd.DataFrame({"t": pd.to_datetime(snap.index.t), "open": snap.index.open, "high": snap.index.high,
                                  "low": snap.index.low, "close": snap.index.close, "volume": np.nan})
        today_idx = today_idx[today_idx.t >= snap.start]
        spot_1m = pd.concat([hist.get("spot_1m", pd.DataFrame()), today_idx]).drop_duplicates("t", keep="last").sort_values("t")
    fut_1m = None
    if fut is not None:
        today_f = pd.DataFrame({"t": pd.to_datetime(fut.t), "open": fut.open, "high": fut.high, "low": fut.low,
                                "close": fut.close, "volume": fut.volume})
        today_f = today_f[today_f.t >= snap.start]
        fut_1m = pd.concat([hist.get("fut_1m", pd.DataFrame()), today_f]).drop_duplicates("t", keep="last").sort_values("t")
    atr15 = math.nan
    if spot_1m is not None and len(spot_1m):
        b15 = tf_bars(spot_1m, 15, done)
        if len(b15) > cfg["trend"]["atr"]:
            atr15 = float(atr(b15.high.to_numpy(float), b15.low.to_numpy(float), b15.close.to_numpy(float), cfg["trend"]["atr"])[-1])
    prev = {}
    sd = hist.get("spot_1d")
    if sd is not None and len(sd[sd.t < pd.Timestamp(day)]):
        r = sd[sd.t < pd.Timestamp(day)].iloc[-1]
        prev = {"high": float(r.high), "low": float(r.low), "close": float(r.close), "day": r.t.strftime("%Y-%m-%d")}
    elif spot_1m is not None and len(spot_1m[spot_1m.t < snap.start]):
        y = spot_1m[spot_1m.t < snap.start]
        y = y[y.t.dt.normalize() == y.t.dt.normalize().iloc[-1]]
        prev = {"high": float(y.high.max()), "low": float(y.low.min()), "close": float(y.close.iloc[-1]),
                "day": y.t.iloc[-1].strftime("%Y-%m-%d")}
    vwap = math.nan
    basis = math.nan
    if fut is not None:
        tf_ = pd.DataFrame({"h": fut.high, "l": fut.low, "c": fut.close, "v": fut.volume, "t": pd.to_datetime(fut.t)})
        tf_ = tf_[(tf_.t >= snap.start) & (tf_.t < now) & np.isfinite(tf_.v) & (tf_.v > 0)]
        if len(tf_):
            fv = float(((tf_.h + tf_.l + tf_.c) / 3 * tf_.v).sum() / tf_.v.sum())
            fp = fut.at("close", now)
            basis = fp - spot if _fin(fp) and _fin(spot) else math.nan
            vwap = fv - basis if _fin(basis) else math.nan
    walls = []
    for side, right in (("put", "PE"), ("call", "CE")):
        cs = [(s.strike, s.at("oi", now)) for s in snap.options if s.right == right and _fin(s.at("oi", now))]
        cs = [x for x in cs if (x[0] <= spot if side == "put" else x[0] >= spot)] if _fin(spot) else []
        mx = max((x[1] for x in cs), default=0.0)
        for k, oi in sorted(cs, key=lambda x: -x[1])[:cfg["sr"]["wall_strikes"]]:
            if mx > 0:
                walls.append({"strike": k, "oi": oi, "share": oi / mx, "side": side, "src": f"{side} OI wall"})
    lv = levels(spot_1m, done, atr15, prev, vwap, walls, cfg)
    tr = trend(fut_1m, hist.get("fut_1d"), done, cfg) if fut_1m is not None and len(fut_1m) else {"tfs": [], "reading": "no future bars"}

    # -- the score
    w = dict(cfg["score"]["weights"])
    if near_exp:
        for k in ("oi", "delta", "pcr"):
            w[k] *= cfg["near_expiry_oi_weight"]
    cap = cfg["score"]["oi_pcr_cap"]
    if w["oi"] + w["pcr"] > cap:
        f_ = cap / (w["oi"] + w["pcr"])
        w["oi"] *= f_
        w["pcr"] *= f_
    parts = []
    tf_by = {x["tf"]: x for x in tr.get("tfs", [])}
    sc = [tf_by.get(f"{x}m", {}).get("score", math.nan) for x in cfg["trend"]["score_tfs"]]
    sc = [x for x in sc if _fin(x)]
    s_struct = float(np.mean(sc)) if sc else math.nan
    intr = [x["score"] for x in tr.get("tfs", []) if x["tf"].endswith("m") and _fin(x["score"])]
    agree = float(np.mean([_sgn(x) == _sgn(s_struct) for x in intr])) if intr and _fin(s_struct) else math.nan
    parts.append(_part("structure", {f"{x}m": tf_by.get(f"{x}m", {}).get("score") for x in cfg["trend"]["score_tfs"]},
                       s_struct, w["structure"], agree, tf_by.get("5m", {}).get("bar_end"),
                       f"mean trend score of {', '.join(str(x) + 'm' for x in cfg['trend']['score_tfs'])}; {tr.get('reading', '')}"))
    fut_row = contracts[0] if contracts and contracts[0]["kind"] == "future" else None
    fo = fut_row["w"]["15m"] if fut_row else None
    f_part = fo["direction"] * fo["confidence"] if fo and fo["certain"] else math.nan
    o_part = acc_share["score"]
    vals = [x for x in (f_part, o_part) if _fin(x)]
    s_oi = float(np.mean(vals)) if vals else math.nan
    confs = [x for x in ((fo["confidence"] if fo and fo["certain"] else math.nan), acc_share["confidence"]) if _fin(x)]
    parts.append(_part("oi", {"future_15m": fo["class"] if fo else None, "future_score": f_part,
                              "options_accumulation": acc_share["state"], "options_score": o_part},
                       s_oi, w["oi"], float(np.mean(confs)) if confs else math.nan, as_of,
                       f"future 15m: {fo['class'] if fo else 'none'} ({fo['why'] if fo else ''}); near-ATM options: {acc_share['state']}"))
    sf_parts = {}
    if fut is not None and fl.get("5m"):
        x = fl["5m"]
        comp = [(0.5, x["aggressor"]), (0.3, x["ofi"]), (0.2, x["obi"])]
        comp = [(a_, b_) for a_, b_ in comp if _fin(b_)]
        if comp:
            sf_parts["future"] = sum(a_ * b_ for a_, b_ in comp) / sum(a_ for a_, _ in comp)
    if _fin(oc) and _fin(op):
        sf_parts["atm_options"] = (oc - op) / 2
    s_flow = (0.6 * sf_parts["future"] + 0.4 * sf_parts["atm_options"] if len(sf_parts) == 2
              else next(iter(sf_parts.values())) if sf_parts else math.nan)
    vconf = min(1.0, fl["5m"]["volume"] / vol_med) if fut is not None and fl.get("5m") and _fin(vol_med) and vol_med > 0 else math.nan
    parts.append(_part("flow", {**sf_parts, "state": fl.get("state")}, s_flow, w["flow"], vconf, as_of,
                       f"future 5m: {fl.get('state', 'none')}; aggressor x0.5 + OFI x0.3 + OBI x0.2; ATM calls vs puts bought"
                       if sf_parts else "no book or trade-side data (depth_1m / flow_1m) for this pass"))
    dd = dwoi["directional_15m"]
    parts.append(_part("delta", {"directional_15m": dd, "net_dwoi": dwoi["now"].get("net"),
                                 "from_positions_15m": dwoi["15m"].get("from_positions")},
                       dd, w["delta"], d_conf, as_of, "delta-weighted OI change, side inferred from each class (inferred)"))
    # Premium behaviour net of the index move: the ATM call's and put's premiums are tied to the
    # forward by parity (their difference is the index move), so it is the skew that is read: the
    # 25-delta risk reversal's change over 15m. Volume (the future's 15m volume against 3 x the
    # median 5m bar) is the confidence.
    sc_ = cfg["score"]
    rrv = risk_reversal(snap, now, refs["15m"], sc_.get("rr_delta", 0.25))
    vp = math.tanh(rrv["change"] / sc_.get("rr_scale", 0.01)) if _fin(rrv["change"]) else math.nan
    vf = fl.get("15m", {}).get("volume", math.nan) if fut is not None else math.nan
    parts.append(_part("volume_premium", {"rr_change_15m": rrv["change"], "rr": rrv["rr"], "call_strike": rrv["call"],
                                          "put_strike": rrv["put"], "future_volume_15m": vf}, vp,
                       w["volume_premium"], min(1.0, vf / (3 * vol_med)) if _fin(vf) and _fin(vol_med) and vol_med > 0 else math.nan,
                       as_of, (f"25-delta risk reversal {rrv['rr'] * 100:+.2f} vol pts ({rrv['call']:,.0f} call - "
                               f"{rrv['put']:,.0f} put), {rrv['change'] * 100:+.2f} in 15m: "
                               f"{'calls' if rrv['change'] > 0 else 'puts'} bid against {'puts' if rrv['change'] > 0 else 'calls'}")
                       if _fin(rrv["change"]) else "no IV on both wings 15 minutes apart"))
    s_sr, sr_why = 0.0, "no break or rejection at a level"
    sr_conf = math.nan
    if lv.get("support") or lv.get("resistance") or lv.get("broken"):
        recent = cfg["sr"]["recent_break_min"]
        for z in lv.get("support", []) + lv.get("resistance", []):
            if z["state"] == "flipped" and z["flipped_at"]:
                s_sr, sr_why = (1.0 if z["role"] == "support" else -1.0), f"{z['level']:,.1f} flipped to {z['role']} at {z['flipped_at']}"
                sr_conf = min(1.0, z["strength"] / 5)
        for z in lv.get("broken", []):
            if z["broken_at"] and (now - pd.Timestamp.combine(day, dt.time.fromisoformat(z["broken_at"]))) / MIN <= recent:
                up = _fin(spot) and spot > z["level"]
                s_sr, sr_why = (1.0 if up else -1.0), f"broke {'above' if up else 'below'} {z['level']:,.1f} at {z['broken_at']}"
                sr_conf = min(1.0, z["strength"] / 5)
        if s_sr == 0.0:
            for z, sgn in [(z, 1) for z in lv.get("support", [])[:1]] + [(z, -1) for z in lv.get("resistance", [])[:1]]:
                if z["last_touched"] and (now - pd.Timestamp.combine(day, dt.time.fromisoformat(z["last_touched"]))) / MIN <= 5 \
                        and z["rejections"] > 0:
                    s_sr, sr_why = 0.5 * sgn, f"rejected at {z['role']} {z['level']:,.1f} (last touch {z['last_touched']})"
                    sr_conf = min(1.0, z["strength"] / 5)
    parts.append(_part("sr", {"support": [z["level"] for z in lv.get("support", [])],
                              "resistance": [z["level"] for z in lv.get("resistance", [])]},
                       s_sr if (lv.get("support") or lv.get("resistance") or lv.get("broken")) else math.nan,
                       w["sr"], sr_conf, as_of, sr_why))
    dpcr = pc["change_15m"]
    s_pcr = _sgn(dspot15) * min(1.0, abs(dpcr) / cfg["pcr"]["change_scale"]) if _fin(dpcr) and _fin(dspot15) else math.nan
    parts.append(_part("pcr", {"pcr": pnow["pcr"], "change_15m": dpcr, "percentile": pc["percentile"]}, s_pcr, w["pcr"],
                       min(1.0, pnow["strikes"] / 10) if pnow["strikes"] else math.nan, as_of,
                       pc.get("reading", "PCR change read with price") + " (textbook reading: its sign follows the 15m "
                       "price move, so it is weighted least)" + (f"; {pc['extreme']}" if pc.get("extreme") else "")))
    have = [p for p in parts if _fin(p["score"])]
    wsum = sum(p["weight"] for p in have)
    for p in have:
        p["contribution"] = p["weight"] * p["score"] / wsum if wsum > 0 else math.nan
    S = float(sum(p["contribution"] for p in have)) if have and wsum > 0 else math.nan
    pos = sum(p["contribution"] for p in have if p["contribution"] > 0)
    neg = -sum(p["contribution"] for p in have if p["contribution"] < 0)
    band = "neutral"
    if _fin(S):
        for thr, q in cfg["score"]["bands"]:
            if abs(S) >= thr:
                band = (q + " " if q else "") + ("bullish" if S > 0 else "bearish")
                break
    rv = vr.get("rv_15m", math.nan)
    rvp = past.tail(cfg["pcr"]["percentile_sessions"]) if past is not None else None
    rv_cut = float(np.nanmean(rvp.rv15_p90)) if rvp is not None and len(rvp) >= cfg["score"]["min_rv_sessions"] else math.nan
    uncertain = _fin(rv) and _fin(rv_cut) and rv >= rv_cut
    conflicting = pos > cfg["score"]["conflict"] and neg > cfg["score"]["conflict"]
    sgn = _sgn(S)
    supporting = sorted([p for p in have if _sgn(p["contribution"]) == sgn and sgn != 0], key=lambda p: -abs(p["contribution"]))[:3]
    against = sorted([p for p in have if _sgn(p["contribution"]) == -sgn and sgn != 0], key=lambda p: -abs(p["contribution"]))[:3]
    score = {"value": S, "band": band, "uncertain": bool(uncertain), "conflicting": bool(conflicting),
             "positive": pos, "negative": neg, "rv_15m": rv, "rv_cut": rv_cut,
             "label": ("high volatility: uncertain" if uncertain else "conflicting" if conflicting else band),
             "parts": parts, "missing": [p["name"] for p in parts if not _fin(p["score"])],
             "supporting": [p["name"] for p in supporting], "against": [p["name"] for p in against],
             "status": status_text(tested().get(underlying)), "tested": tested().get(underlying),
             "near_expiry": bool(near_exp), "weights": w}

    overview = {"spot": spot, "future": fut.at("close", now) if fut is not None else math.nan, "basis": basis,
                "forward": fwd, "forward_source": fsrc, "carry": math.log(fwd / spot) / years if _fin(fwd) and _fin(spot) and spot > 0 and _fin(years) and years > 0 else math.nan,
                "vix": vr.get("india_vix", math.nan), "atm_iv": vr.get("atm_iv", math.nan), "rv_15m": rv,
                "days_to_expiry": dte, "expiry": snap.expiry, "atm": atm, "step": step,
                "change_open": spot - snap.spot(snap.start) if _fin(spot) else math.nan, "vwap": vwap, "prev": prev,
                "trend": tr.get("reading"), "flow": fl.get("state")}
    return {"as_of": as_of, "integrity": integrity, "overview": overview, "trend": tr, "levels": lv,
            "oi": {"contracts": [c for c in contracts if not c["right"]] + near, "accumulation": acc_share,
                   "buckets": buckets, "shift": shift, "chain": chain_rows, "band": cfg["atm_band_steps"]},
            "dwoi": dwoi, "gamma": gamma, "pcr": pc, "parity": par, "flow": fl, "score": score}
