#!/usr/bin/env python3
"""research/oi/first_quotes.py -- every option quote of the session's first minute (HYPOTHESES_TRADES.md, addendum 4).

Runs on the server, after the day's 16:20 load: reads the recorder's ticks from ClickHouse, writes nothing there.
One row a quote with a bid and an ask, from 09:15:00 to 09:16:00 by the time the server got it: the milliseconds since
09:15:00, bid, ask, and whether the bid was for a whole lot. study_trades_first.py measures from it what a machine
gets that sells seconds after the open.

    research/oi/first_quotes.py --from 2026-11-04 --to 2026-12-29     -> data/research/oi/first_quotes.csv.gz
    research/oi/first_quotes.py --from 2026-11-04 --to 2026-12-29 --count     # how many quotes a day, no price
"""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ops" / "linux"))
sys.path.insert(0, str(ROOT / "research" / "oi"))

OUT = ROOT / "data" / "research" / "oi" / "first_quotes.csv.gz"
LIGHT = "SETTINGS max_threads = 1, max_memory_usage = 700000000"


def sql(db: str, day: dt.date, tz: str, count: bool, lot: dict) -> str:
    """One day's first minute; `count` = per index how many contracts and quotes, no price."""
    t0 = f"toDateTime64('{day} 09:15:00', 3, '{tz}')"
    where = (f"day = toDate('{day}') AND event = 'quote' AND time >= {t0} AND time <= {t0} + 60 AND bid > 0 AND ask > 0 "
             "AND match(fyers, '^NSE:(NIFTY|BANKNIFTY)[0-9].*(CE|PE)$')")
    if count:
        return (f"SELECT if(fyers LIKE 'NSE:BANK%', 'BANKNIFTY', 'NIFTY') AS u, uniqExact(fyers), "
                f"uniqExactIf(fyers, time <= {t0} + 5), count() FROM {db}.ticks WHERE {where} GROUP BY u ORDER BY u {LIGHT}")
    return (f"SELECT day, fyers, dateDiff('millisecond', {t0}, time) AS ms, bid, ask, "
            f"bid_qty >= if(fyers LIKE 'NSE:BANK%', {lot['BANKNIFTY']}, {lot['NIFTY']}) AS lot "
            f"FROM {db}.ticks WHERE {where} ORDER BY fyers, time, recv_time {LIGHT}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--from", dest="since", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--to", type=dt.date.fromisoformat, required=True)
    ap.add_argument("--count", action="store_true", help="contracts and quotes a day only")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    import timeframes as tf
    from datalib import CH
    from tsdb import DB, TZ
    ch = CH()
    rows = []
    for i in range((a.to - a.since).days + 1):
        day = a.since + dt.timedelta(days=i)
        got = ch.q(sql(DB, day, TZ, a.count, tf.LOT)).splitlines() if day.weekday() < 5 else []
        if a.count:
            print(day, "; ".join("{} {} contracts, {} in 5 s, {} quotes".format(*x.split("\t")) for x in got) or "nothing")
        elif got:
            rows += got
            print(day, len(got), "quotes")
    if a.count:
        return 0
    a.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = a.out.with_suffix(".tmp")
    with gzip.open(tmp, "wt") as f:
        f.write("day,fyers,ms,bid,ask,lot\n")
        f.writelines(x.replace("\t", ",") + "\n" for x in rows)
    tmp.replace(a.out)
    print(f"{a.out}: {len(rows)} quotes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
