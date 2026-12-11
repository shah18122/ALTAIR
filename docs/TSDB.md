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

## One library, one timeline (2026-12-09)

`ops/linux/datalib.py` puts every other source next to the recorder's tables and
lines them up (`all --go` runs in `altair-tsdb.service` after the day's load):

| Table | From |
|---|---|
| `fyers_candles` | every FYERS candle series (NIFTY, BANKNIFTY, VIX, continuous futures; 1m-1d): `data/store/fyers` + altair-data `candles/` |
| `fyers_chain_1m` | FYERS 1-minute bars of every saved option chain (all strikes and expiries FYERS listed that day) |
| `chain_snap` | the 09:20 and 15:27 FYERS chain snapshots |
| `other_1m` | drive-ticks and dataset bars (altair-data `merged/`): **not FYERS**, never in the timeline |
| `timeline_1m` | one row per (symbol, minute) 09:15-15:29: FYERS candle where FYERS has one, else the recorder's bar; OI from the recorder; `source` says which |

`datalib.py gaps` writes `data/live/chsim/gaps.csv` (+ `gaps.md`): per trading day
what each source has and what is missing, and what altair-data on GitHub lacks.

Backtests on it: `ops/linux/chsim.py run --strategy orb|ma_cross|straddle_sell|strangle_sell
--under NIFTY --from D --to D [--params k=v,...]`, or the desktop's Simulator > Backtest tab.
Results in `data/live/chsim/runs/`. A day without the data a strategy needs is skipped and
listed, never filled from another source. Simulator > Gaps shows the gap table.

## NSE bhavcopy (2026-12-10)

Allowed by Smit on 2026-12-10 as a separate source (docs/DATA_POLICY.md):
`ops/linux/bhavcopy.py` fetches the NSE F&O bhavcopy (old format to 2024-07-05, UDiFF
after) into `data/store/nse_bhav/<yyyy>/` and ClickHouse `altair.nse_bhav_fo`: every
future and option, every day since 2019, daily OHLC, settlement, contracts and OI,
expired contracts included. It is never part of `timeline_1m`; FYERS wins wherever
both have the same thing. `altair-tsdb.service` fetches the last 10 days.

## Ticks at the base, everything derived, conflicts logged (2026-12-10)

Smit's design. `ops/linux/ticklib.py`:

| Layer | Table | Built from |
|---|---|---|
| TBT / depth | `depth_tbt` (view of `books`) | every 5/50-level book frame the recorder got |
| ticks | `ticks` | `trades` + `quotes`: each event with the last bid, ask, LTP, cumulative volume, OI (forward-filled in the day); time = exchange trade time when within 5 s of receipt, else receive time |
| 1 second | `tick_1s` | `ticks` |
| 1 minute | `tick_1m` | `tick_1s` |
| timeline | `timeline_1m` | THE RULE below |
| 5m, 15m, 60m, 1d | `bars_tf` | `timeline_1m` (buckets from 09:15) |
| checks | `conflicts` | every disagreement, below |

**The rule for a minute:** our FYERS-feed ticks when they agree with FYERS's own 1m bar
(every OHLC field within max(Rs 0.05, 2 bp)) or FYERS has none; else FYERS's 1m bar
(`flag = conflict:fyers_wins`; the feed samples the exchange and can miss an extreme);
else drive-ticks (`flag = not_fyers:drive-ticks`). A source's own 5m/15m/60m/1d bars
are never used as data, only as checks.

**Checks in `conflicts`:** ticks 1m vs FYERS 1m (per field, volume 5 %); minutes one
source has and the other lacks (`missing_in_ticks`, `missing_in_fyers`); a source a
minute off (`time_shift`); drive-ticks vs FYERS; derived 5m/15m/60m/1d vs FYERS's own;
the derived day vs the NSE bhavcopy (close, OI 1 %). The Simulator's Gaps tab shows
them (Conflicts, Worst conflicts).

**Backup:** `ops/linux/ch_backup.py backup` (last step of altair-tsdb.service): ClickHouse
`BACKUP DATABASE` to /srv/altair-chbackup, a full each month and incrementals on it, uploaded
as release assets (<1.9 GB parts) of the private altair-data repo; MANIFEST.csv, ddl.sql
and rows.csv committed under `clickhouse/`. Needs a fine-grained token (altair-data only,
Contents read/write) in /etc/altair/github_backup.token; without it the step is skipped.
Fresh box: install ClickHouse (`clickhouse_setup.sh --go`), clone altair-data, then
`ops/linux/ch_backup.py restore --go`.
