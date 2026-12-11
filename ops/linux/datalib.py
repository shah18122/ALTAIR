#!/usr/bin/env python3
"""ops/linux/datalib.py -- every ALTAIR data source in ONE ClickHouse library, on one timeline.

tsdb.py already copies the recorder's day (ticks, quotes, books, 1m bars, depth, IV)
into ClickHouse. This adds everything else and lines it all up:

    fyers_candles   every FYERS candle series (index, VIX, continuous futures; 1m..1d):
                    data/store/fyers/**/{history,<day>}.csv + altair-data candles/
    fyers_chain_1m  FYERS 1-minute bars of each saved option chain (every strike, every
                    expiry FYERS listed that day): data/store/fyers_chain/<day>/ (else altair-data)
    chain_snap      the 09:20 and 15:27 FYERS chain snapshots (bid/ask/ltp)
    other_1m        drive-ticks and dataset bars (altair-data merged/). NOT FYERS: kept apart;
                    drive-ticks enters the timeline only where FYERS has nothing, flagged
    timeline_1m     ONE row per (symbol, minute), 09:15-15:29 IST, by ticklib.py's rule: our
                    FYERS-feed ticks when they agree with FYERS's 1m bar, else FYERS, else
                    drive-ticks; `source` and `flag` say which. 5m-1d and conflicts: ticklib.py.
    gaps (report)   per trading day: what each source has and what is missing
                    -> data/live/chsim/gaps.csv and gaps.md

    ops/linux/datalib.py load --go        # (re)load every source above (idempotent)
    ops/linux/datalib.py timeline --go    # rebuild timeline_1m from what is loaded
    ops/linux/datalib.py gaps             # write the gap report (read-only)
    ops/linux/datalib.py all --go         # load + timeline + gaps (altair-tsdb.service runs this)

The files stay the source of truth and the backup (and stay in altair-data); ClickHouse
is a copy. Not in market hours (09:00-15:35 IST) unless --force.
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now, log  # noqa: E402
from tsdb import DB, TZ, ClickHouse, in_market_hours, quote  # noqa: E402

GIT = Path("/srv/altair-data")
OUT = ROOT / "data" / "live" / "chsim"
T64 = f"DateTime64(3, '{TZ}')"
SESSION = "(toHour(time) * 60 + toMinute(time)) BETWEEN 555 AND 929"   # 09:15-15:29 IST

# FYERS candle series folder -> the symbol it is in the timeline.
SERIES = {
    "spot/nifty": ("NSE:NIFTY50-INDEX", "NIFTY", "index"),
    "spot/banknifty": ("NSE:NIFTYBANK-INDEX", "BANKNIFTY", "index"),
    "spot/indiavix": ("NSE:INDIAVIX-INDEX", "INDIAVIX", "index"),
    "fut/nifty": ("NSE:NIFTY-FUT1", "NIFTY", "future_cont"),       # FYERS continuous front month
    "fut/banknifty": ("NSE:BANKNIFTY-FUT1", "BANKNIFTY", "future_cont"),
}
KIND = {"SPOT": "index", "VIX": "index", "FUT": "future", "CE": "call", "PE": "put"}

DDL = {
    "fyers_candles": f"""CREATE TABLE IF NOT EXISTS {DB}.fyers_candles (
        series LowCardinality(String), tf LowCardinality(String), fyers LowCardinality(String),
        time {T64}, open Float64, high Float64, low Float64, close Float64, volume Float64,
        oi Nullable(Float64), src LowCardinality(String))
        ENGINE = ReplacingMergeTree PARTITION BY toYear(time) ORDER BY (series, tf, time)""",
    "fyers_chain_1m": f"""CREATE TABLE IF NOT EXISTS {DB}.fyers_chain_1m (
        day Date, underlying LowCardinality(String), fyers LowCardinality(String),
        kind LowCardinality(String), expiry LowCardinality(String), strike Float64,
        time {T64}, open Float64, high Float64, low Float64, close Float64, volume Float64,
        src LowCardinality(String))
        ENGINE = ReplacingMergeTree PARTITION BY toYYYYMM(day) ORDER BY (underlying, fyers, time)""",
    "chain_snap": f"""CREATE TABLE IF NOT EXISTS {DB}.chain_snap (
        day Date, snap_time {T64}, fyers LowCardinality(String), underlying LowCardinality(String),
        kind LowCardinality(String), expiry LowCardinality(String), strike Float64,
        ltp Nullable(Float64), bid Nullable(Float64), ask Nullable(Float64), volume Nullable(Float64),
        open Nullable(Float64), high Nullable(Float64), low Nullable(Float64), prev_close Nullable(Float64))
        ENGINE = ReplacingMergeTree PARTITION BY toYYYYMM(day) ORDER BY (underlying, fyers, snap_time)""",
    "other_1m": f"""CREATE TABLE IF NOT EXISTS {DB}.other_1m (
        source LowCardinality(String), series LowCardinality(String), fyers LowCardinality(String),
        time {T64}, open Float64, high Float64, low Float64, close Float64, volume Float64,
        oi Nullable(Float64), flag LowCardinality(String))
        ENGINE = ReplacingMergeTree PARTITION BY toYear(time) ORDER BY (source, series, time)""",
    "timeline_1m": f"""CREATE TABLE IF NOT EXISTS {DB}.timeline_1m (
        day Date, time {T64}, fyers LowCardinality(String), underlying LowCardinality(String),
        kind LowCardinality(String), expiry LowCardinality(String), strike Float64,
        open Float64, high Float64, low Float64, close Float64, volume Float64,
        oi Nullable(Float64), source LowCardinality(String), sources UInt8)
        ENGINE = MergeTree PARTITION BY toYear(day) ORDER BY (underlying, kind, fyers, time)""",
}


class CH(ClickHouse):
    """tsdb's client, plus inserts of rows built here (TSV, no temp files)."""

    def insert_rows(self, table: str, cols: list[str], rows) -> int:
        n = 0

        def chunks():
            nonlocal n
            buf = io.StringIO()
            for r in rows:
                buf.write("\t".join("\\N" if v is None or v == "" else str(v) for v in r))
                buf.write("\n")
                n += 1
                if buf.tell() > (4 << 20):
                    yield buf.getvalue().encode()
                    buf = io.StringIO()
            if buf.tell():
                yield buf.getvalue().encode()
        sql = (f"INSERT INTO {DB}.{table} ({', '.join(cols)}) "
               f"SETTINGS max_partitions_per_insert_block = 1000, date_time_input_format = 'best_effort' FORMAT TabSeparated")
        self._post(sql, body=chunks())
        return n


def _open(p: Path):
    return gzip.open(p, "rt", newline="") if p.suffix == ".gz" else open(p, newline="")


def _num(s: str):
    s = (s or "").strip()
    return s if s not in ("", "nan", "NaN", "None") else None


def _ts(s: str) -> str:
    """ISO with offset -> 'YYYY-MM-DD HH:MM:SS' IST (ClickHouse reads it in the column's zone)."""
    s = s.strip()
    t = dt.datetime.fromisoformat(s)
    if t.tzinfo is not None:
        t = t.astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30))).replace(tzinfo=None)
    return t.strftime("%Y-%m-%d %H:%M:%S")


# ---- loaders --------------------------------------------------------------------------

def load_candles(ch: CH) -> int:
    ch.q(f"TRUNCATE TABLE IF EXISTS {DB}.fyers_candles")
    total = 0
    for base, src in ((ROOT / "data" / "store" / "fyers", "store"), (GIT / "candles", "altair-data")):
        if not base.is_dir():
            continue
        for tfdir in sorted(p for p in base.glob("*/*/*") if p.is_dir()):
            series = f"{tfdir.parent.parent.name}/{tfdir.parent.name}"
            if series not in SERIES:
                continue
            sym = SERIES[series][0]
            files = sorted(tfdir.glob("*.csv")) + sorted(tfdir.glob("*.csv.gz"))

            def rows(files=files, series=series, tf=tfdir.name, sym=sym, src=src):
                for f in files:
                    with _open(f) as fh:
                        rd = csv.DictReader(fh)
                        for r in rd:
                            try:
                                yield (series, tf, sym, _ts(r["time"]), r["open"], r["high"], r["low"], r["close"],
                                       _num(r.get("volume")) or 0, _num(r.get("oi")), src)
                            except (KeyError, ValueError):
                                continue
            total += ch.insert_rows("fyers_candles", ["series", "tf", "fyers", "time", "open", "high", "low", "close",
                                                      "volume", "oi", "src"], rows())
    log("datalib", "INFO", f"fyers_candles: {total} rows")
    return total


def _chain_days() -> dict[str, Path]:
    days: dict[str, Path] = {}
    for base in (GIT / "fyers_chain", ROOT / "data" / "store" / "fyers_chain"):   # store wins
        if base.is_dir():
            for d in base.glob("????-??-??"):
                if any(d.glob("*_1m.csv*")):
                    days[d.name] = d
    return dict(sorted(days.items()))


def load_chain(ch: CH) -> int:
    ch.q(f"TRUNCATE TABLE IF EXISTS {DB}.fyers_chain_1m")
    total = 0
    for day, d in _chain_days().items():
        for bars in sorted(d.glob("*_1m.csv*")):
            under = bars.name.split("_1m")[0]
            meta_p = next((p for p in (d / f"{under}.csv", d / f"{under}.csv.gz") if p.is_file()), None)
            meta: dict[str, tuple[str, str, str]] = {}
            if meta_p:
                with _open(meta_p) as fh:
                    for r in csv.DictReader(fh):
                        meta[r["ticker"]] = (r.get("kind", ""), r.get("expiry", ""), r.get("strike", "0") or "0")

            def rows(bars=bars, meta=meta, under=under, day=day, src="store" if "store" in str(d) else "altair-data"):
                with _open(bars) as fh:
                    for r in csv.DictReader(fh):
                        t = r.get("ticker", "")
                        k, e, s = meta.get(t, ("", "", "0"))
                        u = "INDIAVIX" if k == "VIX" else under
                        try:
                            yield (day, u, t, KIND.get(k, k.lower()), e, float(s), _ts(r["time"]), r["open"], r["high"],
                                   r["low"], r["close"], _num(r.get("volume")) or 0, src)
                        except (KeyError, ValueError):
                            continue
            total += ch.insert_rows("fyers_chain_1m", ["day", "underlying", "fyers", "kind", "expiry", "strike", "time",
                                                       "open", "high", "low", "close", "volume", "src"], rows())
    log("datalib", "INFO", f"fyers_chain_1m: {total} rows")
    return total


def load_snaps(ch: CH) -> int:
    ch.q(f"TRUNCATE TABLE IF EXISTS {DB}.chain_snap")
    files: dict[tuple[str, str], Path] = {}
    for base in (GIT / "chain_snap", ROOT / "data" / "store" / "chain_snap"):
        for f in sorted(base.glob("????-??-??/*.csv*")) if base.is_dir() else []:
            files[(f.parent.name, f.name.split(".")[0])] = f
    cols = ["snap_time", "fyers", "underlying", "kind", "expiry", "strike", "ltp", "bid", "ask", "volume",
            "open", "high", "low", "prev_close"]

    def rows():
        for (day, _), f in sorted(files.items()):
            with _open(f) as fh:
                for r in csv.DictReader(fh):
                    try:
                        yield [day, _ts(r["snap_time"])] + [r.get(c, "") for c in cols[1:5]] + \
                              [float(r.get("strike") or 0)] + [_num(r.get(c)) for c in cols[6:]]
                    except (KeyError, ValueError):
                        continue
    n = ch.insert_rows("chain_snap", ["day"] + cols, rows())
    log("datalib", "INFO", f"chain_snap: {n} rows from {len(files)} snapshots")
    return n


def load_other(ch: CH) -> int:
    ch.q(f"TRUNCATE TABLE IF EXISTS {DB}.other_1m")
    total = 0
    for series, (sym, _, _) in SERIES.items():
        f = GIT / "merged" / series / "1m" / "all_sources.csv.gz"
        if not f.is_file():
            continue

        def rows(f=f, series=series, sym=sym):
            with _open(f) as fh:
                for r in csv.DictReader(fh):
                    if r.get("source") in ("fyers", None):
                        continue
                    try:
                        yield (r["source"], series, sym, _ts(r["time"]), r["open"], r["high"], r["low"], r["close"],
                               _num(r.get("volume")) or 0, _num(r.get("oi")), r.get("flag", ""))
                    except (KeyError, ValueError):
                        continue
        total += ch.insert_rows("other_1m", ["source", "series", "fyers", "time", "open", "high", "low", "close",
                                             "volume", "oi", "flag"], rows())
    log("datalib", "INFO", f"other_1m (drive-ticks, dataset; not FYERS): {total} rows")
    return total


# ---- the timeline -----------------------------------------------------------------------

def _series_case() -> tuple[str, str]:
    und = "multiIf(" + ", ".join(f"series = {quote(s)}, {quote(u)}" for s, (_, u, _) in SERIES.items()) + ", '')"
    kind = "multiIf(" + ", ".join(f"series = {quote(s)}, {quote(k)}" for s, (_, _, k) in SERIES.items()) + ", '')"
    return und, kind


def timeline_sql(year: int) -> str:
    und, kind = _series_case()
    y = f"toYear(time) = {int(year)}"
    return f"""
INSERT INTO {DB}.timeline_1m
SELECT toDate(time) AS day, time, fyers,
       argMax(u, prio) AS underlying, argMax(k, prio) AS kind, argMax(e, prio) AS expiry, argMax(s, prio) AS strike,
       argMax(o, prio), argMax(h, prio), argMax(l, prio), argMax(c, prio), argMax(v, prio),
       maxOrNull(oi) AS oi, argMax(src, prio) AS source, toUInt8(uniqExact(src)) AS sources
FROM (
    SELECT time, fyers, {und} AS u, {kind} AS k, '' AS e, 0.0 AS s, open AS o, high AS h, low AS l, close AS c,
           volume AS v, CAST(NULL, 'Nullable(Float64)') AS oi, 'fyers' AS src, 3 AS prio
    FROM {DB}.fyers_candles FINAL WHERE tf = '1m' AND {y} AND {SESSION}
    UNION ALL
    SELECT time, fyers, underlying, kind, expiry, strike, open, high, low, close, volume,
           CAST(NULL, 'Nullable(Float64)'), 'fyers', 3
    FROM {DB}.fyers_chain_1m FINAL WHERE {y} AND {SESSION}
    UNION ALL
    SELECT time, fyers, underlying, kind, expiry, ifNull(strike, 0), ifNull(open, 0), ifNull(high, 0), ifNull(low, 0),
           ifNull(close, 0), ifNull(volume, 0), oi, 'recorder', 2
    FROM {DB}.bars_1m WHERE {y} AND toYear(time) >= 2018 AND {SESSION} AND close > 0
)
GROUP BY fyers, time
SETTINGS max_partitions_per_insert_block = 1000, max_threads = 2, max_memory_usage = 2000000000
"""


def build_timeline(ch: CH) -> int:
    ch.q(f"DROP TABLE IF EXISTS {DB}.timeline_1m_new")
    ch.q(DDL["timeline_1m"].replace(f"{DB}.timeline_1m", f"{DB}.timeline_1m_new"))
    years = ch.q(f"SELECT DISTINCT toYear(time) FROM {DB}.fyers_candles WHERE tf = '1m' UNION DISTINCT "
                 f"SELECT DISTINCT toYear(time) FROM {DB}.fyers_chain_1m UNION DISTINCT "
                 f"SELECT DISTINCT toYear(time) FROM {DB}.bars_1m WHERE toYear(time) >= 2018").split()
    for y in sorted(set(int(v) for v in years)):
        ch.q(timeline_sql(y).replace(f"INTO {DB}.timeline_1m\n", f"INTO {DB}.timeline_1m_new\n"))
    ch.q(DDL["timeline_1m"])
    ch.q(f"EXCHANGE TABLES {DB}.timeline_1m_new AND {DB}.timeline_1m")
    ch.q(f"DROP TABLE IF EXISTS {DB}.timeline_1m_new")
    n = int(ch.q(f"SELECT count() FROM {DB}.timeline_1m").strip() or 0)
    log("datalib", "INFO", f"timeline_1m: {n} rows")
    return n


# ---- the gap report ---------------------------------------------------------------------

GAP_SQL = f"""
WITH
cal AS (SELECT DISTINCT day FROM {DB}.timeline_1m WHERE fyers = 'NSE:NIFTY50-INDEX' AND day >= toDate(@FROM@)
        UNION DISTINCT SELECT DISTINCT day FROM {DB}.fyers_chain_1m WHERE day >= toDate(@FROM@)
        UNION DISTINCT SELECT day FROM {DB}.trades WHERE day >= toDate(@FROM@) GROUP BY day HAVING count() > 100000),
fy AS (SELECT day,
        countIf(fyers = 'NSE:NIFTY50-INDEX') AS nifty,
        countIf(fyers = 'NSE:NIFTYBANK-INDEX') AS banknifty,
        countIf(fyers = 'NSE:INDIAVIX-INDEX') AS vix,
        countIf(fyers = 'NSE:NIFTY-FUT1') AS nifty_fut,
        countIf(fyers = 'NSE:BANKNIFTY-FUT1') AS bn_fut,
        uniqExactIf(fyers, kind IN ('call', 'put') AND source != 'recorder') AS fy_opts,
        uniqExactIf(fyers, kind IN ('call', 'put') AND source = 'recorder') AS rec_only_opts,
        countIf(oi IS NOT NULL) AS oi_rows
       FROM {DB}.timeline_1m WHERE day >= toDate(@FROM@) GROUP BY day),
tr AS (SELECT day, count() AS trades, uniqExact(fyers) AS rec_syms,
        formatDateTime(min(recv_time), '%H:%i') AS rec_first, formatDateTime(max(recv_time), '%H:%i') AS rec_last
       FROM {DB}.trades WHERE day >= toDate(@FROM@) GROUP BY day),
qu AS (SELECT day, count() AS quotes FROM {DB}.quotes WHERE day >= toDate(@FROM@) GROUP BY day),
bk AS (SELECT day, count() AS books FROM {DB}.books WHERE day >= toDate(@FROM@) GROUP BY day),
dp AS (SELECT day, count() AS depth_min FROM {DB}.depth_1m WHERE day >= toDate(@FROM@) GROUP BY day),
sn AS (SELECT day, uniqExact(snap_time) AS snaps FROM {DB}.chain_snap WHERE day >= toDate(@FROM@) GROUP BY day),
ot AS (SELECT toDate(time) AS day, count() AS other FROM {DB}.other_1m WHERE toDate(time) >= toDate(@FROM@) GROUP BY day),
bh AS (SELECT day, countIf(instrument = 'OPTIDX' AND symbol IN ('NIFTY', 'BANKNIFTY')) AS bhav_opts
       FROM {DB}.nse_bhav_fo WHERE day >= toDate(@FROM@) GROUP BY day)
SELECT cal.day AS day, toDayOfWeek(cal.day) AS dow,
       fy.nifty, fy.banknifty, fy.vix, fy.nifty_fut, fy.bn_fut, fy.fy_opts, fy.rec_only_opts, fy.oi_rows,
       tr.trades, qu.quotes, bk.books, dp.depth_min, tr.rec_syms, tr.rec_first, tr.rec_last, sn.snaps, ot.other, bh.bhav_opts
FROM cal
LEFT JOIN fy ON fy.day = cal.day LEFT JOIN tr ON tr.day = cal.day LEFT JOIN qu ON qu.day = cal.day
LEFT JOIN bk ON bk.day = cal.day LEFT JOIN dp ON dp.day = cal.day LEFT JOIN sn ON sn.day = cal.day
LEFT JOIN ot ON ot.day = cal.day LEFT JOIN bh ON bh.day = cal.day
ORDER BY cal.day
SETTINGS join_use_nulls = 0
FORMAT CSVWithNames
"""

FULL = 375   # 09:15-15:29


def _git_days() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for name, pat in (("bars", "bars/*/*.csv.gz"), ("chain_iv", "chain_iv/*/*.csv.gz"), ("vol", "vol/*/*.csv.gz"),
                      ("candles", "candles/spot/nifty/1m/*.csv"), ("chain_snap", "chain_snap/*/*.csv*")):
        out[name] = {p.name[:10] if name != "chain_snap" else p.parent.name for p in GIT.glob(pat)}
    out["fyers_chain"] = {p.parent.name for p in GIT.glob("fyers_chain/*/*_1m.csv*")}
    return out


def gap_rows(ch: CH, since: str) -> list[dict]:
    text = ch.q(GAP_SQL.replace("@FROM@", quote(since)))
    rows = list(csv.DictReader(io.StringIO(text)))
    git = _git_days()
    store_ticks = {p.name for p in (ROOT / "data" / "store" / "ticks").glob("????-??-??")}
    chain_store = set(_chain_days())
    for r in rows:
        d = r["day"]
        miss: list[str] = []
        iv = lambda k: int(float(r.get(k) or 0))  # noqa: E731
        for k, lab in (("nifty", "NIFTY"), ("banknifty", "BANKNIFTY"), ("vix", "VIX"),
                       ("nifty_fut", "NIFTY fut"), ("bn_fut", "BANKNIFTY fut")):
            if iv(k) < FULL - 5:
                miss.append(f"1m {lab} {iv(k)}/{FULL}")
        if d >= "2026-10-29" and iv("fy_opts") == 0:
            miss.append("FYERS option 1m: none")
        if d < "2026-10-29":
            miss.append("options 1m: none (FYERS serves no expired options)" +
                        (f"; NSE bhavcopy daily: {iv('bhav_opts')} index options" if iv("bhav_opts") else ""))
        if iv("trades") == 0:
            miss.append("ticks: none" + (" (depth frames only)" if iv("books") > 0 else ""))
        else:
            s, e = r.get("rec_first", ""), r.get("rec_last", "")
            if s > "09:16" or e < "15:29":
                miss.append(f"ticks: {s}-{e} only")
            if iv("rec_syms") < 300:
                miss.append(f"ticks: {iv('rec_syms')} symbols (100-symbol limit)" if iv("rec_syms") <= 100 else
                            f"ticks: {iv('rec_syms')} symbols")
        if iv("books") == 0 and d >= "2026-11-04":
            miss.append("depth: none")
        if iv("oi_rows") == 0:
            miss.append("OI 1m: none (FYERS 1m has no OI)" + ("; daily OI from NSE bhavcopy" if iv("bhav_opts") else ""))
        if d >= "2026-11-04" and iv("snaps") < 2:
            miss.append(f"chain snapshots {iv('snaps')}/2")
        # altair-data (GitHub) completeness: what the server holds that the repo lacks.
        g = []
        if d in store_ticks and d not in git["bars"]:
            g.append("bars")
        if d in chain_store and d not in git["fyers_chain"]:
            g.append("fyers_chain")
        if d >= "2026-11-04" and iv("snaps") and d not in git["chain_snap"]:
            g.append("chain_snap")
        r["altair_data_missing"] = " ".join(g)
        r["missing"] = "; ".join(miss)
        r["complete"] = "yes" if not miss else "no"
    return rows


def write_gaps(ch: CH, since: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    rows = gap_rows(ch, since)
    out = OUT / "gaps.csv"
    cols = ["day", "complete", "missing", "altair_data_missing", "nifty", "banknifty", "vix", "nifty_fut", "bn_fut",
            "fy_opts", "rec_only_opts", "oi_rows", "trades", "quotes", "books", "depth_min", "rec_syms", "rec_first",
            "rec_last", "snaps", "other", "bhav_opts"]
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in reversed(rows):
            w.writerow(r)
    # Coverage of the history by year (FYERS 1m, minutes per symbol).
    years = ch.q(f"SELECT toYear(day) y, fyers, uniqExact(day) days, count() minutes FROM {DB}.timeline_1m "
                 f"WHERE kind IN ('index', 'future_cont') GROUP BY y, fyers ORDER BY y, fyers FORMAT CSVWithNames")
    (OUT / "coverage_years.csv").write_text(years)
    opt = ch.q(f"SELECT day, underlying, uniqExact(expiry) expiries, uniqExact(fyers) options, count() bars, "
               f"min(strike) lo, max(strike) hi FROM {DB}.fyers_chain_1m WHERE kind IN ('call','put') "
               f"GROUP BY day, underlying ORDER BY day DESC, underlying FORMAT CSVWithNames")
    (OUT / "coverage_options.csv").write_text(opt)
    # Conflicts between sources (ticklib.py): per day and check, and the worst rows.
    try:
        (OUT / "conflicts.csv").write_text(ch.q(
            f"SELECT day, check, tf, count() AS n, uniqExact(fyers) AS instruments, "
            f"round(quantileExact(0.5)(abs(diff_bp)), 1) AS median_bp, round(max(abs(diff_bp)), 1) AS max_bp, "
            f"any(winner) AS winner FROM {DB}.conflicts WHERE day >= toDate({quote(since)}) "
            f"GROUP BY day, check, tf ORDER BY day DESC, n DESC FORMAT CSVWithNames"))
        (OUT / "conflicts_worst.csv").write_text(ch.q(
            f"SELECT day, formatDateTime(time, '%H:%i') AS time, fyers, tf, check, field, a_source, a, b_source, b, "
            f"round(diff_bp, 1) AS diff_bp, winner FROM {DB}.conflicts WHERE diff_bp IS NOT NULL "
            f"AND check NOT LIKE 'volume%' AND field != 'volume' AND field != 'oi' "
            f"ORDER BY abs(diff_bp) DESC LIMIT 500 FORMAT CSVWithNames"))
    except RuntimeError:
        pass   # no conflicts table yet
    full = [r["day"] for r in rows if r["complete"] == "yes"]
    md = [f"# ALTAIR data gaps (from {since}, built {ist_now():%Y-%m-%d %H:%M} IST)", "",
          f"{len(rows)} trading days; complete (every source, full session): {', '.join(full) or 'none'}", ""]
    for r in rows:
        if r["missing"] or r["altair_data_missing"]:
            md.append(f"- {r['day']}: {r['missing']}" + (f"; altair-data lacks {r['altair_data_missing']}"
                                                         if r["altair_data_missing"] else ""))
    (OUT / "gaps.md").write_text("\n".join(md) + "\n")
    (OUT / "gaps.json").write_text(json.dumps({"built": ist_now().isoformat(), "since": since, "days": len(rows),
                                               "complete": full}, indent=1))
    log("datalib", "INFO", f"gaps: {len(rows)} days, {len(full)} complete -> {out}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", choices=("load", "timeline", "gaps", "all", "status"))
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--force", action="store_true", help="run in market hours too")
    ap.add_argument("--since", default="2026-10-01", help="first day of the per-day gap table")
    a = ap.parse_args(argv)
    ch = CH()
    if not ch.ping():
        print("ClickHouse is not answering (ops/linux/tsdb.py status)")
        return 1
    if a.job == "status":
        print(ch.q(f"SELECT table, sum(rows) rows, formatReadableSize(sum(data_compressed_bytes)) disk "
                   f"FROM system.parts WHERE database = {quote(DB)} AND active GROUP BY table ORDER BY table "
                   f"FORMAT PrettyCompactMonoBlock"))
        return 0
    if a.job in ("load", "timeline", "all"):
        if not a.go:
            print(f"would {a.job}: {', '.join(DDL)} in ClickHouse {DB} (--go to run)")
            return 0
        if in_market_hours(ist_now()) and not a.force:
            print("market hours (09:00-15:35 IST): not loading now (--force overrides)")
            return 0
        ch.q(f"CREATE DATABASE IF NOT EXISTS {DB}")
        from bhavcopy import DDL as BHAV_DDL   # the NSE bhavcopy table (bhavcopy.py), so gaps can read it
        ch.q(BHAV_DDL)
        for sql in DDL.values():
            ch.q(sql)
    try:
        if a.job in ("load", "all"):
            load_candles(ch)
            load_chain(ch)
            load_snaps(ch)
            load_other(ch)
        if a.job in ("timeline", "all"):
            from ticklib import derive   # the rule: ticks, else FYERS, else drive-ticks; 5m-1d; conflicts
            derive(ch)
        if a.job in ("gaps", "all"):
            print(write_gaps(ch, a.since))
    except (OSError, RuntimeError, ValueError) as e:
        log("datalib", "ERROR", str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
