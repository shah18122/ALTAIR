#!/usr/bin/env python3
"""ops/linux/bhavcopy.py -- NSE F&O bhavcopy (end of day) into the ClickHouse library.

Allowed by Smit on 2026-12-10 (docs/DATA_POLICY.md): it fills what FYERS cannot serve,
the daily OHLC, settlement and open interest of EXPIRED futures and options. It is a
separate source (`nse_bhav_fo`, source 'nse-bhavcopy'): never mixed into a FYERS series,
and FYERS wins wherever both have the same thing. Daily only: no intraday.

    ops/linux/bhavcopy.py --from 2019-01-01 --go     # fetch missing days, load them
    ops/linux/bhavcopy.py --go                        # the last 10 days (altair-tsdb.service)
    ops/linux/bhavcopy.py --reload --go               # reload every saved file into ClickHouse

Files: data/store/nse_bhav/<yyyy>/<name>.zip (as NSE serves them; a 404 is a holiday and is
remembered in data/store/nse_bhav/missing.txt). Two formats: the old fo<DD><MON><YYYY>bhav.csv
(to 2024-07-05) and UDiFF (from 2024-07-08); both load into the same columns.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now, log  # noqa: E402
from datalib import CH  # noqa: E402
from tsdb import DB, in_market_hours, quote  # noqa: E402

STORE = ROOT / "data" / "store" / "nse_bhav"
UDIFF_FROM = dt.date(2024, 7, 8)
UA = "Mozilla/5.0 (X11; Linux x86_64) ALTAIR-research"
COLS = ["day", "instrument", "symbol", "expiry", "strike", "right", "open", "high", "low", "close", "settle",
        "contracts", "oi", "chg_oi", "underlying_price", "lot", "source"]
DDL = f"""CREATE TABLE IF NOT EXISTS {DB}.nse_bhav_fo (
    day Date, instrument LowCardinality(String), symbol LowCardinality(String), expiry Date, strike Float64,
    right LowCardinality(String), open Nullable(Float64), high Nullable(Float64), low Nullable(Float64),
    close Nullable(Float64), settle Nullable(Float64), contracts Nullable(Float64), oi Nullable(Float64),
    chg_oi Nullable(Float64), underlying_price Nullable(Float64), lot Nullable(Float64),
    source LowCardinality(String))
    ENGINE = ReplacingMergeTree PARTITION BY toYear(day) ORDER BY (symbol, day, expiry, right, strike)"""
UDIFF_KIND = {"IDF": "FUTIDX", "IDO": "OPTIDX", "STF": "FUTSTK", "STO": "OPTSTK"}
MON = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]


def url_and_name(d: dt.date) -> tuple[str, str]:
    if d >= UDIFF_FROM:
        n = f"BhavCopy_NSE_FO_0_0_0_{d:%Y%m%d}_F_0000.csv.zip"
        return f"https://nsearchives.nseindia.com/content/fo/{n}", n
    n = f"fo{d:%d}{MON[d.month - 1]}{d:%Y}bhav.csv.zip"
    return f"https://nsearchives.nseindia.com/content/historical/DERIVATIVES/{d:%Y}/{MON[d.month - 1]}/{n}", n


def _d(s: str) -> str:
    s = s.strip()
    for f in ("%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y"):
        try:
            return dt.datetime.strptime(s.title() if "-" in s and s[3:6].isalpha() else s, f).date().isoformat()
        except ValueError:
            continue
    raise ValueError(s)


def _n(s: str | None):
    s = (s or "").strip()
    return s if s and s != "-" else None


def rows_of(zpath: Path, day: dt.date):
    with zipfile.ZipFile(zpath) as z:
        text = z.read(z.namelist()[0]).decode("utf-8", "replace")
    rd = csv.DictReader(io.StringIO(text))
    for r in rd:
        try:
            if "TckrSymb" in r:
                kind = UDIFF_KIND.get((r.get("FinInstrmTp") or "").strip())
                if not kind:
                    continue
                yield (day.isoformat(), kind, r["TckrSymb"].strip(), _d(r["XpryDt"]), float(r.get("StrkPric") or 0),
                       (r.get("OptnTp") or "").strip() or "XX", _n(r.get("OpnPric")), _n(r.get("HghPric")),
                       _n(r.get("LwPric")), _n(r.get("ClsPric")), _n(r.get("SttlmPric")), _n(r.get("TtlTradgVol")),
                       _n(r.get("OpnIntrst")), _n(r.get("ChngInOpnIntrst")), _n(r.get("UndrlygPric")),
                       _n(r.get("NewBrdLotQty")), "nse-bhavcopy")
            else:
                kind = (r.get("INSTRUMENT") or "").strip()
                if kind not in ("FUTIDX", "OPTIDX", "FUTSTK", "OPTSTK"):
                    continue
                yield (day.isoformat(), kind, r["SYMBOL"].strip(), _d(r["EXPIRY_DT"]), float(r.get("STRIKE_PR") or 0),
                       (r.get("OPTION_TYP") or "XX").strip(), _n(r.get("OPEN")), _n(r.get("HIGH")), _n(r.get("LOW")),
                       _n(r.get("CLOSE")), _n(r.get("SETTLE_PR")), _n(r.get("CONTRACTS")), _n(r.get("OPEN_INT")),
                       _n(r.get("CHG_IN_OI")), None, None, "nse-bhavcopy")
        except (KeyError, ValueError):
            continue


def fetch(d: dt.date, missing: set[str]) -> Path | None:
    url, name = url_and_name(d)
    dst = STORE / f"{d:%Y}" / name
    if dst.is_file() and dst.stat().st_size > 0:
        return dst
    if d.isoformat() in missing:
        return None
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_suffix(".part")
            tmp.write_bytes(data)
            zipfile.ZipFile(tmp).testzip()
            tmp.replace(dst)
            return dst
        except urllib.error.HTTPError as e:
            if e.code == 404:
                missing.add(d.isoformat())
                return None
            time.sleep(5 * (attempt + 1))
        except (OSError, zipfile.BadZipFile):
            time.sleep(5 * (attempt + 1))
    log("bhav", "WARN", f"{d}: could not fetch {url}")
    return None


def loaded_days(ch: CH) -> set[str]:
    return set(ch.q(f"SELECT DISTINCT day FROM {DB}.nse_bhav_fo").split())


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--from", dest="d0", default="")
    ap.add_argument("--to", dest="d1", default="")
    ap.add_argument("--reload", action="store_true", help="load every saved file again")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--force", action="store_true", help="run in market hours too")
    a = ap.parse_args(argv)
    today = ist_now().date()
    d1 = dt.date.fromisoformat(a.d1) if a.d1 else today
    d0 = dt.date.fromisoformat(a.d0) if a.d0 else d1 - dt.timedelta(days=10)
    days = [d0 + dt.timedelta(days=i) for i in range((d1 - d0).days + 1)]
    days = [d for d in days if d.weekday() < 5 and not (d == today and ist_now().time() < dt.time(18, 30))]
    if not a.go:
        print(f"would fetch NSE F&O bhavcopy for {len(days)} weekdays {d0}..{d1} into {STORE} and load {DB}.nse_bhav_fo")
        return 0
    if in_market_hours(ist_now()) and not a.force:
        print("market hours (09:00-15:35 IST): not now (--force overrides)")
        return 0
    ch = CH()
    if not ch.ping():
        print("ClickHouse is not answering")
        return 1
    ch.q(DDL)
    STORE.mkdir(parents=True, exist_ok=True)
    mpath = STORE / "missing.txt"
    missing = set(mpath.read_text().split()) if mpath.is_file() else set()
    have = set() if a.reload else loaded_days(ch)
    n_days = n_rows = 0
    batch: list[tuple] = []
    for d in days:
        if d.isoformat() in have:
            continue
        cached = (STORE / f"{d:%Y}" / url_and_name(d)[1]).is_file()
        z = fetch(d, missing)
        if not cached:
            time.sleep(1.0)        # polite to the archive
        if z is None:
            continue
        batch += list(rows_of(z, d))
        n_days += 1
        if len(batch) > 300_000:
            n_rows += ch.insert_rows("nse_bhav_fo", COLS, batch)
            batch = []
    if batch:
        n_rows += ch.insert_rows("nse_bhav_fo", COLS, batch)
    mpath.write_text("\n".join(sorted(missing)) + "\n")
    log("bhav", "INFO", f"NSE bhavcopy: {n_days} day(s), {n_rows} rows into {DB}.nse_bhav_fo ({d0}..{d1})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
