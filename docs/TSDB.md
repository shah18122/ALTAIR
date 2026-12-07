# Market data in ClickHouse (2026-12-05)

**Choice: ClickHouse** (over QuestDB). Our write rate is small (one recorder, a
day loaded once), so QuestDB's faster ingest buys nothing; what grows is disk
(tapes are GBs a day) and research queries over years. ClickHouse stores ticks
8-15x smaller (ZSTD, columnar), has ASOF JOIN for tick alignment, and Python
reads it over plain HTTP. QuestDB OSS has no built-in compression.

**Nothing on the hot path changes.** The recorder, feed and engine still write
files; the files, the altair-data push and the S3 mirror stay as they are and
are the backup. `ops/linux/tsdb.py` copies them in after the close.

| What | Where |
|---|---|
| Install (once, after 15:50) | `sudo ops/linux/clickhouse_setup.sh --go` (localhost only, 25 % RAM, nice 10, 4 G cap; first load: FYERS history + last 30 days) |
| Daily copy | `altair-tsdb.timer` 16:20 IST weekdays: `tsdb.py load --days 3` (skips days already in) and `tsdb.py history` |
| By hand | `ops/linux/tsdb.py status`, `tsdb.py load --day 2026-12-04 --go`, `--replace` to load a day again |
| Undo | `sudo ops/linux/clickhouse_setup.sh --undo --go` (data kept in /var/lib/clickhouse) |

Tables in database `altair`, monthly partitions, ordered by (instrument, time):
`trades`, `quotes`, `books` (every tick, decoded from the tapes into a temp
folder that is deleted after), `bars_1m`, `depth_1m`, `vol_1m`, `chain_iv_1m`,
`fyers_history` (every FYERS candle series; `series` = its folder). A new CSV
column becomes a new table column; a ClickHouse that is down means nothing is
loaded and nothing else changes.

    clickhouse-client -q "SELECT fyers, count(), min(recv_time), max(recv_time) FROM altair.trades WHERE day = today() GROUP BY fyers"
