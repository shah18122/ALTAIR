"""research/oi/trades.py -- the option-selling trade ideas: one definition of each rule for the
backtest (study_trades.py, HYPOTHESES_TRADES.md) and the OI live tab (trade_idea.py).

Sell only: every leg is sold to open. Strikes are picked at the open of the entry session among the
listed strikes of the contract; the inputs are known on the evening before, except the open itself.
Costs: research/oi/timeframes.py charges() (2026 rates).
"""
from __future__ import annotations

import math

import numpy as np

STRUCTURES = ("straddle", "strangle", "walls", "ema", "put", "call", "straddle_ivrv", "strangle_ivrv")
STOPS = {"none": None, "2x": 2.0}
HOLDS = ("1", "E")
NAMES = {
    "straddle": "ATM straddle",
    "strangle": "1-sd strangle",
    "walls": "strangle at the biggest OI walls",
    "ema": "ATM put if EMA 9 > EMA 21, else ATM call",
    "put": "ATM put",
    "call": "ATM call",
    "straddle_ivrv": "ATM straddle, only when IV >= RV",
    "strangle_ivrv": "1-sd strangle, only when IV >= RV",
}


def _fin(x) -> bool:
    return x is not None and math.isfinite(x)


def ema_sign(closes, fast: int = 9, slow: int = 21) -> np.ndarray:
    """+1 / 0 / -1 per close: EMA(fast) against EMA(slow) (pandas ewm span, adjust False: engine.py)."""
    import pandas as pd
    c = pd.Series(np.asarray(closes, float))
    return np.sign(c.ewm(span=fast, adjust=False).mean() - c.ewm(span=slow, adjust=False).mean()).to_numpy()


def at_open(strikes, so: float, mv: float) -> tuple[float, float, float]:
    """The listed strikes at the open so: ATM (nearest so), and the strikes above / below so nearest
    so x e^(+/-mv) (option_paths.at_open, the same rule on a list of strikes)."""
    k = np.sort(np.asarray(strikes, float))
    if not len(k) or not _fin(so):
        return math.nan, math.nan, math.nan
    up, dn = k[k > so], k[k < so]
    ok = _fin(mv)
    return (float(k[np.abs(k - so).argmin()]),
            float(up[np.abs(up - so * math.exp(mv)).argmin()]) if ok and len(up) else math.nan,
            float(dn[np.abs(dn - so * math.exp(-mv)).argmin()]) if ok and len(dn) else math.nan)


def wall(oi: dict[float, float], so: float, right: str) -> float:
    """The strike beyond the open holding the most OI: calls above so, puts below; a tie goes to the
    strike nearer so. NaN when no strike beyond the open has OI."""
    side = 1 if right == "CE" else -1
    c = [(v, -abs(k - so), k) for k, v in oi.items() if (k - so) * side > 0 and _fin(v) and v > 0]
    return max(c)[2] if c else math.nan


def legs(structure: str, so: float, strikes, mv: float, call_oi: dict[float, float], put_oi: dict[float, float],
         ema: float, iv: float, rv: float) -> list[tuple[str, float]] | None:
    """The legs the rule sells at the open so, or None when it does not trade today. mv: one standard
    deviation to expiry (log); call_oi / put_oi: OI per strike at the evening's close; ema: +1 / -1
    from ema_sign; iv, rv: the evening's ATM implied vol and the realized-vol forecast of the hold."""
    if structure not in STRUCTURES:
        raise ValueError(f"structure {structure!r}: use {', '.join(STRUCTURES)}")
    base = structure.removesuffix("_ivrv")
    if base != structure and not (_fin(iv) and _fin(rv) and iv >= rv):
        return None
    atm, up, dn = at_open(strikes, so, mv)
    if base == "straddle":
        k = [("CE", atm), ("PE", atm)]
    elif base == "strangle":
        k = [("CE", up), ("PE", dn)]
    elif base == "walls":
        k = [("CE", wall(call_oi, so, "CE")), ("PE", wall(put_oi, so, "PE"))]
    elif base == "ema":
        if not _fin(ema) or ema == 0:
            return None
        k = [("PE" if ema > 0 else "CE", atm)]
    else:
        k = [("PE" if base == "put" else "CE", atm)]
    return k if all(_fin(x) for _, x in k) else None


def stop_fill(stop: float, o: float, h: float, entry_session: bool) -> float | None:
    """What a per-leg stop buys back at in one bar (a day or a minute), or None when it was not
    reached. After the entry bar an open at or above the stop fills at that open (a gap); otherwise a
    high at or above it fills at the stop."""
    if not (_fin(h) and h > 0):
        return None
    if not entry_session and _fin(o) and o >= stop:
        return float(o)
    return float(stop) if h >= stop else None


def rule_text(structure: str, stop: str, hold: str, min_left: int = 0) -> str:
    """The rule in words, as the OI live tab shows it. min_left: how many sessions must be left to expiry
    after the entry day (0 = trades every day)."""
    s = f"Sell the {NAMES[structure]} at the open"
    s += ", buy back at the close" if hold == "1" else ", hold to expiry"
    s += "" if STOPS[stop] is None else f"; stop each leg at {STOPS[stop]:g}x its price"
    return s + {0: "", 2: "; not on expiry day or the day before"}[min_left]
