#!/usr/bin/env python3
"""ops/linux/chsim.py -- backtests straight from the ClickHouse library (timeline_1m).

The desktop's Simulator > Backtest tab runs this. Every bar comes from altair.timeline_1m
(datalib.py): FYERS candles and FYERS option-chain bars first, the recorder's own bars
where FYERS has none. A day without the data a strategy needs is skipped and listed with
the reason, never filled from another source.

    ops/linux/chsim.py strategies                       # the strategies and their settings (JSON)
    ops/linux/chsim.py run --strategy orb --under NIFTY --from 2024-01-01 --to 2026-12-09
    ops/linux/chsim.py run --strategy straddle_sell --under BANKNIFTY --params entry=09:20,sl_pct=30
    ops/linux/chsim.py days --under NIFTY               # which days have what (one line each)
    ops/linux/chsim.py run --strategy oi_straddle --under NIFTY --params cond=A0,when=skip
    ops/linux/chsim.py run --strategy oi_options --under NIFTY --params structure=strangle,hold=E

The oi_* strategies are the OI study's rules (research/oi): daily, from the evening's OI
reading to the next session's open and close, priced from NSE's daily F&O files 2019 on
(research/oi/results, no ClickHouse needed).

Output: data/live/chsim/runs/<stamp>_<strategy>_<under>/{summary.json,trades.csv,days.csv}
and data/live/chsim/latest.txt (that folder). Costs: config/charges.toml schedule 2 rates
(as research/strategy/option_sessions.py), one lot of today's size, fills at the bar's
close (+ a half-spread on options). Intraday only: flat by the exit time.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now  # noqa: E402
from tsdb import DB, ClickHouse, quote  # noqa: E402

OUT = ROOT / "data" / "live" / "chsim"
LOT = {"BANKNIFTY": 30, "NIFTY": 65}
HALF_SPREAD = {"BANKNIFTY": 1.0, "NIFTY": 0.25}           # rupees per unit per option fill (assumed)
STT_SELL, EXCH, STAMP_BUY, GST, BROKER = 0.0015, 0.0003503, 0.00003, 0.18, 20.0
FUT_COST_BP = 3.5                                         # one side of a futures trade
SPOT = {"NIFTY": "NSE:NIFTY50-INDEX", "BANKNIFTY": "NSE:NIFTYBANK-INDEX"}
FUT = {"NIFTY": "NSE:NIFTY-FUT1", "BANKNIFTY": "NSE:BANKNIFTY-FUT1"}
STEP = {"NIFTY": 50, "BANKNIFTY": 100}

STRATEGIES = {
    "orb": {"what": "Opening-range breakout on the future: buy above / sell below the first N minutes, "
                    "stop at the other side, target R x range, flat at exit.",
            "params": {"range_min": 15, "target_r": 2.0, "exit": "15:20"}},
    "ma_cross": {"what": "Fast/slow moving average of N-minute closes on the future, long or short, flat at exit.",
                 "params": {"tf": 5, "fast": 9, "slow": 21, "exit": "15:20"}},
    "straddle_sell": {"what": "Sell the ATM call and put of the nearest expiry at entry, stop each leg at "
                              "+sl_pct of its premium, buy back at exit.",
                      "params": {"entry": "09:20", "exit": "15:20", "sl_pct": 30.0}},
    "strangle_sell": {"what": "Sell the call and put `otm` strikes out of the money, nearest expiry, stop each "
                              "leg at +sl_pct, buy back at exit.",
                      "params": {"entry": "09:20", "exit": "15:20", "sl_pct": 50.0, "otm": 4}},
    "oi_direction": {"what": "OI rule: the next session open to close, long or short as one OI signal of the evening "
                             "before says (research/oi/HYPOTHESES.md: P1-P5 participants, F1 futures build, O1-O4 "
                             "options, T1-T2 trapped, C1 all of them). on=spot is the study's measure, on=fut the "
                             "near future's NSE open and close. cost_bp a trade. Daily, 2019 on.",
                     "params": {"signal": "F1", "on": "spot", "cost_bp": 4.0}},
    "oi_option_side": {"what": "OI rule: sell the next session's ATM put when the signal points up, the ATM call when "
                               "it points down; NSE open to close; cost cost_pct of the premium + cost_pts a leg "
                               "(auto: 1 NIFTY, 3 BANKNIFTY, as the study). Daily, 2019 on.",
                       "params": {"signal": "F1", "cost_pct": 1.25, "cost_pts": "auto"}},
    "oi_straddle": {"what": "OI rule: sell the next session's ATM call and put, NSE open to close, every day "
                            "(when=all), only after the condition (only) or skipping it (skip). cond: A0-A6 abnormal "
                            "flags, long_build, short_build, short_cover, long_unwind, or a signal and a sign "
                            "(F1+, O2-). Daily, 2019 on.",
                    "params": {"cond": "A0", "when": "skip", "cost_pct": 1.25, "cost_pts": "auto"}},
    "oi_options": {"what": "Option selling by holding period (research/oi/HYPOTHESES_TIMEFRAMES.md): sell at the next "
                           "session's open, NIFTY weekly / BANKNIFTY monthly. structure: straddle, strangle (1 sd), "
                           "put, call, signal (put if the signal is up, call if down). hold: 1, 2, 3, 5 sessions or "
                           "E (expiry). strikes: open (picked at the open) or close (the evening before). when/cond "
                           "as oi_straddle. slip 1 = 0.25% a side; 2026 charges. Daily, 2019 on.",
                   "params": {"structure": "straddle", "hold": "1", "strikes": "open", "cond": "A0", "when": "all",
                              "signal": "F1", "slip": 1.0}},
}

# OI rules: research/oi/results -- signals_daily (the evening's signals and futures build), flows_daily
# (abnormal flags A0-A6) and legs_daily (the next session's prices, research/oi/sim_legs.py).
OI_DIR = ROOT / "research" / "oi" / "results"
OI_FROM = "2019-02-01"                                    # the study's warm-up month ends here
OI_SPLIT = "2022-12-31"                                   # dev to here, holdout after (by evening)
OI_SIGNALS = ("P1", "P2", "P3", "P4", "P5", "F1", "O1", "O2", "O3", "O4", "T1", "T2", "C1")
OI_FLAGS = ("A0", "A1", "A2", "A3", "A4", "A5", "A6")
OI_BUILDS = {"long_build": "long build-up", "short_build": "short build-up",
             "short_cover": "short covering", "long_unwind": "long unwinding"}
OI_COST_PTS = {"NIFTY": 1.0, "BANKNIFTY": 3.0}           # the study's fixed cost a leg, points


def hm(t: str) -> int:
    return int(t[:2]) * 60 + int(t[3:5])


# ---- data -------------------------------------------------------------------------------

class Data:
    def __init__(self, ch: ClickHouse) -> None:
        self.ch = ch

    def rows(self, sql: str) -> list[dict]:
        return list(csv.DictReader(io.StringIO(self.ch.q(sql + " FORMAT CSVWithNames"))))

    def bars(self, sym: str, d0: str, d1: str) -> dict[str, list[tuple]]:
        """day -> [(minute, open, high, low, close)] of one symbol."""
        out: dict[str, list[tuple]] = {}
        for r in self.rows(f"SELECT day, toHour(time) * 60 + toMinute(time) AS m, open, high, low, close "
                           f"FROM {DB}.timeline_1m WHERE fyers = {quote(sym)} AND day BETWEEN toDate({quote(d0)}) "
                           f"AND toDate({quote(d1)}) ORDER BY time"):
            out.setdefault(r["day"], []).append((int(r["m"]), float(r["open"]), float(r["high"]),
                                                 float(r["low"]), float(r["close"])))
        return out

    def options(self, under: str, day: str) -> dict[str, dict]:
        """Every option of the day's nearest expiry (expiry >= day): fyers -> {right, strike, bars{m: (o,h,l,c)}}."""
        exp = self.ch.q(f"SELECT min(expiry) FROM {DB}.timeline_1m WHERE day = toDate({quote(day)}) "
                        f"AND underlying = {quote(under)} AND kind IN ('call', 'put') AND expiry >= {quote(day)}").strip()
        if not exp:
            return {}
        out: dict[str, dict] = {}
        for r in self.rows(f"SELECT fyers, kind, strike, toHour(time) * 60 + toMinute(time) AS m, open, high, low, close "
                           f"FROM {DB}.timeline_1m WHERE day = toDate({quote(day)}) AND underlying = {quote(under)} "
                           f"AND kind IN ('call', 'put') AND expiry = {quote(exp)} ORDER BY time"):
            o = out.setdefault(r["fyers"], {"right": r["kind"], "strike": float(r["strike"]), "expiry": exp, "bars": {}})
            o["bars"][int(r["m"])] = (float(r["open"]), float(r["high"]), float(r["low"]), float(r["close"]))
        return out


# ---- costs ------------------------------------------------------------------------------

def opt_costs(sell: float, buy: float, lot: int, hs: float) -> float:
    prem_s, prem_b = sell * lot, buy * lot
    exch = EXCH * (prem_s + prem_b)
    return STT_SELL * prem_s + exch + STAMP_BUY * prem_b + GST * (exch + 2 * BROKER) + 2 * BROKER + 2 * hs * lot


def fut_costs(entry: float, exit_: float, lot: int) -> float:
    return FUT_COST_BP / 1e4 * (entry + exit_) * lot


# ---- strategies (one day each; return trades and a note) ----------------------------------

def run_orb(bars: list[tuple], p: dict, under: str, sym: str) -> list[dict]:
    n, ex = int(p["range_min"]), hm(str(p["exit"]))
    first = [b for b in bars if b[0] < 555 + n]
    rest = [b for b in bars if 555 + n <= b[0] <= ex]
    if len(first) < max(1, n // 2) or not rest:
        return []
    hi, lo = max(b[2] for b in first), min(b[3] for b in first)
    rng = hi - lo
    if rng <= 0:
        return []
    pos, entry, et, stop, tgt = 0, 0.0, 0, 0.0, 0.0
    for m, o, h, l, c in rest:
        if pos == 0:
            if h > hi:
                pos, entry, et, stop, tgt = 1, max(hi, o), m, lo, max(hi, o) + p["target_r"] * rng
            elif l < lo:
                pos, entry, et, stop, tgt = -1, min(lo, o), m, hi, min(lo, o) - p["target_r"] * rng
            else:
                continue
        if pos == 1 and (l <= stop or h >= tgt):
            return [trade(sym, pos, et, entry, m, stop if l <= stop else tgt, LOT[under], "stop" if l <= stop else "target")]
        if pos == -1 and (h >= stop or l <= tgt):
            return [trade(sym, pos, et, entry, m, stop if h >= stop else tgt, LOT[under], "stop" if h >= stop else "target")]
    if pos:
        return [trade(sym, pos, et, entry, rest[-1][0], rest[-1][4], LOT[under], "exit time")]
    return []


def run_ma(bars: list[tuple], p: dict, under: str, sym: str) -> list[dict]:
    tf, f, s, ex = int(p["tf"]), int(p["fast"]), int(p["slow"]), hm(str(p["exit"]))
    agg: dict[int, tuple] = {}
    for m, o, h, l, c in bars:
        k = (m - 555) // tf
        agg[k] = (m, c) if k not in agg else (m, c)
    closes = [agg[k] for k in sorted(agg)]
    trades, pos, entry, et = [], 0, 0.0, 0
    for i in range(s, len(closes)):
        m, c = closes[i]
        if m > ex:
            break
        fa = sum(x[1] for x in closes[i - f + 1:i + 1]) / f
        sa = sum(x[1] for x in closes[i - s + 1:i + 1]) / s
        want = 1 if fa > sa else -1
        if want != pos:
            if pos:
                trades.append(trade(sym, pos, et, entry, m, c, LOT[under], "cross"))
            pos, entry, et = want, c, m
    if pos:
        last = [x for x in closes if x[0] <= ex][-1]
        trades.append(trade(sym, pos, et, entry, last[0], last[1], LOT[under], "exit time"))
    return trades


def trade(sym: str, side: int, et: int, entry: float, xt: int, exit_: float, lot: int, why: str) -> dict:
    gross = side * (exit_ - entry) * lot
    cost = fut_costs(entry, exit_, lot)
    return {"symbol": sym, "side": "long" if side > 0 else "short", "entry_time": mm(et), "entry": round(entry, 2),
            "exit_time": mm(xt), "exit": round(exit_, 2), "qty": lot, "gross": round(gross, 2),
            "costs": round(cost, 2), "net": round(gross - cost, 2), "why": why}


def mm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def price_at(bars: dict[int, tuple], m: int, back: int = 5) -> float | None:
    for k in range(m, m - back - 1, -1):
        if k in bars:
            return bars[k][3]
    return None


def run_short_options(data: Data, day: str, spot: list[tuple], p: dict, under: str, otm: int) -> tuple[list[dict], str]:
    ent, ex, slp = hm(str(p["entry"])), hm(str(p["exit"])), float(p["sl_pct"]) / 100
    s_at = [b for b in spot if b[0] <= ent]
    if not s_at:
        return [], "no spot at entry"
    s = s_at[-1][4]
    opts = data.options(under, day)
    if not opts:
        return [], "no option bars (FYERS chain not saved / expired)"
    step = STEP[under]
    atm = round(s / step) * step
    want = {"call": atm + otm * step, "put": atm - otm * step}
    trades = []
    for right, k in want.items():
        leg = min((o for o in opts.items() if o[1]["right"] == right),
                  key=lambda o: abs(o[1]["strike"] - k), default=None)
        if leg is None or abs(leg[1]["strike"] - k) > step:
            return [], f"no {right} near {k:g}"
        sym, o = leg
        px = price_at(o["bars"], ent)
        if px is None or px <= 0:
            return [], f"{sym}: no price at {mm(ent)}"
        stop, xt, xp, why = px * (1 + slp), ex, None, "exit time"
        for m in sorted(b for b in o["bars"] if ent < b <= ex):
            if o["bars"][m][1] >= stop:
                xt, xp, why = m, stop, "stop"
                break
        if xp is None:
            xp = price_at(o["bars"], ex, back=30)
            if xp is None:
                return [], f"{sym}: no price at {mm(ex)}"
        lot = LOT[under]
        gross = (px - xp) * lot
        cost = opt_costs(px, xp, lot, HALF_SPREAD[under])
        trades.append({"symbol": sym, "side": "short", "entry_time": mm(ent), "entry": round(px, 2),
                       "exit_time": mm(xt), "exit": round(xp, 2), "qty": lot, "gross": round(gross, 2),
                       "costs": round(cost, 2), "net": round(gross - cost, 2), "why": why})
    return trades, f"expiry {next(iter(opts.values()))['expiry']}"


# ---- the run ----------------------------------------------------------------------------

def parse_params(name: str, text: str) -> dict:
    p = dict(STRATEGIES[name]["params"])
    for kv in filter(None, (x.strip() for x in (text or "").split(","))):
        k, _, v = kv.partition("=")
        k = k.strip()
        if k not in p:
            raise ValueError(f"{name} has no setting {k!r} (has {', '.join(p)})")
        p[k] = type(p[k])(v.strip()) if not isinstance(p[k], str) else v.strip()
    return p


def stats(day_nets: list[float], trades: list[dict]) -> dict:
    n = len(day_nets)
    tot = sum(day_nets)
    mu = tot / n if n else 0.0
    sd = math.sqrt(sum((x - mu) ** 2 for x in day_nets) / (n - 1)) if n > 1 else 0.0
    peak = cum = dd = 0.0
    for x in day_nets:
        cum += x
        peak = max(peak, cum)
        dd = min(dd, cum - peak)
    wins = [t for t in trades if t["net"] > 0]
    return {"days": n, "trades": len(trades), "net": round(tot, 2), "avg_day": round(mu, 2),
            "win_rate": round(len(wins) / len(trades), 3) if trades else 0.0,
            "sharpe": round(mu / sd * math.sqrt(252), 2) if sd > 0 else 0.0, "max_dd": round(dd, 2),
            "gross": round(sum(t["gross"] for t in trades), 2), "costs": round(sum(t["costs"] for t in trades), 2),
            "best_day": round(max(day_nets), 2) if day_nets else 0.0,
            "worst_day": round(min(day_nets), 2) if day_nets else 0.0}


def run(ch: ClickHouse, name: str, under: str, d0: str, d1: str, params: str) -> Path:
    p = parse_params(name, params)
    data = Data(ch)
    sym = FUT[under]
    spot = data.bars(SPOT[under], d0, d1)
    futs = data.bars(sym, d0, d1) if name in ("orb", "ma_cross") else {}
    days = sorted(spot)
    trades: list[dict] = []
    day_rows: list[dict] = []
    skipped: list[str] = []
    for d in days:
        note = ""
        if name in ("orb", "ma_cross"):
            b = futs.get(d, [])
            if len(b) < 300:
                skipped.append(f"{d}: future {len(b)}/375 bars")
                continue
            tt = run_orb(b, p, under, sym) if name == "orb" else run_ma(b, p, under, sym)
        else:
            tt, note = run_short_options(data, d, spot[d], p, under, 0 if name == "straddle_sell" else int(p["otm"]))
            if not tt:
                skipped.append(f"{d}: {note}")
                continue
        for t in tt:
            t["day"] = d
        trades += tt
        day_rows.append({"day": d, "trades": len(tt), "gross": round(sum(t["gross"] for t in tt), 2),
                         "costs": round(sum(t["costs"] for t in tt), 2), "net": round(sum(t["net"] for t in tt), 2),
                         "note": note})
    return save(name, under, d0, d1, p, trades, day_rows, skipped,
                {"source": f"ClickHouse {DB}.timeline_1m (FYERS first, recorder where FYERS has none)",
                 "note": "one lot of today's size; fills at bar close; options +half-spread"})


def save(name: str, under: str, d0: str, d1: str, p: dict, trades: list[dict], day_rows: list[dict],
         skipped: list[str], extra: dict) -> Path:
    """One run's summary.json, trades.csv and days.csv (newest first); latest.txt points at it."""
    cum = 0.0
    for r in day_rows:
        cum += r["net"]
        r["cum_net"] = round(cum, 2)
    st = stats([r["net"] for r in day_rows], trades)
    stamp = ist_now().strftime("%Y%m%d-%H%M%S")
    out = OUT / "runs" / f"{stamp}_{name}_{under}"
    out.mkdir(parents=True, exist_ok=True)
    summary = {"strategy": name, "under": under, "from": d0, "to": d1, "params": p, **st,
               "skipped": len(skipped), "skipped_days": skipped[:400], "lot": LOT[under], **extra}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    tcols = ["day", "symbol", "side", "entry_time", "entry", "exit_time", "exit", "qty", "gross", "costs", "net", "why"]
    with open(out / "trades.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=tcols)
        w.writeheader()
        w.writerows(trades)
    with open(out / "days.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["day", "trades", "gross", "costs", "net", "cum_net", "note"])
        w.writeheader()
        w.writerows(reversed(day_rows))
    (OUT / "latest.txt").write_text(str(out) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "skipped_days"}))
    return out


# ---- OI rules (daily) ---------------------------------------------------------------------

def oi_table(name: str) -> dict[tuple[str, str], dict]:
    """(evening, index) -> row of research/oi/results/<name>.csv.gz."""
    with gzip.open(OI_DIR / f"{name}.csv.gz", "rt", newline="") as f:
        return {(r["day"], r["symbol"]): r for r in csv.DictReader(f)}


def num(x) -> float | None:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def oi_cond(cond: str, sig: dict, flows: dict | None) -> bool | None:
    """Whether the evening's condition held; None when it is not known (warm-up, no reading)."""
    if cond in OI_BUILDS:
        b = sig.get("fut_build") or ""
        return (b == OI_BUILDS[cond]) if b else None
    if cond in OI_FLAGS:
        v = num((flows or {}).get(cond))
        return None if v is None else v > 0
    if cond[-1:] in ("+", "-") and cond[:-1] in OI_SIGNALS:
        v = num(sig.get(cond[:-1]))
        return None if v is None else (v > 0 if cond.endswith("+") else v < 0)
    raise ValueError(f"cond {cond!r}: use A0-A6, {', '.join(OI_BUILDS)}, or a signal and a sign (F1+, O2-)")


def oi_leg(label: str, side: str, o: float, c: float, lot: int, cost: float, why: str) -> dict:
    """One open-to-close trade of `lot` units; `cost` in rupees."""
    gross = ((c - o) if side == "long" else (o - c)) * lot
    return {"symbol": label, "side": side, "entry_time": "09:15", "entry": round(o, 2), "exit_time": "15:30",
            "exit": round(c, 2), "qty": lot, "gross": round(gross, 2), "costs": round(cost, 2),
            "net": round(gross - cost, 2), "why": why}


def oi_day(name: str, p: dict, under: str, leg: dict, sig: dict, flows: dict | None) -> tuple[list[dict] | None, str]:
    """The trades of one session after an OI evening; (None, why) when the day cannot be priced."""
    ev, lot = leg["day"], LOT[under]
    pts = OI_COST_PTS[under] if p.get("cost_pts", "auto") == "auto" else float(p["cost_pts"])

    def option(right: str, why: str) -> dict | None:
        o, c = num(leg[f"{right}_open"]), num(leg[f"{right}_close"])
        if o is None or c is None:
            return None
        k = num(leg["strike"]) or 0.0
        cost = (float(p["cost_pct"]) / 100 * o + pts) * lot
        return oi_leg(f"{under} {k:g} {right.upper()} {leg['opt_expiry']}", "short", o, c, lot, cost, why)

    if name in ("oi_direction", "oi_option_side"):
        s = num(sig.get(p["signal"]))
        if s is None:
            return None, f"no {p['signal']} reading on {ev}"
        if s == 0:
            return [], f"{p['signal']} flat on {ev}"
        why = f"{p['signal']} {'up' if s > 0 else 'down'} on {ev}"
        if name == "oi_option_side":
            t = option("pe" if s > 0 else "ce", why)
            return ([t], why) if t else (None, f"ATM {'put' if s > 0 else 'call'} not traded")
        on = p["on"]
        o, c = num(leg[f"{on}_open"]), num(leg[f"{on}_close"])
        if o is None or c is None:
            return None, f"no {on} open/close"
        label = f"{under} FUT {leg['fut_expiry']}" if on == "fut" else f"{under} index"
        cost = float(p["cost_bp"]) / 1e4 * o * lot
        return [oi_leg(label, "long" if s > 0 else "short", o, c, lot, cost, why)], why
    # oi_straddle
    held = None if p["when"] == "all" else oi_cond(p["cond"], sig, flows)
    if p["when"] != "all" and held is None:
        return None, f"no {p['cond']} reading on {ev}"
    why = "every day" if p["when"] == "all" else f"{p['cond']} {'held' if held else 'not held'} on {ev}"
    if (p["when"] == "only" and not held) or (p["when"] == "skip" and held):
        return [], why
    tt = [option("ce", why), option("pe", why)]
    if None in tt:
        return None, "ATM leg not traded"
    return tt, why


def run_oi(name: str, under: str, d0: str, d1: str, params: str) -> Path:
    p = parse_params(name, params)
    if "signal" in p and p["signal"] not in OI_SIGNALS:
        raise ValueError(f"signal {p['signal']!r}: use one of {', '.join(OI_SIGNALS)}")
    if p.get("on", "spot") not in ("spot", "fut"):
        raise ValueError("on: spot or fut")
    if p.get("when", "all") not in ("all", "only", "skip"):
        raise ValueError("when: all, only or skip")
    if name == "oi_straddle" and p["when"] != "all":
        oi_cond(p["cond"], {}, {})                        # unknown names fail here, before the run
    sigs, legs = oi_table("signals_daily"), oi_table("legs_daily")
    flows = oi_table("flows_daily") if name == "oi_straddle" else {}
    rows = sorted((r for (ev, sym), r in legs.items() if sym == under and d0 <= r["next_day"] <= d1),
                  key=lambda r: r["next_day"])
    trades: list[dict] = []
    day_rows: list[dict] = []
    skipped: list[str] = []
    split = {"2019-2022": 0.0, "2023 on": 0.0}
    for leg in rows:
        d, ev = leg["next_day"], leg["day"]
        tt, why = oi_day(name, p, under, leg, sigs.get((ev, under), {}), flows.get((ev, under)))
        if tt is None:
            skipped.append(f"{d}: {why}")
            continue
        for t in tt:
            t["day"] = d
        trades += tt
        net = round(sum(t["net"] for t in tt), 2)
        split["2019-2022" if ev <= OI_SPLIT else "2023 on"] += net
        day_rows.append({"day": d, "trades": len(tt), "gross": round(sum(t["gross"] for t in tt), 2),
                         "costs": round(sum(t["costs"] for t in tt), 2), "net": net, "note": why})
    last = rows[-1]["next_day"] if rows else ""
    return save(name, under, d0, d1, p, trades, day_rows, skipped,
                {"source": "NSE daily F&O open/close, research/oi/results (OI study)" + (f", to {last}" if last else ""),
                 "note": "one lot of today's size; the next session's open to close; costs as the OI study",
                 "split": {k: round(v, 2) for k, v in split.items()}})


def run_oi_options(under: str, d0: str, d1: str, params: str) -> Path:
    """Positions of research/oi/timeframes.py (the study's own trade), one row per leg."""
    sys.path.insert(0, str(ROOT / "research" / "oi"))
    import timeframes as tf

    p = parse_params("oi_options", params)
    tables = {n: tf.table(n, OI_DIR) for n in ("paths_daily", "signals_daily", "flows_daily")}
    pos, skipped = tf.positions(tables["paths_daily"], tables["signals_daily"], tables["flows_daily"], under,
                                p["structure"], p["hold"], p["cond"], p["when"], p["signal"], p["slip"], d0=d0, d1=d1,
                                strikes=p["strikes"])
    trades: list[dict] = []
    day_rows: list[dict] = []
    split = {"2019-2022": 0.0, "2023 on": 0.0}
    for x in pos:
        out = f"{x['exit_day']} {'expiry' if x['settled'] else '15:30'}"
        for leg in x["legs"]:
            g = (leg["entry"] - leg["exit"]) * LOT[under]
            trades.append({"day": x["entry_day"], "symbol": leg["label"], "side": "short", "entry_time": "09:15",
                           "entry": round(leg["entry"], 2), "exit_time": out, "exit": round(leg["exit"], 2),
                           "qty": LOT[under], "gross": round(g, 2), "costs": round(leg["costs"], 2),
                           "net": round(g - leg["costs"], 2), "why": x["why"]})
        split["2019-2022" if x["day"] <= OI_SPLIT else "2023 on"] += x["net"]
        day_rows.append({"day": x["exit_day"], "trades": len(x["legs"]), "gross": round(x["gross"], 2),
                         "costs": round(x["costs"], 2), "net": round(x["net"], 2), "note": x["why"]})
    return save("oi_options", under, d0, d1, p, trades, day_rows, skipped,
                {"source": "NSE daily F&O, research/oi/results/paths_daily.csv.gz (research/oi/option_paths.py)",
                 "note": "one lot of today's size; from the evening's OI to the next open, out at the close of the "
                         "hold's last session or at expiry (intrinsic); 2026 charges; days = exit days",
                 "split": {k: round(v, 2) for k, v in split.items()},
                 "net_2x_slip": round(sum(x["net_2x"] for x in pos), 2)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", choices=("strategies", "run", "days"))
    ap.add_argument("--strategy", default="orb", choices=sorted(STRATEGIES))
    ap.add_argument("--under", default="NIFTY", choices=sorted(LOT))
    ap.add_argument("--from", dest="d0", default="")
    ap.add_argument("--to", dest="d1", default="")
    ap.add_argument("--params", default="")
    a = ap.parse_args(argv)
    if a.job == "strategies":
        print(json.dumps(STRATEGIES, indent=1))
        return 0
    if a.job == "run" and a.strategy.startswith("oi_"):
        try:
            go = run_oi_options if a.strategy == "oi_options" else lambda *x: run_oi(a.strategy, *x)
            go(a.under, a.d0 or OI_FROM, a.d1 or ist_now().date().isoformat(), a.params)
        except (OSError, ValueError) as e:
            print(f"error: {e}")
            return 1
        return 0
    ch = ClickHouse()
    if not ch.ping():
        print("ClickHouse is not answering (ops/linux/tsdb.py status)")
        return 1
    d1 = a.d1 or ist_now().date().isoformat()
    d0 = a.d0 or (dt.date.fromisoformat(d1) - dt.timedelta(days=365)).isoformat()
    if a.job == "days":
        print(ch.q(f"SELECT day, countIf(fyers = {quote(SPOT[a.under])}) spot, countIf(fyers = {quote(FUT[a.under])}) fut, "
                   f"uniqExactIf(fyers, kind IN ('call','put')) options, countIf(oi IS NOT NULL) oi_rows "
                   f"FROM {DB}.timeline_1m WHERE underlying = {quote(a.under)} AND day BETWEEN {quote(d0)} AND {quote(d1)} "
                   f"GROUP BY day ORDER BY day FORMAT TSVWithNames"))
        return 0
    try:
        run(ch, a.strategy, a.under, d0, d1, a.params)
    except (RuntimeError, ValueError) as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
