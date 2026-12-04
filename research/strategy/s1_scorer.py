#!/usr/bin/env python3
"""research/strategy/s1_scorer.py -- the nightly scorer for S1's fixed forward test.

S1 (research/strategy/README.md#s1): the BANKNIFTY ATM straddle, sold on paper by
the live engine ("Straddle IV>=RV BANKNIFTY") when IV at the bid >= forecast RV.
This applies the forward test exactly as it was fixed there, every night, so the
verdict is a file and not a judgement call:

  1. per session: the gated seller's net per lot (both legs, paper ledger, LIVE rows),
     and the "sell every day" shadow (same index, nearest expiry, ATM straddle sold
     at 09:20 and bought back 15:20 on the recorded FYERS chains:
     option_sessions.py straddle_open) on every COMPLETE recorded day
     (data repo recorded_days.csv, ops/linux/session_check.py);
  2. pass: mean net per lot > 0 with t >= 2; each third > 0; gated mean > shadow
     mean; worst session loss < Rs 1,00,000;
  3. placebo: 2,000 random sets of shadow days of the gate's count; the gate's
     mean must sit above their 95th percentile;
  4. judged at 60 recorded sessions. Before that the verdict is TESTING (n/60).

    python3 research/strategy/s1_scorer.py --data /srv/altair-data [--ledger data/live/paper/trades.csv] \
        [--out data/store/runs/<day>/s1_verdict.json]

FYERS data only. The shadow needs pandas (option_sessions.py); without it the
shadow, its comparison and the placebo are reported as not computed.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL, UNDER = "Straddle IV>=RV BANKNIFTY", "BANKNIFTY"
SESSIONS, MIN_T, MAX_LOSS, DRAWS, SEED = 60, 2.0, 100_000.0, 2000, 20261204


def gated(ledger: Path, days: set[str] | None) -> dict[str, float]:
    """Net per session of the gated seller (its legs summed), real-market rows only."""
    out: dict[str, float] = {}
    if not ledger.is_file():
        return out
    with open(ledger, newline="", errors="replace") as f:
        for r in csv.DictReader(f):
            if r.get("model") != MODEL or (r.get("source") or "LIVE") == "SIM":
                continue
            d = r.get("date", "")
            if days is not None and d not in days:
                continue
            try:
                out[d] = out.get(d, 0.0) + float(r.get("net") or "nan")
            except ValueError:
                continue
    return {d: v for d, v in out.items() if math.isfinite(v)}


def complete_days(p: Path) -> set[str] | None:
    if not p.is_file():
        return None
    with open(p, newline="") as f:
        return {r["day"] for r in csv.DictReader(f) if r.get("complete") == "yes"}


def shadow(data: Path, days: set[str] | None) -> dict[str, float] | None:
    try:
        import pandas as pd
        sys.path.insert(0, str(Path(__file__).parent))
        import option_sessions as osn
    except ImportError:
        return None
    out: dict[str, float] = {}
    for f in sorted((data / "chain_iv").glob("*/*.csv.gz")):
        day = f.name[:10]
        if days is not None and day not in days:
            continue
        d = pd.read_csv(f)
        d = d[(d.time.str[:10] == day) & (d.source == "fyers_tape") & (d.price > 0) & (d.underlying == UNDER)]
        if d.empty:
            continue
        d["hm"] = d.time.str[11:16]
        d = d[(d.hm >= "09:15") & (d.hm <= "15:30")]
        exps = sorted(e for e in d.expiry.unique() if e > day)
        if not exps:
            continue
        r = osn.trade(d[d.expiry == exps[0]], UNDER, "09:20", osn.atm)
        if r:
            out[day] = float(r["net_rs"])
    return out


def stats(v: list[float]) -> dict:
    n = len(v)
    if n == 0:
        return dict(n=0)
    m = sum(v) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else float("nan")
    t = m / (sd / math.sqrt(n)) if n > 1 and sd > 0 else float("nan")
    k = n // 3
    thirds = [sum(v[:k]), sum(v[k:2 * k]), sum(v[2 * k:])] if n >= 3 else []
    return dict(n=n, mean=round(m, 2), t=None if math.isnan(t) else round(t, 2), thirds=[round(x, 0) for x in thirds],
                worst=round(min(v), 2), total=round(sum(v), 2))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", required=True, type=Path, help="clone of the data repo (chain_iv/, recorded_days.csv)")
    ap.add_argument("--ledger", type=Path, default=ROOT / "data" / "live" / "paper" / "trades.csv")
    ap.add_argument("--days-file", type=Path, default=None, help="recorded_days.csv (default: the data repo's)")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()

    days = complete_days(a.days_file or a.data / "recorded_days.csv")
    g = gated(a.ledger, days)
    sh = shadow(a.data, days)
    gd = sorted(g)
    gv = [g[d] for d in gd]
    res = dict(model=MODEL, rule="research/strategy/README.md#s1", sessions_needed=SESSIONS,
               complete_days=None if days is None else len(days), gated=stats(gv), gated_days=gd)
    checks: dict[str, bool | None] = {}
    s = res["gated"]
    checks["mean > 0 with t >= 2"] = bool(s.get("n") and s["mean"] > 0 and (s.get("t") or 0) >= MIN_T)
    checks["each third > 0"] = bool(s.get("thirds") and min(s["thirds"]) > 0)
    checks["worst session above -Rs 1,00,000"] = bool(s.get("n") and s["worst"] > -MAX_LOSS)
    if sh is None:
        res["shadow"] = "not computed (needs pandas)"
        checks["beats the sell-every-day shadow"] = None
        checks["above the placebo's 95th percentile"] = None
    else:
        sv = [sh[d] for d in sorted(sh)]
        res["shadow"] = stats(sv)
        checks["beats the sell-every-day shadow"] = bool(s.get("n") and sv and s["mean"] > sum(sv) / len(sv))
        if s.get("n") and len(sv) >= s["n"]:
            rng = random.Random(SEED)
            means = sorted(sum(rng.sample(sv, s["n"])) / s["n"] for _ in range(DRAWS))
            p95 = means[int(0.95 * DRAWS) - 1]
            res["placebo_p95"] = round(p95, 2)
            checks["above the placebo's 95th percentile"] = s["mean"] > p95
        else:
            checks["above the placebo's 95th percentile"] = None
    res["checks"] = checks
    n = s.get("n", 0)
    if n < SESSIONS:
        res["verdict"] = f"TESTING ({n}/{SESSIONS} sessions)"
    else:
        res["verdict"] = "PASS" if all(v is True for v in checks.values()) else "FAIL"
    text = json.dumps(res, indent=2)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(text + "\n")
    print(f"S1: {res['verdict']}; gated {n} session(s), mean {s.get('mean', '-')}, t {s.get('t', '-')}; "
          f"shadow {res['shadow'] if isinstance(res['shadow'], str) else str(res['shadow'].get('n')) + ' day(s), mean ' + str(res['shadow'].get('mean'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
