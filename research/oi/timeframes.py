"""research/oi/timeframes.py -- option-selling trades across holding periods, with and without OI.

One definition of the trade for research/oi/study_timeframes.py (the pre-registered test,
HYPOTHESES_TIMEFRAMES.md) and ops/linux/chsim.py (Simulator > Backtest, oi_options). Pure Python
(csv, gzip): the Simulator needs nothing extra.

Prices come from results/paths_daily.csv.gz (research/oi/option_paths.py), the OI readings from
results/signals_daily.csv.gz and results/flows_daily.csv.gz. Decided on the evening of t, entered at
the open of t+1, out at the close of session N (t+1 = 1) or at expiry; one position at a time.
"""
from __future__ import annotations

import csv
import gzip
import math
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
LOT = {"NIFTY": 65, "BANKNIFTY": 30}
HOLDS = ("1", "2", "3", "5", "E")
STRUCTURES = ("straddle", "strangle", "put", "call", "signal")
SIGNALS = ("P1", "P2", "P3", "P4", "P5", "F1", "O1", "O2", "O3", "O4", "T1", "T2", "C1")
FLAGS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")
BUILDS = {"long_build": "long build-up", "short_build": "short build-up",
          "short_cover": "short covering", "long_unwind": "long unwinding"}
STRIKES = ("open", "close")       # picked at the open of t+1 (variant B) or the close of t (pre-registered A)
LEGS = {"close": {"straddle": ("ac", "ap"), "strangle": ("oc", "op"), "put": ("ap",), "call": ("ac",),
                  "up": ("ap",), "down": ("ac",)},
        "open": {"straddle": ("bc", "bp"), "strangle": ("sc", "sp"), "put": ("bp",), "call": ("bc",),
                 "up": ("bp",), "down": ("bc",)}}
RIGHT = {"ac": "CE", "ap": "PE", "oc": "CE", "op": "PE", "bc": "CE", "bp": "PE", "sc": "CE", "sp": "PE"}


def table(name: str, folder: Path = RESULTS) -> dict[tuple[str, str], dict]:
    """(evening, index) -> row of <folder>/<name>.csv.gz."""
    with gzip.open(folder / f"{name}.csv.gz", "rt", newline="") as f:
        return {(r["day"], r["symbol"]): r for r in csv.DictReader(f)}


def num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def cond_held(cond: str, sig: dict, flows: dict | None) -> bool | None:
    """Whether the evening's OI condition held; None when it is not known (warm-up, no reading)."""
    if cond in BUILDS:
        b = sig.get("fut_build") or ""
        return (b == BUILDS[cond]) if b else None
    if cond in FLAGS:
        v = num((flows or {}).get(cond))
        return None if v is None else v > 0
    if cond[-1:] in ("+", "-") and cond[:-1] in SIGNALS:
        v = num(sig.get(cond[:-1]))
        return None if v is None else (v > 0 if cond.endswith("+") else v < 0)
    raise ValueError(f"cond {cond!r}: use A0-A6, {', '.join(BUILDS)}, or a signal and a sign (F1+, O2-)")


def charges(o: float, x: float, lot: int, settled: bool, slip: float = 1.0) -> float:
    """Charges per unit for selling one leg at o and (unless it settles) buying it back at x.
    research/s1_straddle rates (2026): slippage 0.25% (>= 0.10 pt) a side, STT 0.15% of the sell
    premium, exchange 0.03503% a side, SEBI Rs 10/crore, stamp 0.003% on buys, Rs 20 an order, GST 18%."""
    def sl(p: float) -> float:
        return max(0.0025 * p, 0.10) * slip
    c, exch, sebi, brok = sl(o) + 0.0015 * o, 0.0003503 * o, 1e-6 * o, 20.0 / lot
    if not settled:
        c += sl(x) + 0.00003 * x
        exch += 0.0003503 * x
        sebi += 1e-6 * x
        brok += 20.0 / lot
    return c + exch + sebi + brok + 0.18 * (brok + exch + sebi)


def check(structure: str, hold: str, cond: str, when: str, signal: str, strikes: str = "close") -> None:
    if strikes not in STRIKES:
        raise ValueError(f"strikes {strikes!r}: use open (picked at the open) or close (the evening before)")
    if structure not in STRUCTURES:
        raise ValueError(f"structure {structure!r}: use {', '.join(STRUCTURES)}")
    if hold not in HOLDS:
        raise ValueError(f"hold {hold!r}: use {', '.join(HOLDS)} (sessions, or E for expiry)")
    if when not in ("all", "only", "skip"):
        raise ValueError("when: all, only or skip")
    if structure == "signal" and signal not in SIGNALS:
        raise ValueError(f"signal {signal!r}: use one of {', '.join(SIGNALS)}")
    if when != "all":
        cond_held(cond, {}, {})                       # unknown names fail before the run


def positions(paths: dict, sigs: dict, flows: dict, under: str, structure: str, hold: str,
              cond: str = "A0", when: str = "all", signal: str = "F1", slip: float = 1.0,
              d0: str = "", d1: str = "9999-12-31", strikes: str = "close") -> tuple[list[dict], list[str]]:
    """Every position of one rule for evenings d0..d1, oldest first, and the days it could not trade.
    A position: evening, entry/exit day, legs, settled, gross/costs/net in rupees for one lot (costs_2x
    with double slippage), ret = net points / F, and why it was taken. strikes: picked at the close of t
    (the pre-registered run A) or at the open of t+1 (variant B)."""
    check(structure, hold, cond, when, signal, strikes)
    legs_of = LEGS[strikes]
    lot = LOT[under]
    rows = sorted((r for (ev, sym), r in paths.items() if sym == under and d0 <= ev <= d1), key=lambda r: r["day"])
    out: list[dict] = []
    skipped: list[str] = []
    last_exit = ""
    for r in rows:
        ev = r["day"]
        entry_day = r["d1"]
        if not entry_day or entry_day <= last_exit:
            continue
        sig, fl = sigs.get((ev, under), {}), flows.get((ev, under))
        why = "every day"
        if when != "all":
            held = cond_held(cond, sig, fl)
            if held is None:
                skipped.append(f"{ev}: no {cond} reading")
                continue
            if (when == "only") != held:
                continue
            why = f"{cond} {'held' if held else 'not held'} on {ev}"
        if structure == "signal":
            s = num(sig.get(signal))
            if s is None:
                skipped.append(f"{ev}: no {signal} reading")
                continue
            if s == 0:
                continue
            legs = legs_of["up" if s > 0 else "down"]
            why = f"{signal} {'up' if s > 0 else 'down'} on {ev}" + ("" if when == "all" else f"; {why}")
        else:
            legs = legs_of[structure]
        n_exp = num(r["n_exp"])
        if hold == "E":
            if n_exp is None:
                skipped.append(f"{ev}: expiry {r['expiry']} after the last file")
                continue
            k, settled, exit_day = int(n_exp), True, r["expiry"]
        else:
            k = int(hold)
            settled = n_exp is not None and n_exp <= k
            k = int(n_exp) if settled else k
            exit_day = r.get(f"d{k}", "") if k <= 5 else ""
            if settled:
                exit_day = r["expiry"]
            if not exit_day:
                skipped.append(f"{ev}: session {k} after the last file")
                continue
        final = num(r["final"])
        lg, bad = [], ""
        for leg in legs:
            strike, o = num(r[f"{leg}_k"]), num(r[f"{leg}_o1"])
            if strike is None or o is None:
                bad = f"no open for the {RIGHT[leg]} at t+1"
                break
            if settled:
                if final is None:
                    bad = "no final settlement"
                    break
                x = max(final - strike, 0.0) if RIGHT[leg] == "CE" else max(strike - final, 0.0)
            else:
                x = num(r.get(f"{leg}_c{k}"))
                if x is None:
                    bad = f"no price for the {RIGHT[leg]} at session {k}"
                    break
            lg.append({"label": f"{under} {strike:g} {RIGHT[leg]} {r['expiry']}", "right": RIGHT[leg],
                       "strike": strike, "entry": o, "exit": x,
                       "costs": charges(o, x, lot, settled, slip) * lot,
                       "costs_2x": charges(o, x, lot, settled, 2.0 * slip) * lot})
        if bad:
            skipped.append(f"{ev}: {bad}")
            continue
        gross = sum((x["entry"] - x["exit"]) * lot for x in lg)
        costs = sum(x["costs"] for x in lg)
        F = num(r["F"]) or 1.0
        out.append({"day": ev, "entry_day": entry_day, "exit_day": exit_day, "legs": lg, "settled": settled,
                    "gross": gross, "costs": costs, "net": gross - costs,
                    "net_2x": gross - sum(x["costs_2x"] for x in lg),
                    "ret": (gross - costs) / lot / F,
                    "why": f"{why}; hold {hold}; strikes at the {'open' if strikes == 'open' else 'close the evening before'}"})
        last_exit = exit_day
    return out, skipped
