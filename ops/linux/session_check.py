#!/usr/bin/env python3
"""ops/linux/session_check.py -- is a recorded session complete? One row per day.

The roadmap (Phase 1) and the OBI sim plan (phase 1) need every recorded day
judged the same way before it goes into the simulator or a study. A day is
COMPLETE when, from 09:15 to 15:29 IST (375 minutes):

  * the tape decoded clean: no disconnects, no missed trades/books/quotes, no bad frames;
  * India VIX and both near futures have a bar in >= 98 % of minutes, and NIFTY and
    BANKNIFTY spot in >= 98 % of 09:15-15:14 (FYERS sends no index ticks in NSE's
    15:15-15:30 closing window on every clean day recorded so far);
  * the NIFTY nearest (weekly) chain and the BANKNIFTY nearest monthly chain have
    every ATM +-5 strike, call and put, priced in >= 98 % of minutes.

Reads either the server's store (data/store/ticks/<day>/_decode.json, bars_1m.csv,
chain_iv_1m.csv) or a clone of the data repo (--data-repo: reports/<day>/decode.json,
bars/<yyyy>/<day>.csv.gz, chain_iv/<yyyy>/<day>.csv.gz). Writes (replaces) the day's
row in --out (default data/store/recorded_days.csv; push_data.py sends it to the data
repo as recorded_days.csv -- not "sessions", a name the push fence refuses). FYERS tape data only.

    ops/linux/session_check.py --day 2026-11-12
    ops/linux/session_check.py --all --data-repo /srv/altair-data --out /srv/altair-data/recorded_days.csv
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
START, END = dt.time(9, 15), dt.time(15, 29)
MINUTES = 375
SPOT_MINUTES = 360   # 09:15-15:14: the index feed pauses in the closing window
NEED = 0.98
STEP = {"NIFTY": 50, "BANKNIFTY": 100}
SPOT = {"nifty_spot": "NSE:NIFTY50-INDEX", "banknifty_spot": "NSE:NIFTYBANK-INDEX", "vix": "NSE:INDIAVIX-INDEX"}
COLUMNS = ["day", "complete", "why", "nifty_expiry", "nifty_expiry_day", "banknifty_expiry", "banknifty_expiry_day",
           "disconnects", "missed", "bad_frames", "books", "last_exchange_time",
           "cov_nifty_spot", "cov_banknifty_spot", "cov_vix", "cov_nifty_fut", "cov_banknifty_fut",
           "cov_nifty_chain", "cov_banknifty_chain", "gaps"]


def _open(path: Path) -> io.TextIOBase | None:
    if path.is_file():
        return open(path, newline="")
    gz = path.with_name(path.name + ".gz")
    if gz.is_file():
        return gzip.open(gz, "rt", newline="")
    return None


def sources(day: str, data_repo: Path | None) -> tuple[Path, Path, Path]:
    if data_repo:
        y = day[:4]
        return (data_repo / "reports" / day / "decode.json", data_repo / "bars" / y / f"{day}.csv",
                data_repo / "chain_iv" / y / f"{day}.csv")
    t = ROOT / "data" / "store" / "ticks" / day
    return t / "_decode.json", t / "bars_1m.csv", t / "chain_iv_1m.csv"


def minute_of(ts: str, day: str) -> int | None:
    """Minutes since 09:15 for an IST timestamp on `day`, or None outside 09:15-15:29."""
    if not ts.startswith(day) or len(ts) < 16:
        return None
    hh, mm = int(ts[11:13]), int(ts[14:16])
    m = (hh * 60 + mm) - (9 * 60 + 15)
    return m if 0 <= m < MINUTES else None


def gaps_text(have: set[int], name: str, minutes: int = MINUTES) -> str:
    """'name 10:02-10:05' for the first three runs of missing minutes."""
    runs, start = [], None
    for m in range(minutes + 1):
        miss = m < minutes and m not in have
        if miss and start is None:
            start = m
        elif not miss and start is not None:
            runs.append((start, m - 1))
            start = None
    if not runs:
        return ""

    def hm(m: int) -> str:
        t = 9 * 60 + 15 + m
        return f"{t // 60:02d}:{t % 60:02d}"
    shown = " ".join(f"{hm(a)}" + (f"-{hm(b)}" if b > a else "") for a, b in runs[:3])
    more = f" +{len(runs) - 3} more" if len(runs) > 3 else ""
    return f"{name} {shown}{more}"


def check(day: str, data_repo: Path | None) -> dict | None:
    dec_p, bars_p, chain_p = sources(day, data_repo)
    bars_f, chain_f = _open(bars_p), _open(chain_p)
    if not dec_p.is_file() and bars_f is None:
        return None
    dec = json.loads(dec_p.read_text()) if dec_p.is_file() else {}
    row: dict = {"day": day}
    why: list[str] = []
    gaps: list[str] = []

    disc = int(dec.get("disconnects", -1))
    missed = sum(int(dec.get(k, 0)) for k in ("missed_trades", "missed_books", "missed_quotes"))
    bad = int(dec.get("bad_frames", 0)) + int(dec.get("framing_resets", 0))
    row.update(disconnects=disc, missed=missed, bad_frames=bad, books=dec.get("books", ""),
               last_exchange_time=dec.get("last_exchange_time", ""))
    if not dec:
        why.append("no decode report")
    else:
        if disc != 0:
            why.append(f"{disc} disconnects")
        if missed:
            why.append(f"{missed} missed frames")
        if bad:
            why.append(f"{bad} bad frames")

    # ---- spot, VIX, near futures -------------------------------------------------
    seen: dict[str, set[int]] = {}
    if bars_f:
        with bars_f:
            for r in csv.DictReader(bars_f):
                m = minute_of(r.get("time", ""), day)
                if m is None:
                    continue
                seen.setdefault(r.get("fyers", ""), set()).add(m)
    # The near future: the earliest contract month that traded today.
    fut_sym = {}
    for u in STEP:
        cands = [s for s in seen if s.startswith(f"NSE:{u}") and s.endswith("FUT")
                 and s[len(f"NSE:{u}"):len(f"NSE:{u}") + 2].isdigit()]
        if cands:
            fut_sym[u] = min(cands, key=lambda s: (_fut_order(s), -len(seen[s])))
    cover = {}
    for key, sym in list(SPOT.items()) + [("nifty_fut", fut_sym.get("NIFTY", "")),
                                          ("banknifty_fut", fut_sym.get("BANKNIFTY", ""))]:
        n = SPOT_MINUTES if key.endswith("_spot") else MINUTES
        have = {m for m in seen.get(sym, set()) if m < n}
        cover[key] = len(have) / n
        row[f"cov_{key}"] = f"{cover[key]:.3f}"
        if cover[key] < NEED:
            why.append(f"{key} {cover[key]:.0%}")
            g = gaps_text(have, key, n)
            if g and have:
                gaps.append(g)

    # ---- chains: NIFTY nearest expiry, BANKNIFTY nearest monthly ------------------
    rows_by: dict[tuple[str, str], dict[int, tuple[float, set[tuple[int, str]]]]] = {}
    expiries: dict[str, set[str]] = {u: set() for u in STEP}
    if chain_f:
        with chain_f:
            for r in csv.DictReader(chain_f):
                u = r.get("underlying", "")
                if u not in STEP:
                    continue
                m = minute_of(r.get("time", ""), day)
                exp = r.get("expiry", "")
                if m is None or exp < day:
                    continue
                expiries[u].add(exp)
                try:
                    px = float(r.get("price") or 0)
                    fwd = float(r.get("forward") or 0)
                    k = int(float(r.get("strike") or 0))
                except ValueError:
                    continue
                slot = rows_by.setdefault((u, exp), {}).setdefault(m, (fwd, set()))
                if px > 0:
                    slot[1].add((k, r.get("right", "")))
    for u, key in (("NIFTY", "nifty"), ("BANKNIFTY", "banknifty")):
        exps = sorted(expiries[u])
        exp = ""
        if exps:
            exp = exps[0] if u == "NIFTY" else _nearest_monthly(exps)
        row[f"{key}_expiry"] = exp
        row[f"{key}_expiry_day"] = "yes" if exp == day else "no"
        good: set[int] = set()
        step = STEP[u]
        for m, (fwd, have) in rows_by.get((u, exp), {}).items():
            if fwd <= 0:
                continue
            atm = int(round(fwd / step)) * step
            if all((atm + i * step, rt) in have for i in range(-5, 6) for rt in ("CE", "PE")):
                good.add(m)
        c = len(good) / MINUTES
        row[f"cov_{key}_chain"] = f"{c:.3f}"
        if c < NEED:
            why.append(f"{key} chain ATM+-5 {c:.0%}")
            g = gaps_text(good, f"{key}_chain")
            if g and good:
                gaps.append(g)

    row["complete"] = "yes" if not why else "no"
    row["why"] = "; ".join(why)
    row["gaps"] = "; ".join(gaps)
    return row


def _fut_order(sym: str) -> tuple[int, int]:
    """(yy, month) from NSE:NIFTY26NOVFUT, for picking the nearest future."""
    mons = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
    core = sym[:-3]
    mon = core[-3:]
    yy = core[-5:-3]
    return (int(yy) if yy.isdigit() else 99, mons.index(mon) if mon in mons else 99)


def _nearest_monthly(exps: list[str]) -> str:
    """The first expiry that is the last expiry of its month (a monthly)."""
    by_month: dict[str, str] = {}
    for e in exps:
        by_month[e[:7]] = max(by_month.get(e[:7], e), e)
    monthly = sorted(set(by_month.values()))
    return monthly[0] if monthly else exps[0]


def upsert(out: Path, rows: list[dict]) -> None:
    old: dict[str, dict] = {}
    if out.is_file():
        with open(out, newline="") as f:
            old = {r["day"]: r for r in csv.DictReader(f)}
    for r in rows:
        old[r["day"]] = r
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    with open(tmp, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        for d in sorted(old):
            w.writerow(old[d])
    tmp.replace(out)


def all_days(data_repo: Path | None) -> list[str]:
    if data_repo:
        return sorted(p.name for p in (data_repo / "reports").glob("????-??-??") if p.is_dir())
    t = ROOT / "data" / "store" / "ticks"
    return sorted(p.name for p in t.glob("????-??-??") if p.is_dir()) if t.is_dir() else []


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--day", default="")
    ap.add_argument("--all", action="store_true", help="every recorded day found")
    ap.add_argument("--data-repo", default="", help="read a clone of the data repo instead of data/store")
    ap.add_argument("--out", default=str(ROOT / "data" / "store" / "recorded_days.csv"))
    a = ap.parse_args()
    repo = Path(a.data_repo) if a.data_repo else None
    days = all_days(repo) if a.all else [a.day or dt.date.today().isoformat()]
    rows = []
    for d in days:
        r = check(d, repo)
        if r is None:
            print(f"{d}: no decode report or bars: skipped")
            continue
        rows.append(r)
        print(f"{d}: {'COMPLETE' if r['complete'] == 'yes' else 'incomplete'}"
              f"{'' if r['complete'] == 'yes' else ' (' + r['why'] + ')'}"
              f"{' [NIFTY weekly expiry day]' if r['nifty_expiry_day'] == 'yes' else ''}")
    if rows:
        upsert(Path(a.out), rows)
        print(f"wrote {len(rows)} row(s) to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
