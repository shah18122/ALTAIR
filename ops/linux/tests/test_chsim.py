"""Tests for ops/linux/chsim.py (backtests on the ClickHouse library) and datalib.py helpers."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import chsim  # noqa: E402
import datalib  # noqa: E402


def bars(prices, start=555):
    return [(start + i, p, p + 1, p - 1, p) for i, p in enumerate(prices)]


class ChsimTest(unittest.TestCase):
    def test_params_typed_and_checked(self):
        p = chsim.parse_params("orb", "range_min=30, target_r=1.5")
        self.assertEqual(p["range_min"], 30)
        self.assertEqual(p["target_r"], 1.5)
        self.assertEqual(p["exit"], "15:20")
        with self.assertRaises(ValueError):
            chsim.parse_params("orb", "nope=1")

    def test_orb_long_hits_target(self):
        # range 99..101 for 15 minutes, then a climb: long above 101, target 101 + 2*... reached.
        b = bars([100] * 15 + [100 + i for i in range(1, 40)])
        t = chsim.run_orb(b, chsim.parse_params("orb", ""), "NIFTY", "NSE:NIFTY-FUT1")
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0]["side"], "long")
        self.assertEqual(t[0]["why"], "target")
        self.assertGreater(t[0]["gross"], 0)
        self.assertAlmostEqual(t[0]["net"], t[0]["gross"] - t[0]["costs"], places=2)

    def test_orb_no_break_no_trade(self):
        self.assertEqual(chsim.run_orb(bars([100] * 300), chsim.parse_params("orb", ""), "NIFTY", "X"), [])

    def test_ma_flat_by_exit(self):
        b = bars([100 + (i % 50) for i in range(375)])
        t = chsim.run_ma(b, chsim.parse_params("ma_cross", ""), "BANKNIFTY", "X")
        self.assertTrue(t)
        self.assertLessEqual(t[-1]["exit_time"], "15:20")

    def test_stats(self):
        s = chsim.stats([100.0, -50.0, 25.0], [{"net": 100.0, "gross": 110, "costs": 10}, {"net": -50.0, "gross": -45, "costs": 5}])
        self.assertEqual(s["days"], 3)
        self.assertEqual(s["net"], 75.0)
        self.assertEqual(s["max_dd"], -50.0)
        self.assertEqual(s["win_rate"], 0.5)

    def test_option_costs_positive(self):
        self.assertGreater(chsim.opt_costs(100, 50, 65, 0.25), 2 * chsim.BROKER)


class DatalibTest(unittest.TestCase):
    def test_ts_to_ist(self):
        self.assertEqual(datalib._ts("2026-12-09T09:15:00+05:30"), "2026-12-09 09:15:00")
        self.assertEqual(datalib._ts("2026-12-09T03:45:00+00:00"), "2026-12-09 09:15:00")

    def test_timeline_sql_shape(self):
        sql = datalib.timeline_sql(2026)
        self.assertIn("argMax(src, prio)", sql)
        self.assertIn("'recorder', 2", sql)
        self.assertIn("toYear(time) = 2026", sql)
        self.assertNotIn("other_1m", sql)     # drive-ticks / dataset never enter the FYERS timeline


if __name__ == "__main__":
    unittest.main()


class TicklibTest(unittest.TestCase):
    def test_chain_and_rule(self):
        import ticklib
        self.assertIn("FROM altair.ticks", ticklib.tick_1s_sql("2026-12-09"))
        self.assertIn("FROM altair.tick_1s", ticklib.tick_1m_sql("2026-12-09"))      # 1m from 1s, not from ticks
        self.assertIn("FROM altair.timeline_1m", ticklib.bars_tf_sql("5m", 5, 202612))  # 5m+ from the timeline
        work, _, _ = ticklib.work_sql(202612)
        self.assertIn("conflict", work)
        tl = ticklib.timeline_from_work(202612)
        self.assertIn("has_t AND NOT conflict, 't', has_f, 'f', 'o'", tl)           # ticks, else FYERS, else other
        self.assertIn("conflict:fyers_wins", tl)
        checks = " ".join(ticklib.conflicts_1m_sql(202612) + ticklib.conflicts_tf_sql(2026))
        for c in ("ticks_vs_fyers_1m", "missing_in_ticks", "time_shift", "derived_vs_fyers_", "derived_vs_nse_bhavcopy_1d"):
            self.assertIn(c, checks)
