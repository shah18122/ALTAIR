"""Resumable downloader for the US options short-premium study (see HYPOTHESES.md).

Source: London Strategic Edge (free key), tagged source "lse". Never merged with
FYERS series. The key is read from $LSE_KEY_FILE (default ~/.config/lse_key);
it is never printed or written anywhere else.

Everything is cached under $USOPT_CACHE (default ./cache):
  under/<SYM>_<YEAR>.csv           1-minute underlying bars, times in UTC
  opt/<YYYY-MM-DD>/<OCC>.csv       1-minute bars of one contract on one day
  opt/<YYYY-MM-DD>/<OCC>.none      marker: contract does not exist / no rows
"""
import csv
import os
import sys
import time
from pathlib import Path

from lse import LSE
from lse.data3 import LSEError

CACHE = Path(os.environ.get("USOPT_CACHE", "cache"))
KEY_FILE = Path(os.environ.get("LSE_KEY_FILE", os.path.expanduser("~/.config/lse_key")))
FIRST, LAST = "2016-12-27", "2026-12-23"  # free key: 10 years back from 2026-12-24
MIN_GAP = 1.05  # seconds between API calls: the free plan allows 60 a minute

_client = None
_last = 0.0
calls = 0


def client():
    global _client
    if _client is None:
        _client = LSE(KEY_FILE.read_text().strip())
    return _client


def _throttle():
    global _last, calls
    wait = _last + MIN_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    _last = time.time()
    calls += 1


def _rows(market, symbol, tf, start, end):
    for attempt in range(6):
        _throttle()
        try:
            return client().rows(market, symbol, tf, start, end)
        except LSEError as e:
            if str(e).startswith("[404]") or e.code in (404, "404") or "not available" in str(e) or "data-unavailable" in str(e) \
                    or "date-not-trading" in str(e):
                return []
            if "403" in str(e):
                raise
            if "429" in str(e) or "rate" in str(e).lower():
                time.sleep(30 * (attempt + 1))
                continue
            time.sleep(5 * (attempt + 1))
        except Exception:  # network hiccup
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"giving up on {market} {symbol} {start}")


def _write(path, rows):
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "w", newline="") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    tmp.replace(path)


def underlying(market, sym, year, tf="1m"):
    path = CACHE / "under" / (f"{sym}_{year}.csv" if tf == "1m" else f"{sym}_{tf}_{year}.csv")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = []
        for a, b in ((f"{year}-01-01", f"{year}-06-30"), (f"{year}-07-01", f"{year}-12-31")):
            a, b = max(a, FIRST), min(b, LAST)
            if a <= b:
                rows += _rows(market, sym, tf, a, b)
        _write(path, rows)
    return path


def occ(root, day, cp, strike):
    """OCC ticker without padding, e.g. SPY240614C00540000."""
    return f"{root}{day[2:4]}{day[5:7]}{day[8:10]}{cp}{int(round(strike * 1000)):08d}"


def option_day(ticker, day):
    """Path of the cached 1m bars of `ticker` on `day`, or None if it has none."""
    d = CACHE / "opt" / day
    path, none = d / f"{ticker}.csv", d / f"{ticker}.none"
    if path.exists():
        return path
    if none.exists():
        return None
    d.mkdir(parents=True, exist_ok=True)
    rows = _rows("us_options", client()._occ(ticker), "1m", day, day)
    if not rows:
        none.touch()
        return None
    _write(path, rows)
    return path


if __name__ == "__main__":
    print(client()._json("/v3/usage")["rows"], file=sys.stderr)
