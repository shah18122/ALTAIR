#!/usr/bin/env python3
"""ops/linux/ticklib.py -- the tick base of the ClickHouse library, every timeframe derived
from the one below it, and every disagreement between sources logged.

Smit's design (2026-12-10): the base is tick to tick (time, instrument, bid, ask, LTP,
volume, OI); every higher timeframe is derived from the lowest one we have and checked
against each source's own bars; conflicts are recorded, never silently fixed.

    depth_tbt    (view) the TBT layer: every order-book frame the recorder got (5 / 50 levels)
    ticks        one row per event (a trade/LTP update or a quote), each carrying the last
                 known bid, ask, LTP, cumulative volume and OI of that instrument (forward
                 filled within the day). time = when we received it (what we knew then);
                 exch_time = the exchange's last-trade time FYERS sent. source per row.
    tick_1s      1-second bars built from `ticks` (OHLC of LTP, volume = change of the
                 cumulative volume, OI/bid/ask at the close, tick count)
    tick_1m      1-minute bars built from tick_1s
    timeline_1m  one row per (instrument, minute) 09:15-15:29, by THE RULE:
                   1. our FYERS-feed ticks, when they agree with the FYERS 1m bar (or FYERS
                      has none for that minute);
                   2. else the FYERS 1m bar (`flag` = conflict:fyers_wins when both existed);
                   3. else drive-ticks bars (`flag` = not_fyers:drive-ticks).
                 Agreement: every OHLC field within max(0.05, 2 bp of price).
    bars_tf      5m, 15m, 60m and 1d, each derived from timeline_1m (buckets from 09:15)
    conflicts    every check that failed: tick 1m vs FYERS 1m (per field), derived 5m/15m/
                 60m/1d vs FYERS's own bars, daily close/OI vs the NSE bhavcopy, minutes one
                 source has and the other lacks, and a source whose bars sit one minute off.

    ops/linux/ticklib.py ticks --day 2026-12-09 --go   # one day's ticks + tick_1m
    ops/linux/ticklib.py ticks --all --go              # every recorded day not built yet
    ops/linux/ticklib.py derive --go                   # timeline_1m, bars_tf, conflicts
    ops/linux/ticklib.py conflicts                     # summary of the conflicts table
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ist_now, log  # noqa: E402
from datalib import CH, DDL as DATA_DDL, SERIES, SESSION  # noqa: E402
from tsdb import DB, TZ, in_market_hours, quote  # noqa: E402

T64 = f"DateTime64(3, '{TZ}')"
TOL = "greatest(0.05, 0.0002 * abs({p}))"          # the agreement band for a price
VOL_TOL = 0.05                                      # 5 % on volume
FEED = ("fyers_live", "fyers_tape")                 # our own FYERS feed (the recorder)

DDL = {
    "ticks": f"""CREATE TABLE IF NOT EXISTS {DB}.ticks (
        day Date, time {T64}, recv_time {T64}, exch_time Nullable({T64}), fyers LowCardinality(String),
        event LowCardinality(String), ltp Nullable(Float64), last_qty Nullable(Float64),
        bid Nullable(Float64), ask Nullable(Float64), bid_qty Nullable(Float64), ask_qty Nullable(Float64),
        volume Nullable(Float64), oi Nullable(Float64), source LowCardinality(String))
        ENGINE = MergeTree PARTITION BY toYYYYMM(day) ORDER BY (fyers, time, recv_time)""",
    "tick_1s": f"""CREATE TABLE IF NOT EXISTS {DB}.tick_1s (
        day Date, time DateTime('{TZ}'), fyers LowCardinality(String), open Float64, high Float64, low Float64,
        close Float64, volume Float64, oi Nullable(Float64), bid Nullable(Float64), ask Nullable(Float64),
        ticks UInt32, source LowCardinality(String))
        ENGINE = ReplacingMergeTree PARTITION BY toYYYYMM(day) ORDER BY (fyers, time, source)""",
    "tick_1m": f"""CREATE TABLE IF NOT EXISTS {DB}.tick_1m (
        day Date, time {T64}, fyers LowCardinality(String), open Float64, high Float64, low Float64,
        close Float64, volume Float64, oi Nullable(Float64), bid Nullable(Float64), ask Nullable(Float64),
        ticks UInt32, source LowCardinality(String))
        ENGINE = ReplacingMergeTree PARTITION BY toYYYYMM(day) ORDER BY (fyers, time, source)""",
    "bars_tf": f"""CREATE TABLE IF NOT EXISTS {DB}.bars_tf (
        tf LowCardinality(String), day Date, time {T64}, fyers LowCardinality(String),
        underlying LowCardinality(String), kind LowCardinality(String), expiry LowCardinality(String),
        strike Float64, open Float64, high Float64, low Float64, close Float64, volume Float64,
        oi Nullable(Float64), minutes UInt16, flags UInt16)
        ENGINE = MergeTree PARTITION BY (tf, toYear(day)) ORDER BY (tf, fyers, time)""",
    "conflicts": f"""CREATE TABLE IF NOT EXISTS {DB}.conflicts (
        day Date, time {T64}, fyers LowCardinality(String), tf LowCardinality(String),
        check LowCardinality(String), field LowCardinality(String),
        a_source LowCardinality(String), a Nullable(Float64), b_source LowCardinality(String), b Nullable(Float64),
        diff Nullable(Float64), diff_bp Nullable(Float64), winner LowCardinality(String))
        ENGINE = MergeTree PARTITION BY toYear(day) ORDER BY (check, fyers, time)""",
}


def ensure(ch: CH) -> None:
    for sql in list(DATA_DDL.values()) + list(DDL.values()):
        ch.q(sql)
    # TBT / depth layer: the recorder's order-book frames (5 or 50 levels) as they came, one row a frame.
    ch.q(f"CREATE VIEW IF NOT EXISTS {DB}.depth_tbt AS SELECT day, recv_time AS time, feed_time, fyers, levels, "
         f"bids, asks, source FROM {DB}.books")
    ch.q(f"ALTER TABLE {DB}.timeline_1m ADD COLUMN IF NOT EXISTS flag LowCardinality(String)")


# ---- ticks ------------------------------------------------------------------------------

BUCKETS = 16   # a day's symbols are built in this many batches (ClickHouse has 1 GB here)


def ticks_sql(day: str, k: int = 0, n: int = 1) -> str:
    d = f"toDate({quote(day)}) AND cityHash64(fyers) % {n} = {k}"
    w = "w AS (PARTITION BY fyers ORDER BY time, recv_time, ord ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)"
    return f"""
INSERT INTO {DB}.ticks
SELECT day, time, recv_time, exch_time, fyers, event,
       anyLast(ltp_) OVER w, last_qty_, anyLast(bid_) OVER w, anyLast(ask_) OVER w,
       anyLast(bq_) OVER w, anyLast(aq_) OVER w, anyLast(vol_) OVER w, anyLast(oi_) OVER w, source
FROM (
    SELECT day, if(exch_time_is_recv = 0 AND exch_time IS NOT NULL AND abs(dateDiff('millisecond', exch_time, recv_time)) <= 5000,
                   assumeNotNull(exch_time), recv_time) AS time, recv_time,
           if(exch_time_is_recv = 1, NULL, exch_time) AS exch_time, fyers, 'trade' AS event,
           last AS ltp_, last_qty AS last_qty_, CAST(NULL, 'Nullable(Float64)') AS bid_, CAST(NULL, 'Nullable(Float64)') AS ask_,
           CAST(NULL, 'Nullable(Float64)') AS bq_, CAST(NULL, 'Nullable(Float64)') AS aq_, volume AS vol_, oi AS oi_,
           source, 0 AS ord
    FROM {DB}.trades WHERE day = {d}
    UNION ALL
    SELECT day, recv_time, recv_time, last_trade_time, fyers, 'quote', NULL, NULL,
           if(bid > 0, bid, NULL), if(ask > 0, ask, NULL), if(bid > 0, bid_qty, NULL), if(ask > 0, ask_qty, NULL),
           NULL, NULL, source, 1
    FROM {DB}.quotes WHERE day = {d}
)
WINDOW {w}
SETTINGS max_threads = 1, max_memory_usage = 900000000, max_bytes_before_external_sort = 300000000,
         max_bytes_before_external_group_by = 300000000
"""


def tick_1s_sql(day: str, source_filter: str = "", k: int = 0, n: int = 1) -> str:
    """1-second bars from `ticks` (volume = change of the cumulative volume since the previous second)."""
    d = f"toDate({quote(day)}) AND cityHash64(fyers) % {n} = {k}"
    return f"""
INSERT INTO {DB}.tick_1s
SELECT day, sec AS time, fyers, o, h, l, c,
       greatest(0, vlast - lagInFrame(vlast, 1, vfirst) OVER (PARTITION BY fyers, source ORDER BY sec
                ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)) AS volume,
       oi, bid, ask, n, source
FROM (
    SELECT day, fyers, source, toStartOfSecond(time) AS sec,
           argMinIf(ltp, time, tr) AS o, maxIf(ltp, tr) AS h, minIf(ltp, tr) AS l,
           argMaxIf(ltp, time, tr) AS c, ifNull(max(volume), 0) AS vlast, ifNull(min(volume), 0) AS vfirst,
           argMax(oi, time) AS oi, argMax(bid, time) AS bid, argMax(ask, time) AS ask, toUInt32(countIf(tr)) AS n
    FROM (
        -- A real trade: the cumulative volume went up (an index has no volume: every LTP update counts).
        -- LTP updates without volume (a carried last price, before the first trade) make no bar.
        SELECT *, event = 'trade' AND ltp > 0 AND (fyers LIKE '%-INDEX' OR
                  ifNull(volume, 0) > lagInFrame(ifNull(volume, 0), 1, 0) OVER (PARTITION BY fyers, source ORDER BY time, recv_time
                                                                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)) AS tr
        FROM {DB}.ticks WHERE day = {d} {source_filter}
    )
    GROUP BY day, fyers, source, sec
    HAVING n > 0
)
SETTINGS max_threads = 1, max_memory_usage = 900000000, max_bytes_before_external_group_by = 300000000,
         max_bytes_before_external_sort = 300000000
"""


def tick_1m_sql(day: str, source_filter: str = "") -> str:
    """1-minute bars from the 1-second bars (the chain is ticks -> 1s -> 1m -> 5m...)."""
    d = f"toDate({quote(day)})"
    return f"""
INSERT INTO {DB}.tick_1m
SELECT day, toStartOfMinute(time) AS m, fyers, argMin(open, time), max(high), min(low), argMax(close, time),
       sum(volume), argMax(oi, time), argMax(bid, time), argMax(ask, time), toUInt32(sum(ticks)), source
FROM {DB}.tick_1s WHERE day = {d} {source_filter}
GROUP BY day, fyers, source, m
HAVING (toHour(m) * 60 + toMinute(m)) BETWEEN 555 AND 929
SETTINGS max_threads = 2, max_memory_usage = 900000000
"""


def build_ticks(ch: CH, day: str, replace: bool) -> int:
    # tick_1m is written last: a day that has it was built whole.
    have = ch.q(f"SELECT count() FROM {DB}.tick_1m WHERE day = toDate({quote(day)}) AND source IN {FEED}").strip()
    if have not in ("", "0") and not replace:
        return 0
    for t in ("ticks", "tick_1s", "tick_1m"):
        ch.q(f"ALTER TABLE {DB}.{t} DELETE WHERE day = toDate({quote(day)}) AND source IN {FEED} SETTINGS mutations_sync = 1")
    for k in range(BUCKETS):
        ch.q(ticks_sql(day, k, BUCKETS))
        ch.q(tick_1s_sql(day, f"AND source IN {FEED}", k, BUCKETS))
    ch.q(tick_1m_sql(day, f"AND source IN {FEED}"))
    n = ch.q(f"SELECT count() FROM {DB}.ticks WHERE day = toDate({quote(day)})").strip()
    log("ticklib", "INFO", f"{day}: {n} ticks")
    return int(n or 0)


# ---- the rule: timeline_1m --------------------------------------------------------------

def work_sql(ym: int) -> str:
    """Every candidate bar of a minute side by side: t_ (our feed's ticks), f_ (FYERS 1m), o_ (drive-ticks).
    One month (YYYYMM) at a time: ClickHouse has 1 GB here."""
    y = f"toYYYYMM(time) = {int(ym)}"
    und = "multiIf(" + ", ".join(f"fyers = {quote(s)}, {quote(u)}" for s, u, _ in SERIES.values()) + ", '')"
    kind = "multiIf(" + ", ".join(f"fyers = {quote(s)}, {quote(k)}" for s, _, k in SERIES.values()) + ", '')"
    tol = TOL.format(p="f_c")
    return f"""
INSERT INTO {DB}.tl_work
SELECT toDate(time) AS day, time, fyers,
       anyIf(o, s = 't') AS t_o, anyIf(h, s = 't') AS t_h, anyIf(l, s = 't') AS t_l, anyIf(c, s = 't') AS t_c,
       anyIf(v, s = 't') AS t_v, anyIf(oi, s = 't') AS t_oi, countIf(s = 't') > 0 AS has_t,
       anyIf(o, s = 'f') AS f_o, anyIf(h, s = 'f') AS f_h, anyIf(l, s = 'f') AS f_l, anyIf(c, s = 'f') AS f_c,
       anyIf(v, s = 'f') AS f_v, countIf(s = 'f') > 0 AS has_f,
       anyIf(o, s = 'o') AS o_o, anyIf(h, s = 'o') AS o_h, anyIf(l, s = 'o') AS o_l, anyIf(c, s = 'o') AS o_c,
       anyIf(v, s = 'o') AS o_v, anyIf(oi, s = 'o') AS o_oi, anyIf(src, s = 'o') AS o_src, countIf(s = 'o') > 0 AS has_o,
       has_t AND has_f AND (abs(t_o - f_o) > {tol} OR abs(t_h - f_h) > {tol} OR abs(t_l - f_l) > {tol}
                            OR abs(t_c - f_c) > {tol}) AS conflict
FROM (
    SELECT time, fyers, open AS o, high AS h, low AS l, close AS c, volume AS v, oi, source AS src, 't' AS s
    FROM {DB}.tick_1m FINAL WHERE {y} AND source IN {FEED}
    UNION ALL
    SELECT time, fyers, open, high, low, close, volume, CAST(NULL, 'Nullable(Float64)'), 'fyers', 'f'
    FROM {DB}.fyers_candles FINAL WHERE tf = '1m' AND {y} AND {SESSION}
    UNION ALL
    SELECT time, fyers, open, high, low, close, volume, CAST(NULL, 'Nullable(Float64)'), 'fyers', 'f'
    FROM {DB}.fyers_chain_1m FINAL WHERE {y} AND {SESSION}
    UNION ALL
    SELECT time, fyers, open, high, low, close, volume, oi, source, 'o'
    FROM {DB}.other_1m FINAL WHERE source = 'drive-ticks' AND {y} AND {SESSION} AND flag = 'ok'
    UNION ALL
    SELECT time, fyers, open, high, low, close, volume, oi, 'drive-ticks', 'o'
    FROM {DB}.tick_1m FINAL WHERE {y} AND source = 'drive-ticks'
)
GROUP BY fyers, time
SETTINGS max_threads = 2, max_memory_usage = 900000000, max_bytes_before_external_group_by = 800000000
""", und, kind


WORK_DDL = f"""CREATE TABLE IF NOT EXISTS {DB}.tl_work (
    day Date, time {T64}, fyers LowCardinality(String),
    t_o Float64, t_h Float64, t_l Float64, t_c Float64, t_v Float64, t_oi Nullable(Float64), has_t Bool,
    f_o Float64, f_h Float64, f_l Float64, f_c Float64, f_v Float64, has_f Bool,
    o_o Float64, o_h Float64, o_l Float64, o_c Float64, o_v Float64, o_oi Nullable(Float64), o_src LowCardinality(String),
    has_o Bool, conflict Bool)
    ENGINE = MergeTree PARTITION BY toYear(day) ORDER BY (fyers, time)"""

DIM_SQL = f"""
CREATE OR REPLACE TABLE {DB}.instrument_dim ENGINE = MergeTree ORDER BY fyers AS
SELECT fyers, argMax(underlying, p) AS underlying, argMax(kind, p) AS kind, argMax(expiry, p) AS expiry,
       argMax(strike, p) AS strike
FROM (
    SELECT fyers, underlying, kind, expiry, strike, 2 AS p FROM {DB}.fyers_chain_1m
        GROUP BY fyers, underlying, kind, expiry, strike
    UNION ALL
    SELECT fyers, underlying, kind, expiry, ifNull(strike, 0), 1 FROM {DB}.bars_1m
        WHERE kind != '' GROUP BY fyers, underlying, kind, expiry, strike
    UNION ALL
    SELECT arrayJoin([{", ".join(f"({quote(s)}, {quote(u)}, {quote(k)})" for s, u, k in SERIES.values())}]) AS x,
           x.2, x.3, '', 0, 3 FROM system.one
    -- the tuple trick above only names the columns; fyers is x.1:
)
GROUP BY fyers
"""


def dim_sql() -> str:
    series = ", ".join(f"({quote(s)}, {quote(u)}, {quote(k)})" for s, u, k in SERIES.values())
    return f"""
CREATE OR REPLACE TABLE {DB}.instrument_dim ENGINE = MergeTree ORDER BY fyers AS
SELECT fyers, argMax(underlying, p) AS underlying, argMax(kind, p) AS kind, argMax(expiry, p) AS expiry,
       argMax(strike, p) AS strike
FROM (
    SELECT fyers, underlying, kind, expiry, strike, 2 AS p FROM {DB}.fyers_chain_1m
        GROUP BY fyers, underlying, kind, expiry, strike
    UNION ALL
    SELECT fyers, underlying, kind, expiry, ifNull(strike, 0) AS strike, 1 AS p FROM {DB}.bars_1m
        WHERE kind != '' GROUP BY fyers, underlying, kind, expiry, strike
    UNION ALL
    SELECT x.1 AS fyers, x.2 AS underlying, x.3 AS kind, '' AS expiry, 0 AS strike, 3 AS p
    FROM (SELECT arrayJoin([{series}]) AS x)
)
GROUP BY fyers
"""


def timeline_from_work(ym: int) -> str:
    return f"""
INSERT INTO {DB}.timeline_1m_new
SELECT w.day, w.time, w.fyers, d.underlying, d.kind, d.expiry, d.strike,
       multiIf(pick = 't', t_o, pick = 'f', f_o, o_o), multiIf(pick = 't', t_h, pick = 'f', f_h, o_h),
       multiIf(pick = 't', t_l, pick = 'f', f_l, o_l), multiIf(pick = 't', t_c, pick = 'f', f_c, o_c),
       multiIf(pick = 't', t_v, pick = 'f', f_v, o_v),
       if(has_t, t_oi, o_oi) AS oi,
       multiIf(pick = 't', 'ticks', pick = 'f', 'fyers', o_src) AS source,
       toUInt8(has_t + has_f + has_o) AS sources,
       multiIf(conflict, 'conflict:fyers_wins', pick = 'o', concat('not_fyers:', o_src), 'ok') AS flag
FROM (SELECT *, multiIf(has_t AND NOT conflict, 't', has_f, 'f', 'o') AS pick FROM {DB}.tl_work WHERE toYYYYMM(day) = {int(ym)}) AS w
LEFT JOIN {DB}.instrument_dim AS d ON d.fyers = w.fyers
SETTINGS max_threads = 2, max_memory_usage = 900000000, join_use_nulls = 0
"""


def conflicts_1m_sql(ym: int) -> list[str]:
    y = f"toYYYYMM(day) = {int(ym)}"
    out = [f"""
INSERT INTO {DB}.conflicts
SELECT day, time, fyers, '1m', 'ticks_vs_fyers_1m', fld.1, 'ticks', fld.2, 'fyers', fld.3, fld.2 - fld.3,
       if(fld.3 != 0, (fld.2 - fld.3) / fld.3 * 1e4, NULL), 'fyers'
FROM {DB}.tl_work
ARRAY JOIN [('open', t_o, f_o), ('high', t_h, f_h), ('low', t_l, f_l), ('close', t_c, f_c)] AS fld
WHERE {y} AND conflict AND abs(fld.2 - fld.3) > {TOL.format(p='fld.3')}
""", f"""
INSERT INTO {DB}.conflicts
SELECT day, time, fyers, '1m', 'volume_vs_fyers_1m', 'volume', 'ticks', t_v, 'fyers', f_v, t_v - f_v,
       if(f_v != 0, (t_v - f_v) / f_v * 1e4, NULL), if(conflict, 'fyers', 'ticks')
FROM {DB}.tl_work
WHERE {y} AND has_t AND has_f AND f_v > 0 AND abs(t_v - f_v) > {VOL_TOL} * f_v AND fyers NOT LIKE '%-INDEX'
""",
           # A minute one side has and the other lacks, on (instrument, day)s where both sources have that day.
           f"""
INSERT INTO {DB}.conflicts
SELECT day, time, fyers, '1m', if(has_t, 'missing_in_fyers', 'missing_in_ticks'), 'minute',
       if(has_t, 'ticks', 'fyers'), NULL, if(has_t, 'fyers', 'ticks'), NULL, NULL, NULL, if(has_t, 'ticks', 'fyers')
FROM (SELECT *, max(has_t) OVER (PARTITION BY fyers, day) AS day_t, max(has_f) OVER (PARTITION BY fyers, day) AS day_f
      FROM {DB}.tl_work WHERE {y})
WHERE day_t AND day_f AND has_t != has_f
SETTINGS max_threads = 2, max_memory_usage = 900000000
""",
           # drive-ticks against FYERS where both exist (2019-2023 futures and spot).
           f"""
INSERT INTO {DB}.conflicts
SELECT day, time, fyers, '1m', 'drive_ticks_vs_fyers_1m', fld.1, o_src, fld.2, 'fyers', fld.3, fld.2 - fld.3,
       if(fld.3 != 0, (fld.2 - fld.3) / fld.3 * 1e4, NULL), 'fyers'
FROM {DB}.tl_work
ARRAY JOIN [('open', o_o, f_o), ('high', o_h, f_h), ('low', o_l, f_l), ('close', o_c, f_c)] AS fld
WHERE {y} AND has_o AND has_f AND abs(fld.2 - fld.3) > {TOL.format(p='fld.3')}
""",
           # One source's bars sitting a minute off the other's: per (instrument, day), closes that match at
           # t+-1 more often than at t.
           f"""
INSERT INTO {DB}.conflicts
SELECT day, toDateTime64(day, 3, '{TZ}') + INTERVAL 555 MINUTE, fyers, '1m', 'time_shift', toString(shift), 'ticks',
       toFloat64(aligned), 'fyers', toFloat64(shifted), toFloat64(shifted - aligned), NULL, 'fyers'
FROM (
    SELECT a.day AS day, a.fyers AS fyers, sh AS shift,
           countIf(abs(a.t_c - a.f_c) <= {TOL.format(p='a.f_c')} AND a.has_f) AS aligned,
           countIf(abs(a.t_c - b.f_c) <= {TOL.format(p='b.f_c')}) AS shifted
    FROM {DB}.tl_work AS a
    ARRAY JOIN [-1, 1] AS sh
    INNER JOIN {DB}.tl_work AS b ON b.fyers = a.fyers AND b.time = a.time + toIntervalMinute(sh)
    WHERE toYYYYMM(a.day) = {int(ym)} AND a.has_t AND b.has_f
    GROUP BY day, fyers, shift
)
WHERE shifted >= 20 AND shifted > 1.5 * aligned
SETTINGS max_threads = 2, max_memory_usage = 900000000
"""]
    return out


TFS = (("5m", 5), ("15m", 15), ("60m", 60), ("1d", 375))


def bars_tf_sql(tf: str, n: int, ym: int) -> str:
    bucket = (f"toDateTime64(day, 3, '{TZ}') + toIntervalMinute(555 + intDiv(toHour(time) * 60 + toMinute(time) - 555, {n}) * {n})"
              if n < 375 else f"toDateTime64(day, 3, '{TZ}')")
    return f"""
INSERT INTO {DB}.bars_tf
SELECT {quote(tf)}, day, {bucket} AS b, fyers, any(underlying), any(kind), any(expiry), any(strike),
       argMin(open, time), max(high), min(low), argMax(close, time), sum(volume), argMax(oi, time),
       toUInt16(count()), toUInt16(countIf(flag != 'ok'))
FROM {DB}.timeline_1m WHERE toYYYYMM(day) = {int(ym)}
GROUP BY day, b, fyers
SETTINGS max_threads = 2, max_memory_usage = 900000000
"""


def conflicts_tf_sql(year: int) -> list[str]:
    out = []
    for tf, n in TFS:
        tol = TOL.format(p="f.close")
        out.append(f"""
INSERT INTO {DB}.conflicts
SELECT d.day, d.time, d.fyers, {quote(tf)}, 'derived_vs_fyers_{tf}', fld.1, 'derived_1m', fld.2, 'fyers', fld.3,
       fld.2 - fld.3, if(fld.3 != 0, (fld.2 - fld.3) / fld.3 * 1e4, NULL), 'derived_1m'
FROM {DB}.bars_tf AS d
INNER JOIN (SELECT fyers, time, open, high, low, close, volume FROM {DB}.fyers_candles FINAL
            WHERE tf = {quote(tf)} AND toYear(time) = {int(year)}) AS f ON f.fyers = d.fyers AND f.time = d.time
ARRAY JOIN [('open', d.open, f.open), ('high', d.high, f.high), ('low', d.low, f.low), ('close', d.close, f.close),
            ('volume', d.volume, f.volume)] AS fld
WHERE d.tf = {quote(tf)} AND toYear(d.day) = {int(year)} AND
      if(fld.1 = 'volume', f.volume > 0 AND d.kind != 'index' AND abs(fld.2 - fld.3) > {VOL_TOL} * fld.3,
         abs(fld.2 - fld.3) > {tol})
SETTINGS max_threads = 2, max_memory_usage = 900000000, join_use_nulls = 0
""")
    # The day against the NSE bhavcopy (expiry-dated contracts only). Its close is NSE's closing price (a
    # last-half-hour average), not the last trade, so the check is on open, high, low and OI.
    out.append(f"""
INSERT INTO {DB}.conflicts
SELECT d.day, d.time, d.fyers, '1d', 'derived_vs_nse_bhavcopy_1d', fld.1, 'derived_1m', fld.2, 'nse-bhavcopy', fld.3,
       fld.2 - fld.3, if(fld.3 != 0, (fld.2 - fld.3) / fld.3 * 1e4, NULL), 'derived_1m'
FROM {DB}.bars_tf AS d
INNER JOIN {DB}.nse_bhav_fo AS b
    ON b.day = d.day AND b.symbol = d.underlying AND toString(b.expiry) = d.expiry AND b.strike = d.strike
   AND b.right = multiIf(d.kind = 'call', 'CE', d.kind = 'put', 'PE', 'XX')
ARRAY JOIN [('open', d.open, ifNull(b.open, 0)), ('high', d.high, ifNull(b.high, 0)), ('low', d.low, ifNull(b.low, 0)),
            ('oi', ifNull(d.oi, 0), ifNull(b.oi, 0))] AS fld
WHERE d.tf = '1d' AND toYear(d.day) = {int(year)} AND d.kind IN ('future', 'call', 'put') AND d.minutes >= 370
  AND fld.3 > 0 AND fld.2 > 0 AND
      if(fld.1 = 'oi', abs(fld.2 - fld.3) > 0.01 * fld.3, abs(fld.2 - fld.3) > {TOL.format(p='fld.3')})
SETTINGS max_threads = 2, max_memory_usage = 900000000, join_use_nulls = 0
""")
    return out


def derive(ch: CH) -> None:
    ensure(ch)
    ch.q(f"DROP TABLE IF EXISTS {DB}.tl_work")
    ch.q(WORK_DDL)
    ch.q(dim_sql())
    years = sorted({int(y) for y in ch.q(
        f"SELECT DISTINCT toYear(time) FROM {DB}.fyers_candles WHERE tf = '1m' UNION DISTINCT "
        f"SELECT DISTINCT toYear(time) FROM {DB}.fyers_chain_1m UNION DISTINCT "
        f"SELECT DISTINCT toYear(time) FROM {DB}.tick_1m UNION DISTINCT "
        f"SELECT DISTINCT toYear(time) FROM {DB}.other_1m").split() if int(y) >= 2015})
    ch.q(f"DROP TABLE IF EXISTS {DB}.timeline_1m_new")
    ch.q(f"CREATE TABLE {DB}.timeline_1m_new AS {DB}.timeline_1m")
    ch.q(f"DROP TABLE IF EXISTS {DB}.conflicts")
    ch.q(DDL["conflicts"])
    ch.q(f"DROP TABLE IF EXISTS {DB}.bars_tf_new")
    months = sorted({int(m) for m in ch.q(
        f"SELECT DISTINCT toYYYYMM(time) FROM {DB}.fyers_candles WHERE tf = '1m' UNION DISTINCT "
        f"SELECT DISTINCT toYYYYMM(time) FROM {DB}.fyers_chain_1m UNION DISTINCT "
        f"SELECT DISTINCT toYYYYMM(time) FROM {DB}.tick_1m UNION DISTINCT "
        f"SELECT DISTINCT toYYYYMM(time) FROM {DB}.other_1m").split() if int(m) >= 201501})
    for ym in months:
        sql, _, _ = work_sql(ym)
        ch.q(sql)
        ch.q(timeline_from_work(ym))
        for q in conflicts_1m_sql(ym):
            ch.q(q)
        ch.q(f"TRUNCATE TABLE {DB}.tl_work")
    ch.q(f"EXCHANGE TABLES {DB}.timeline_1m_new AND {DB}.timeline_1m")
    ch.q(f"DROP TABLE IF EXISTS {DB}.timeline_1m_new")
    ch.q(f"DROP TABLE IF EXISTS {DB}.bars_tf")
    ch.q(DDL["bars_tf"])
    for ym in months:
        for tf, n in TFS:
            ch.q(bars_tf_sql(tf, n, ym))
    for y in years:
        for q in conflicts_tf_sql(y):
            ch.q(q)
    ch.q(f"DROP TABLE IF EXISTS {DB}.tl_work")
    n = ch.q(f"SELECT count() FROM {DB}.conflicts").strip()
    log("ticklib", "INFO", f"timeline_1m, bars_tf (5m/15m/60m/1d) rebuilt by the rule; {n} conflicts logged")


def summary(ch: CH) -> str:
    return ch.q(f"SELECT check, tf, count() AS n, uniqExact(day) AS days, uniqExact(fyers) AS instruments, "
                f"round(quantileExact(0.5)(abs(diff_bp)), 1) AS med_bp, round(max(abs(diff_bp)), 1) AS max_bp "
                f"FROM {DB}.conflicts GROUP BY check, tf ORDER BY n DESC FORMAT PrettyCompactMonoBlock")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("job", choices=("ticks", "derive", "conflicts"))
    ap.add_argument("--day", default="")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args(argv)
    ch = CH()
    if not ch.ping():
        print("ClickHouse is not answering")
        return 1
    if a.job == "conflicts":
        print(summary(ch))
        return 0
    if not a.go:
        print(f"would run {a.job} (--go)")
        return 0
    if in_market_hours(ist_now()) and not a.force:
        print("market hours (09:00-15:35 IST): not now (--force overrides)")
        return 0
    ensure(ch)
    try:
        if a.job == "ticks":
            days = [a.day] if a.day else []
            if a.all:
                days = ch.q(f"SELECT DISTINCT day FROM {DB}.trades ORDER BY day").split()
            for d in days:
                build_ticks(ch, d, a.replace)
        else:
            derive(ch)
    except (RuntimeError, ValueError) as e:
        log("ticklib", "ERROR", str(e))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
