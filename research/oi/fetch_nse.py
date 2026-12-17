#!/usr/bin/env python3
"""research/oi/fetch_nse.py -- the NSE end-of-day files the OI positioning study needs.

NSE data is allowed "if needed" since 2026-12-10 (docs/DATA_POLICY.md); FYERS stays
primary. FYERS serves no expired options, so the per-strike daily OI history of
2019-2026 can only come from the NSE F&O bhavcopy, and participant-wise OI (FII,
DII, Pro, Client) exists only at NSE. Both are tagged and kept apart from FYERS.

    research/oi/fetch_nse.py --from 2019-01-01 --to 2026-12-16

WRITES (git-ignored cache, ALTAIR_OI_CACHE, default research/oi/cache/):
    participant/<yyyy>/fao_participant_oi_<DDMMYYYY>.csv   as NSE serves it
    participant_vol/<yyyy>/fao_participant_vol_<DDMMYYYY>.csv   traded contracts, same layout
    fo/<yyyy>/<yyyy-mm-dd>.csv.gz   NIFTY + BANKNIFTY index futures and options only
                                    (bhavcopy columns of ops/linux/bhavcopy.py COLS)
    missing.txt                     days NSE answered 404 (holidays)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import gzip
import io
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "ops" / "linux"))
import bhavcopy as bc  # noqa: E402  (same parser as the ClickHouse loader)

CACHE = Path(os.environ.get("ALTAIR_OI_CACHE", HERE / "cache"))
HOST = "https://archives.nseindia.com"
INDEXES = ("NIFTY", "BANKNIFTY")
UA = bc.UA


def get(url: str) -> bytes | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            time.sleep(4 * (attempt + 1))
        except OSError:
            time.sleep(4 * (attempt + 1))
    raise OSError(f"could not fetch {url}")


def participant_url(d: dt.date, kind: str = "oi") -> str:
    return f"{HOST}/content/nsccl/fao_participant_{kind}_{d:%d%m%Y}.csv"


def fo_url(d: dt.date) -> str:
    url, _ = bc.url_and_name(d)
    return HOST + url.split("nseindia.com", 1)[1]


def fetch_day(d: dt.date, missing: set[str]) -> None:
    p = CACHE / "participant" / f"{d:%Y}" / f"fao_participant_oi_{d:%d%m%Y}.csv"
    f = CACHE / "fo" / f"{d:%Y}" / f"{d.isoformat()}.csv.gz"
    v = CACHE / "participant_vol" / f"{d:%Y}" / f"fao_participant_vol_{d:%d%m%Y}.csv"
    if d.isoformat() in missing or (p.is_file() and f.is_file() and v.is_file()):
        return
    if not v.is_file():
        b = get(participant_url(d, "vol"))
        if b is not None:
            v.parent.mkdir(parents=True, exist_ok=True)
            v.write_bytes(b)
    if not p.is_file():
        b = get(participant_url(d))
        if b is None:
            missing.add(d.isoformat())
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b)
    if not f.is_file():
        b = get(fo_url(d))
        if b is None:
            missing.add(d.isoformat())
            return
        tmp = CACHE / f"tmp-{os.getpid()}.zip"
        tmp.write_bytes(b)
        rows = [r for r in bc.rows_of(tmp, d) if r[2] in INDEXES and r[1] in ("FUTIDX", "OPTIDX")]
        f.parent.mkdir(parents=True, exist_ok=True)
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(bc.COLS)
        w.writerows(rows)
        part = f.with_suffix(".part")
        with gzip.open(part, "wt") as g:
            g.write(buf.getvalue())
        part.replace(f)
        tmp.unlink()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from", dest="d0", default="2019-01-01")
    ap.add_argument("--to", dest="d1", default=dt.date.today().isoformat())
    a = ap.parse_args(argv)
    d0, d1 = dt.date.fromisoformat(a.d0), dt.date.fromisoformat(a.d1)
    CACHE.mkdir(parents=True, exist_ok=True)
    mp = CACHE / "missing.txt"
    missing = set(mp.read_text().split()) if mp.is_file() else set()
    d, n = d0, 0
    while d <= d1:
        if d.weekday() < 5:
            fetch_day(d, missing)
            n += 1
            if n % 50 == 0:
                mp.write_text("\n".join(sorted(missing)) + "\n")
                print(d, flush=True)
            time.sleep(0.3)
        d += dt.timedelta(days=1)
    mp.write_text("\n".join(sorted(missing)) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
