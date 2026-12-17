#!/usr/bin/env python3
"""research/scoreboard/scoreboard.py -- one row per model: status, trades, net, t, placebo.

Applies research/scoreboard/RULES.md (pre-registered) to the live engine's paper
ledger. Standard library only, so the nightly can run it anywhere.

    python3 research/scoreboard/scoreboard.py                       # data/live/paper/trades.csv
    python3 research/scoreboard/scoreboard.py --logs ../altair-data/logs   # from pushed activity logs
    python3 research/scoreboard/scoreboard.py --out data/live/scoreboard.csv --copy data/store/runs/<day>/scoreboard.csv
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import math
import os
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
MIN_TRADES, MIN_SESSIONS, MIN_T, PLACEBOS, SEED = 100, 40, 2.0, 2000, 20261204
COLUMNS = ["model", "status", "start_status", "why", "trades", "sessions", "net", "brokerage_est", "net_after_brokerage",
           "net_per_trade", "t_session", "thirds", "placebo_p95", "first_day", "last_day", "start_source"]
# Underlyings no longer traded (Smit, 2026-12-17: "remove data about nykaa"): their old paper
# trades stay in the raw ledger and logs, but get no scoreboard row.
RETIRED = ("NYKAA",)
LOG_RX = re.compile(r"^(\d{4}-\d\d-\d\d)T\S+ \[trades\] INFO paper (.+?) (long|short) (\S+)(?: \S+->\S+)? "
                    r"x(\d+) ([\d.]+)->([\d.]+) net (-?[\d.]+); in: (.*?); out: (.*)$")


def brokerage(sym: str, qty: float, entry: float, exit_: float) -> float:
    """RULES.md cost 2: Rs 20 an order for options; futures/stocks the lower of Rs 20 and 0.03 %."""
    if sym.endswith(("CE", "PE")):
        return 40.0
    return min(20.0, 3e-4 * qty * entry) + min(20.0, 3e-4 * qty * exit_)


def from_ledger(path: Path) -> list[dict]:
    out = []
    with open(path, newline="", errors="replace") as f:
        for r in csv.DictReader(f):
            if (r.get("source") or "LIVE") == "SIM":
                continue
            try:
                q, e, x, net = (float(r.get(k) or 0) for k in ("qty", "entry", "exit", "net"))
            except ValueError:
                continue
            out.append(dict(day=r.get("date", ""), model=r.get("model", ""), sym=r.get("symbol", ""), qty=q,
                            entry=e, exit=x, net=net, t=r.get("exit_time", "")))
    return out


def from_logs(logdir: Path) -> list[dict]:
    """The "[trades] INFO paper" lines; the nightly prints each trade again, so de-duplicate."""
    out, seen = [], set()
    for fn in sorted(glob.glob(os.path.join(logdir, "altair-*.log"))):
        day = os.path.basename(fn)[7:17]
        for line in open(fn, encoding="utf-8", errors="replace"):
            m = LOG_RX.match(line.strip())
            if not m:
                continue
            key = (day,) + m.groups()[1:]
            if key in seen:
                continue
            seen.add(key)
            _, model, _side, sym, q, e, x, net, _wi, _wo = m.groups()
            out.append(dict(day=day, model=model, sym=sym, qty=float(q), entry=float(e), exit=float(x),
                            net=float(net), t=""))
    return out


def registry() -> list[dict]:
    with open(HERE / "models.csv", newline="") as f:
        return sorted(csv.DictReader(f), key=lambda r: -len(r["prefix"]))


def start_of(model: str, reg: list[dict]) -> tuple[str, str]:
    for r in reg:
        if model.startswith(r["prefix"]):
            return r["start_status"], r["source"]
    return "TESTING", "not in research/scoreboard/models.csv"


def live_models(arm: Path) -> set[str]:
    """Labels switched on in data/live_trading.json (armed and not expired is the router's job)."""
    try:
        o = json.loads(arm.read_text())
    except (OSError, ValueError):
        return set()
    st = o.get("strategies") or {}
    return {v.get("label", k) for k, v in st.items() if isinstance(v, dict) and v.get("on")}


def score(trades: list[dict], model: str, start: str, source: str, live: bool) -> dict:
    trades = sorted(trades, key=lambda r: (r["day"], r["t"]))
    nets = [r["net"] - brokerage(r["sym"], r["qty"], r["entry"], r["exit"]) for r in trades]
    n = len(nets)
    by_day: dict[str, float] = {}
    for r, v in zip(trades, nets):
        by_day[r["day"]] = by_day.get(r["day"], 0.0) + v
    days = list(by_day.values())
    row = dict(model=model, start_status=start, start_source=source, trades=n, sessions=len(days),
               net=round(sum(r["net"] for r in trades), 2), brokerage_est=round(sum(r["net"] for r in trades) - sum(nets), 2),
               net_after_brokerage=round(sum(nets), 2), first_day=trades[0]["day"] if trades else "",
               last_day=trades[-1]["day"] if trades else "")
    mean = sum(nets) / n if n else 0.0
    row["net_per_trade"] = round(mean, 2)
    t = ""
    if len(days) >= 2:
        md = sum(days) / len(days)
        sd = math.sqrt(sum((d - md) ** 2 for d in days) / (len(days) - 1))
        t = md / (sd / math.sqrt(len(days))) if sd > 0 else (math.inf if md > 0 else -math.inf)
    row["t_session"] = "" if t == "" else (f"{t:.2f}" if math.isfinite(t) else ("inf" if t > 0 else "-inf"))
    thirds = []
    if n >= 3:
        k = n // 3
        parts = [nets[:k], nets[k:2 * k], nets[2 * k:]]
        thirds = [sum(p) for p in parts]
    row["thirds"] = " / ".join(f"{x:.0f}" for x in thirds)
    p95 = ""
    if n:
        rng = random.Random(SEED)
        sims = sorted(sum(v if rng.random() < 0.5 else -v for v in nets) / n for _ in range(PLACEBOS))
        p95 = sims[int(0.95 * PLACEBOS) - 1]
    row["placebo_p95"] = "" if p95 == "" else round(p95, 2)

    enough = n >= MIN_TRADES or len(days) >= MIN_SESSIONS
    fails = []
    if mean <= 0:
        fails.append("net per trade <= 0")
    if t == "" or t < MIN_T:
        fails.append(f"t < {MIN_T:g}")
    if not thirds or min(thirds) <= 0:
        fails.append("a third <= 0")
    if p95 == "" or mean <= p95:
        fails.append("not above placebo p95")
    if start == "FAILED":
        status, why = "FAILED", "failed its study; needs a new pre-registered version"
    elif not enough:
        status, why = "TESTING", f"too few to judge ({n}/{MIN_TRADES} trades, {len(days)}/{MIN_SESSIONS} sessions)"
    elif fails:
        status, why = "FAILED", "forward paper test: " + ", ".join(fails)
    else:
        status, why = "PAPER-PASS", "forward paper test passed"
    if live:
        why = f"switched LIVE (scored {status}): {why}"
        status = "LIVE"
    row.update(status=status, why=why)
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ledger", default=str(ROOT / "data" / "live" / "paper" / "trades.csv"))
    ap.add_argument("--logs", default="", help="read pushed activity logs instead of the ledger")
    ap.add_argument("--arm", default=str(ROOT / "data" / "live_trading.json"))
    ap.add_argument("--out", default=str(ROOT / "data" / "live" / "scoreboard.csv"))
    ap.add_argument("--copy", default="", help="also write the table here (the nightly's run folder)")
    a = ap.parse_args()

    if a.logs:
        trades = from_logs(Path(a.logs))
    elif Path(a.ledger).is_file():
        trades = from_ledger(Path(a.ledger))
    else:
        trades = []
        print(f"no ledger at {a.ledger}: every model listed with no trades")
    trades = [r for r in trades if not any(x in r["model"] or x in r["sym"] for x in RETIRED)]
    reg = registry()
    live = live_models(Path(a.arm))
    by_model: dict[str, list[dict]] = {}
    for r in trades:
        by_model.setdefault(r["model"], []).append(r)
    # Families with no paper trade yet still get a row, so nothing disappears.
    for r in reg:
        if not any(m.startswith(r["prefix"]) for m in by_model):
            by_model.setdefault(r["prefix"], [])
    rows = []
    for m in sorted(by_model):
        s, src = start_of(m, reg)
        rows.append(score(by_model[m], m, s, src, m in live))
    order = {"LIVE": 0, "PAPER-PASS": 1, "TESTING": 2, "FAILED": 3}
    rows.sort(key=lambda r: (order[r["status"]], r["model"]))
    for path in filter(None, (a.out, a.copy)):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        with open(tmp, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=COLUMNS)
            w.writeheader()
            w.writerows(rows)
        tmp.replace(p)
    counts = {k: sum(r["status"] == k for r in rows) for k in order}
    print(f"scoreboard: {len(rows)} models; " + ", ".join(f"{k} {v}" for k, v in counts.items()) + f" -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
