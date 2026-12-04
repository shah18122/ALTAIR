"""Tests for ops/linux/tsdb.py (the ClickHouse loader).

The SQL is checked as text everywhere, and run for real through chdb (embedded
ClickHouse) where it is installed (`pip install chdb`); without it those tests skip.
"""

from __future__ import annotations

import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tsdb  # noqa: E402

try:
    from chdb import session as chs  # type: ignore
except ImportError:  # pragma: no cover
    chs = None

TRADES = ("recv_time,exch_time,fyers,last,last_qty,volume,oi,exch_time_is_recv,source\n"
          "2026-12-04T09:15:00.123+05:30,2026-12-04T09:15:00.000+05:30,NSE:BANKNIFTY26DECFUT,53210.5,30,1200,,0,fyers_live\n"
          "2026-12-04T09:15:00.456+05:30,,NSE:BANKNIFTY26DECFUT,53211,15,1215,99,1,fyers_live\n"
          "bad,,NSE:X,1,1,1,1,0,fyers_live\n")
VOL = ("time,underlying,spot,india_vix,expiry,days_to_expiry,forward,atm_strike,atm_iv,term_vol,strikes_used,"
       "chain_vix30,rv_15m,rv_60m,rv_session,source\n"
       "2026-12-04T09:16:00+05:30,BANKNIFTY,53200,13.1,2026-12-30,26,53300,53300,0.142,0.15,21,0.13,0.11,,,fyers_live\n")


class Sql(unittest.TestCase):
    def test_types(self):
        s = tsdb.create_sql("trades", TRADES.splitlines()[0].split(","))
        self.assertIn("`recv_time` DateTime64(3, 'Asia/Kolkata')", s)
        self.assertIn("`exch_time` Nullable(DateTime64(3, 'Asia/Kolkata'))", s)
        self.assertIn("`fyers` LowCardinality(String)", s)
        self.assertIn("`last` Nullable(Float64)", s)
        self.assertIn("ORDER BY (`fyers`, `recv_time`)", s)
        self.assertIn("PARTITION BY toYYYYMM(day)", s)

    def test_rejects_odd_names(self):
        with self.assertRaises(ValueError):
            tsdb.ident("a`; DROP TABLE x")

    def test_new_column_is_added_not_failed(self):
        h = ["time", "fyers", "close", "new_feature"]
        self.assertEqual(tsdb.add_columns_sql("bars_1m", h, {"day", "time", "fyers", "close"}),
                         ["ALTER TABLE altair.`bars_1m` ADD COLUMN IF NOT EXISTS `new_feature` Nullable(Float64)"])

    def test_market_hours(self):
        ist = tsdb.dt.timezone(tsdb.dt.timedelta(hours=5, minutes=30))
        self.assertTrue(tsdb.in_market_hours(dt.datetime(2026, 12, 4, 10, 0, tzinfo=ist)))
        self.assertFalse(tsdb.in_market_hours(dt.datetime(2026, 12, 4, 16, 20, tzinfo=ist)))
        self.assertFalse(tsdb.in_market_hours(dt.datetime(2026, 12, 5, 10, 0, tzinfo=ist)))   # Saturday

    def test_dry_run_changes_nothing(self):
        self.assertEqual(tsdb.main(["load", "--day", "2001-01-01"]), 0)


@unittest.skipIf(chs is None, "chdb not installed")
class RealClickHouse(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.s = chs.Session(str(Path(self.tmp.name) / "db"))
        self.s.query("CREATE DATABASE IF NOT EXISTS altair")

    def tearDown(self):
        self.s.close()
        self.tmp.cleanup()

    def load(self, table, text, day=None, extra=None):
        f = Path(self.tmp.name) / f"{table}.csv"
        f.write_text(text)
        header = text.splitlines()[0].split(",")
        self.s.query(tsdb.create_sql(table, (["series"] if extra else []) + header))
        src = f"file('{f}', 'CSVWithNames', '@STRUCT@')"
        self.s.query(tsdb.insert_sql(table, header, day, source=src, extra=extra),
                     "CSV")

    def q(self, sql):
        return str(self.s.query(sql, "CSV")).strip()

    def test_ticks_typed_and_bad_rows_dropped(self):
        self.load("trades", TRADES, day="2026-12-04")
        self.assertEqual(self.q("SELECT count() FROM altair.trades"), "2")
        self.assertEqual(self.q("SELECT toString(min(recv_time)) FROM altair.trades"), '"2026-12-04 09:15:00.123"')
        self.assertEqual(self.q("SELECT countIf(oi IS NULL), countIf(exch_time IS NULL), sum(exch_time_is_recv) FROM altair.trades"),
                         "1,1,1")
        self.assertEqual(self.q("SELECT DISTINCT toString(day) FROM altair.trades"), '"2026-12-04"')

    def test_minute_file_day_from_row(self):
        self.load("vol_1m", VOL)
        self.assertEqual(self.q("SELECT toString(day), atm_iv, rv_60m IS NULL, expiry FROM altair.vol_1m"),
                         '"2026-12-04",0.142,1,"2026-12-30"')

    def test_history_series_label(self):
        self.load("fyers_history", "time,open,high,low,close,volume,oi,source\n"
                  "2026-12-03T09:15:00+05:30,1,2,0.5,1.5,10,,fyers\n", extra={"series": "nse/banknifty/1m"})
        self.assertEqual(self.q("SELECT series, close FROM altair.fyers_history"), '"nse/banknifty/1m",1.5')


if __name__ == "__main__":
    unittest.main()
