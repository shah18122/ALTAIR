#!/usr/bin/env python3
"""ops/linux/tsdb.py -- load ALTAIR's market data into ClickHouse (a time-series DB).

The files stay the source of truth and the backup: tapes in data/store/tapes,
the decoded day in data/store/ticks, FYERS history in data/store/fyers, the
altair-data git copy and the S3 mirror are all unchanged. This only COPIES them
into ClickHouse so research can ask SQL of years of ticks in seconds. Nothing on
the hot path writes here: the recorder, the feed and the engine do not know it
exists, and a ClickHouse that is down or missing changes nothing for them.

    ops/linux/tsdb.py status                       # is ClickHouse up, what is loaded
    ops/linux/tsdb.py load --day 2026-12-04 --go   # one day: ticks, quotes, books, 1m bars, depth, IV
    ops/linux/tsdb.py load --days 30 --go          # the last 30 days that have tapes (skips loaded days)
    ops/linux/tsdb.py history --go                 # every FYERS history.csv (replaced atomically)
    ops/linux/tsdb.py load --day D --replace --go  # load a day again (deletes that day's rows first)

Without --go it prints what it would do. altair-tsdb.timer runs `load --days 3 --go`
and `history --go` at 16:20 IST on weekdays, after the 15:47 push, nice 19 and idle
I/O, never in market hours (09:00-15:35 IST, unless --force).

Tick-level rows (trades, quotes, books) are decoded from the day's tapes into a
temporary folder (`altair_store decode --ticks`), loaded, and the folder is deleted:
the production store is not touched and keeps no extra GBs.

Tables (database `altair`), every one partitioned by month and ordered by
(instrument, time):
    trades, quotes, books      every tick the recorder saw (books: the levels as text)
    bars_1m, depth_1m          the decoded 1-minute bars and order-book features
    vol_1m, chain_iv_1m        per-minute IV, RV, VIX and the option chain's IV/greeks
    fyers_history              every FYERS candle series (series = its folder)
Columns come from each CSV's header, so a new column in a file becomes a new
column in the table (ALTER ... ADD COLUMN), never a failed load. Time columns are
DateTime64(3, 'Asia/Kolkata'); names and labels are strings; all else Float64.

Connection: http://127.0.0.1:8123 (ALTAIR_CLICKHOUSE_URL), user `default`
(ALTAIR_CLICKHOUSE_USER), password from /etc/altair/clickhouse.env if present
(ALTAIR_CLICKHOUSE_PASSWORD; never logged). ClickHouse listens on localhost only
(ops/clickhouse/altair.xml).
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import http.client
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now, log, tool  # noqa: E402

DB = "altair"
TZ = "Asia/Kolkata"
# Files of one decoded day -> table. Tick files come from `decode --ticks` only.
DAY_FILES = {
    "trades.csv": "trades",
    "quotes.csv": "quotes",
    "books.csv": "books",
    "bars_1m.csv": "bars_1m",
    "depth_1m.csv": "depth_1m",
    "vol_1m.csv": "vol_1m",
    "chain_iv_1m.csv": "chain_iv_1m",
}
TICK_FILES = ("trades.csv", "quotes.csv", "books.csv")
# The first of these a table has is its row time (the ORDER BY's last key).
ROW_TIME = ("recv_time", "time", "time_end")
TIME_COLS = {"time", "recv_time", "exch_time", "feed_time", "last_trade_time", "time_end"}
# Labels: kept as text. Everything else is a number.
LABEL_COLS = {"fyers", "source", "kind", "underlying", "expiry", "right", "price_from", "series"}
TEXT_COLS = {"levels", "bids", "asks", "why"}
KEY_COLS = ("series", "fyers", "underlying")
MARKET_OPEN, MARKET_CLOSE = dt.time(9, 0), dt.time(15, 35)


# ---- SQL building (pure, unit-tested) -----------------------------------------------

def ident(name: str) -> str:
    if not name or not all(c.isalnum() or c == "_" for c in name):
        raise ValueError(f"not a plain column name: {name!r}")
    return f"`{name}`"


def col_type(name: str, row_time: str) -> str:
    if name in TIME_COLS:
        t = f"DateTime64(3, '{TZ}')"
        return t if name == row_time else f"Nullable({t})"
    if name == "day":
        return "Date"
    if name in LABEL_COLS:
        return "LowCardinality(String)"
    if name in TEXT_COLS:
        return "String CODEC(ZSTD(3))"
    if name == "exch_time_is_recv":
        return "UInt8"
    return "Nullable(Float64)"


def col_expr(name: str, row_time: str) -> str:
    """How one String column of the CSV becomes its typed value."""
    c = ident(name)
    if name in TIME_COLS:
        e = f"parseDateTime64BestEffortOrNull({c}, 3, '{TZ}')"
        return f"assumeNotNull({e})" if name == row_time else e
    if name in LABEL_COLS or name in TEXT_COLS:
        return f"ifNull({c}, '')"
    if name == "exch_time_is_recv":
        return f"toUInt8(ifNull(toUInt8OrNull({c}), 0))"
    return f"toFloat64OrNull({c})"


def row_time_of(header: list[str]) -> str:
    for t in ROW_TIME:
        if t in header:
            return t
    raise ValueError(f"no time column in {header}")


def create_sql(table: str, header: list[str]) -> str:
    rt = row_time_of(header)
    cols = [c for c in header if c != "day"]
    key = next((k for k in KEY_COLS if k in cols), None)
    order = f"({ident(key)}, {ident(rt)})" if key else f"({ident(rt)})"
    body = ",\n  ".join([f"`day` Date"] + [f"{ident(c)} {col_type(c, rt)}" for c in cols])
    return (f"CREATE TABLE IF NOT EXISTS {DB}.{ident(table)} (\n  {body}\n) ENGINE = MergeTree"
            f" PARTITION BY toYYYYMM(day) ORDER BY {order} SETTINGS index_granularity = 8192")


def add_columns_sql(table: str, header: list[str], have: set[str]) -> list[str]:
    rt = row_time_of(header)
    return [f"ALTER TABLE {DB}.{ident(table)} ADD COLUMN IF NOT EXISTS {ident(c)} {col_type(c, rt)}"
            for c in header if c not in have and c != "day"]


def insert_sql(table: str, header: list[str], day: str | None, source: str = "input",
               extra: dict[str, str] | None = None) -> str:
    """INSERT ... SELECT from the CSV, every field read as text and typed here.

    `day` given: every row gets it (a tick file of that session). None: the row's
    own date. `extra`: constant label columns (fyers_history's series).
    """
    rt = row_time_of(header)
    extra = extra or {}
    structure = ", ".join(f"{ident(c)} Nullable(String)" for c in header)
    names = ["day"] + list(header) + list(extra)
    day_e = f"toDate('{dt.date.fromisoformat(day).isoformat()}')" if day else f"toDate({col_expr(rt, rt)})"
    exprs = [day_e] + [col_expr(c, rt) for c in header] + [quote(v) for v in extra.values()]
    src = f"input('{structure}')" if source == "input" else source.replace("@STRUCT@", structure)
    where = f" WHERE {col_expr(rt, '-')} IS NOT NULL"
    tail = " FORMAT CSVWithNames" if source == "input" else ""
    return (f"INSERT INTO {DB}.{ident(_table_only(table))} ({', '.join(ident(n) for n in names)}) "
            f"SELECT {', '.join(exprs)} FROM {src}{where}{tail}")


def _table_only(t: str) -> str:
    return t.split(".")[-1]


def quote(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def read_header(path: Path) -> list[str]:
    op = gzip.open if path.suffix == ".gz" else open
    with op(path, "rt", encoding="utf-8", errors="replace") as f:
        line = f.readline().strip().lstrip("﻿")
    return [h.strip() for h in line.split(",")] if line else []


def in_market_hours(now: dt.datetime) -> bool:
    return now.weekday() < 5 and MARKET_OPEN <= now.time() < MARKET_CLOSE


# ---- ClickHouse over HTTP (no client library) --------------------------------------

class ClickHouse:
    def __init__(self) -> None:
        env = _read_env(Path("/etc/altair/clickhouse.env"))
        url = os.environ.get("ALTAIR_CLICKHOUSE_URL", env.get("ALTAIR_CLICKHOUSE_URL", "http://127.0.0.1:8123"))
        u = urllib.parse.urlparse(url)
        self.host, self.port = u.hostname or "127.0.0.1", u.port or 8123
        self.user = os.environ.get("ALTAIR_CLICKHOUSE_USER", env.get("ALTAIR_CLICKHOUSE_USER", "default"))
        self.password = os.environ.get("ALTAIR_CLICKHOUSE_PASSWORD", env.get("ALTAIR_CLICKHOUSE_PASSWORD", ""))

    def _post(self, sql: str, body=None, timeout: float = 3600) -> str:
        params = {"query": sql, "date_time_input_format": "best_effort",
                  "input_format_csv_empty_as_default": "1", "input_format_with_names_use_header": "1",
                  "input_format_skip_unknown_fields": "1", "max_insert_threads": "1", "max_threads": "2",
                  # FYERS history spans years of monthly partitions in one file.
                  "max_partitions_per_insert_block": "1000",
                  # Small insert blocks: a 1M-row block of 50-level books alone
                  # took ClickHouse past its memory cap (2026-12-14..16).
                  "max_insert_block_size": "65536", "min_insert_block_size_rows": "65536",
                  "min_insert_block_size_bytes": str(32 << 20)}
        c = http.client.HTTPConnection(self.host, self.port, timeout=timeout)
        headers = {"X-ClickHouse-User": self.user, "X-ClickHouse-Key": self.password}
        if body is not None:
            headers["Transfer-Encoding"] = "chunked"
        c.request("POST", "/?" + urllib.parse.urlencode(params), body=body, headers=headers,
                  encode_chunked=body is not None)
        r = c.getresponse()
        text = r.read().decode("utf-8", "replace")
        c.close()
        if r.status != 200:
            raise RuntimeError(f"ClickHouse {r.status}: {text.strip()[:400]}")
        return text

    def q(self, sql: str) -> str:
        return self._post(sql)

    def ping(self) -> bool:
        try:
            return self._post("SELECT 1", timeout=3).strip() == "1"
        except (OSError, RuntimeError):
            return False

    def insert_file(self, sql: str, path: Path) -> None:
        op = gzip.open if path.suffix == ".gz" else open

        def chunks():
            with op(path, "rb") as f:
                while True:
                    b = f.read(4 << 20)
                    if not b:
                        return
                    yield b
        self._post(sql, body=chunks())

    def columns(self, table: str) -> set[str]:
        out = self.q(f"SELECT name FROM system.columns WHERE database = {quote(DB)} AND table = {quote(table)}")
        return set(out.split())


def _read_env(p: Path) -> dict[str, str]:
    try:
        lines = p.read_text().splitlines()
    except OSError:
        return {}
    out = {}
    for ln in lines:
        if "=" in ln and not ln.lstrip().startswith("#"):
            k, v = ln.split("=", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def ensure_table(ch: ClickHouse, table: str, header: list[str]) -> None:
    ch.q(create_sql(table, header))
    for s in add_columns_sql(table, header, ch.columns(table)):
        ch.q(s)


# ---- jobs ---------------------------------------------------------------------------

def day_loaded(ch: ClickHouse, day: str) -> bool:
    try:
        n = ch.q(f"SELECT count() FROM {DB}.trades WHERE day = toDate({quote(day)})").strip()
        return n not in ("", "0")
    except RuntimeError:
        return False


def load_day(ch: ClickHouse | None, day: str, go: bool, replace: bool) -> int:
    tapes = ROOT / "data" / "store" / "tapes" / day
    store_day = ROOT / "data" / "store" / "ticks" / day
    if not tapes.is_dir() and not store_day.is_dir():
        print(f"{day}: no tapes and no decoded day; nothing to load")
        return 0
    if not go:
        print(f"{day}: would decode {tapes} with --ticks into a temp folder, then load "
              f"{', '.join(DAY_FILES.values())} into ClickHouse database {DB}")
        return 0
    assert ch is not None
    if day_loaded(ch, day) and not replace:
        print(f"{day}: already loaded (--replace to load it again)")
        return 0
    tmp = Path(tempfile.mkdtemp(prefix=f"altair-tsdb-{day}-"))
    try:
        src = store_day
        if tapes.is_dir():
            exe = tool("altair_store")
            if not exe.is_file():
                log("tsdb", "ERROR", f"no {exe}: build it first (ops/build.sh)")
                return 1
            rc = subprocess.run([str(exe), "decode", "--day", day, "--ticks", "--tapes", str(tapes), "--root", str(tmp)],
                                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, cwd=ROOT).returncode
            dec = tmp / "data" / "store" / "ticks" / day
            if rc != 0 or not dec.is_dir():
                log("tsdb", "ERROR", f"{day}: altair_store decode --ticks exit {rc}; nothing loaded")
                return 1
            src = dec
        if replace:
            for t in DAY_FILES.values():
                try:
                    ch.q(f"DELETE FROM {DB}.{ident(t)} WHERE day = toDate({quote(day)})")
                except RuntimeError:
                    pass   # the table does not exist yet
        loaded = []
        # Ticks first: `trades` holding the day is what marks it loaded.
        for name in sorted(DAY_FILES, key=lambda n: n != "trades.csv"):
            f = src / name
            if not f.is_file():
                f = src / (name + ".gz")
            if not f.is_file():
                continue
            header = read_header(f)
            if not header:
                continue
            table = DAY_FILES[name]
            ensure_table(ch, table, header)
            ch.insert_file(insert_sql(table, header, day if name in TICK_FILES else None), f)
            loaded.append(table)
        log("tsdb", "INFO", f"{day}: loaded {', '.join(loaded) or 'nothing'} into ClickHouse")
        return 0
    except (OSError, RuntimeError, ValueError) as e:
        log("tsdb", "ERROR", f"{day}: {e}")
        # Drop the half-loaded day: `trades` holding it would mark it loaded and
        # the next run would skip it, leaving quotes/books short for good.
        for t in DAY_FILES.values():
            try:
                ch.q(f"DELETE FROM {DB}.{ident(t)} WHERE day = toDate({quote(day)})")
            except RuntimeError:
                pass
        return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def load_history(ch: ClickHouse | None, go: bool) -> int:
    base = ROOT / "data" / "store" / "fyers"
    files = sorted(base.glob("**/history.csv"))
    if not go:
        print(f"would load {len(files)} FYERS history files into {DB}.fyers_history (replaced atomically)")
        return 0
    assert ch is not None
    if not files:
        print("no FYERS history files")
        return 0
    try:
        ch.q(f"DROP TABLE IF EXISTS {DB}.fyers_history_new")
        for f in files:
            header = read_header(f)
            if not header or "series" in header:
                continue
            series = str(f.parent.relative_to(base)).replace(os.sep, "/")
            ensure_table(ch, "fyers_history_new", ["series"] + header)
            ch.insert_file(insert_sql("fyers_history_new", header, None, extra={"series": series}), f)
        ch.q(f"CREATE TABLE IF NOT EXISTS {DB}.fyers_history AS {DB}.fyers_history_new")
        ch.q(f"EXCHANGE TABLES {DB}.fyers_history_new AND {DB}.fyers_history")
        ch.q(f"DROP TABLE IF EXISTS {DB}.fyers_history_new")
        log("tsdb", "INFO", f"FYERS history: {len(files)} series loaded into ClickHouse")
        return 0
    except (OSError, RuntimeError, ValueError) as e:
        log("tsdb", "ERROR", f"FYERS history: {e}")
        return 1


def status(ch: ClickHouse) -> int:
    if not ch.ping():
        print(f"ClickHouse is not answering on {ch.host}:{ch.port} (sudo ops/linux/clickhouse_setup.sh --go installs it)")
        return 1
    print(ch.q("SELECT version()").strip(), "on", f"{ch.host}:{ch.port}")
    print(ch.q(f"SELECT table, sum(rows) AS rows, formatReadableSize(sum(data_compressed_bytes)) AS disk, "
               f"formatReadableSize(sum(data_uncompressed_bytes)) AS raw, min(min_date) AS first, max(max_date) AS last "
               f"FROM system.parts WHERE database = {quote(DB)} AND active GROUP BY table ORDER BY table "
               f"FORMAT PrettyCompactMonoBlock"))
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", choices=("status", "load", "history"))
    ap.add_argument("--day", default="")
    ap.add_argument("--days", type=int, default=0, help="the last N days that have tapes")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--force", action="store_true", help="run in market hours too")
    a = ap.parse_args(argv)

    ch = ClickHouse()
    if a.job == "status":
        return status(ch)
    if a.go and in_market_hours(ist_now()) and not a.force:
        print("market hours (09:00-15:35 IST): not loading now (--force overrides)")
        return 0
    if a.go:
        if not ch.ping():
            log("tsdb", "WARN", "ClickHouse is not running: nothing loaded (the files are unchanged)")
            return 0
        ch.q(f"CREATE DATABASE IF NOT EXISTS {DB}")
    if a.job == "history":
        return load_history(ch if a.go else None, a.go)
    days = [a.day] if a.day else []
    if a.days > 0:
        tapes = ROOT / "data" / "store" / "tapes"
        days = sorted(p.name for p in tapes.glob("????-??-??") if p.is_dir())[-a.days:] if tapes.is_dir() else []
    if not days:
        days = [ist_now().date().isoformat()]
    rc = 0
    for d in days:
        dt.date.fromisoformat(d)
        rc |= load_day(ch if a.go else None, d, a.go, a.replace)
    return rc


if __name__ == "__main__":
    sys.exit(main())
