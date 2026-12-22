#!/usr/bin/env python3
"""ops/linux/nse_eod.py -- keep the NSE end-of-day OI cache current. Fetches and reads; shows nothing.

LIVE OI (ops/linux/oi_live.py) is the only OI view. It starts each session from what was open
at the previous close: the per-strike OI and the writers' average entry, built from these NSE
files (research/oi/positioning.py TrappedBook). This job only keeps that cache filled; it
computes no PCR, no walls, no build-up and writes no view. It replaced ops/linux/oi_monitor.py
(the old nightly OI tab) on 2026-12-22.

The same files are the research dataset behind research/oi (the 2019-2026 studies and the
Simulator's oi_* rules), so nothing here is ever deleted.

    ops/linux/nse_eod.py                    # dry run: which days it would fetch
    ops/linux/nse_eod.py --go               # today (or the last weekday) and the WARMUP days before
    ops/linux/nse_eod.py --day 2026-12-16 --go

CACHE  data/store/nse_oi/ (research/oi/fetch_nse.py layout: fo/, participant/, participant_vol/,
       missing.txt). NSE publishes a day's files after ~18:00 IST: a run before that skips today.
Run by ops/linux/nightly.py (step 6d). Read-only to the market; light (seconds once warm).
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now, log  # noqa: E402

os.environ.setdefault("ALTAIR_OI_CACHE", str(ROOT / "data" / "store" / "nse_oi"))
sys.path.insert(0, str(ROOT / "research" / "oi"))

import fetch_nse  # noqa: E402

CACHE = fetch_nse.CACHE
WARMUP = 80            # weekdays of NSE history behind yesterday's book
PUBLISHED = dt.time(18, 0)


def weekdays_back(day: dt.date, n: int) -> list[dt.date]:
    """The n weekdays ending at `day` (inclusive), oldest first."""
    out, d = [], day
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return out[::-1]


def nse_rows(day: dt.date):
    """That day's cached NIFTY/BANKNIFTY futures and options rows, or None when not cached."""
    f = CACHE / "fo" / f"{day:%Y}" / f"{day.isoformat()}.csv.gz"
    if not f.is_file():
        return None
    import pandas as pd
    d = pd.read_csv(f)
    d["expiry"] = d.expiry.astype(str)
    return d


def fetch(day: dt.date, now: dt.datetime | None = None) -> dict:
    """Fill the cache for the WARMUP weekdays ending at `day`. Today is skipped before NSE publishes."""
    now = now or ist_now()
    days = weekdays_back(day, WARMUP)
    mp = CACHE / "missing.txt"
    missing = set(mp.read_text().split()) if mp.is_file() else set()
    early = day == now.date() and now.time() < PUBLISHED
    done, failed = 0, []
    for d in days:
        if d == day and early:
            continue
        try:
            # a 404 on the newest day is "not yet published", not a holiday: never remember it
            fetch_nse.fetch_day(d, missing if d != day else set())
            done += 1
        except OSError as e:
            failed.append(d.isoformat())
            log("nse_eod", "WARN", f"NSE fetch {d}: {e}")
    CACHE.mkdir(parents=True, exist_ok=True)
    mp.write_text("\n".join(sorted(m for m in missing if m != day.isoformat())) + "\n")
    cached = sum(1 for d in days if (CACHE / "fo" / f"{d:%Y}" / f"{d.isoformat()}.csv.gz").is_file())
    return {"days": len(days), "tried": done, "failed": failed, "cached": cached, "skipped_today": early}


def last_weekday(d: dt.date) -> dt.date:
    while d.weekday() >= 5:
        d -= dt.timedelta(days=1)
    return d


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", help="YYYY-MM-DD (default: today, or the last weekday)")
    ap.add_argument("--go", action="store_true", help="fetch (default: dry run)")
    a = ap.parse_args(argv)
    day = dt.date.fromisoformat(a.day) if a.day else last_weekday(ist_now().date())
    if not a.go:
        days = weekdays_back(day, WARMUP)
        print(f"would fetch NSE {days[0]}..{day} into {CACHE} (today only after {PUBLISHED:%H:%M} IST)")
        return 0
    r = fetch(day)
    log("nse_eod", "INFO" if not r["failed"] else "WARN",
        f"NSE EOD cache {day}: {r['cached']}/{r['days']} days cached"
        + (", today not published yet" if r["skipped_today"] else "")
        + (f", failed {','.join(r['failed'][-5:])}" if r["failed"] else ""))
    return 0 if not r["failed"] else 1


if __name__ == "__main__":
    sys.exit(main())
