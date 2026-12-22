"""Tests for research/oi/study_engine.py: the replay test's statistics, prices and turns."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "research" / "oi"))
import study_engine as se  # noqa: E402


def minutes(*hm: str) -> np.ndarray:
    return np.array([np.datetime64(f"2026-12-22T{x}") for x in hm], dtype="datetime64[ns]")


class Statistics(unittest.TestCase):
    def test_wilson_interval(self):
        lo, hi = se.wilson(60, 100)
        self.assertAlmostEqual(lo, 0.5020, places=3)
        self.assertAlmostEqual(hi, 0.6906, places=3)
        self.assertTrue(all(math.isnan(x) for x in se.wilson(0, 0)))

    def test_holm_step_down_and_nan(self):
        self.assertEqual(se.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06])
        out = se.holm([0.01, math.nan, 0.02])
        self.assertEqual((out[0], out[2]), (0.02, 0.02))
        self.assertTrue(math.isnan(out[1]))

    def test_baseline_is_the_better_of_always_up_and_always_down(self):
        self.assertEqual(se.baseline(np.array([1, 1, 1, -1])), 0.75)
        self.assertEqual(se.baseline(np.array([-1, -1, 1, -1])), 0.75)

    def test_binomial_against_the_baseline(self):
        self.assertLess(se.binom_greater(70, 100, 0.5), 0.0001)
        self.assertGreater(se.binom_greater(52, 100, 0.5), 0.3)

    def test_day_block_bootstrap(self):
        days = np.repeat(np.arange(10), 20)
        out = np.tile(np.r_[np.ones(10), -np.ones(10)], 10)
        always_right = np.ones(200, bool)
        self.assertEqual(se.boot_share(days, always_right, out, n=500), 1.0)
        coin = np.zeros(200, bool)
        self.assertEqual(se.boot_share(days, coin, out, n=500), 0.0)
        self.assertTrue(math.isnan(se.boot_share(np.zeros(5), np.ones(5, bool), np.ones(5), n=10)))


class Prices(unittest.TestCase):
    def test_price_is_the_last_bar_started_before_and_must_be_fresh(self):
        t = minutes("09:15", "09:16", "09:20")
        c = np.array([100.0, 101.0, 105.0])
        self.assertEqual(se.price_at(t, c, pd.Timestamp("2026-12-22 09:17")), 101.0)
        self.assertEqual(se.price_at(t, c, pd.Timestamp("2026-12-22 09:20")), 101.0)   # 09:20 bar not done
        self.assertEqual(se.price_at(t, c, pd.Timestamp("2026-12-22 09:21")), 105.0)
        self.assertTrue(math.isnan(se.price_at(t, c, pd.Timestamp("2026-12-22 09:30"))))  # 10 min old
        self.assertTrue(math.isnan(se.price_at(t, c, pd.Timestamp("2026-12-22 09:15"))))  # nothing before

    def test_zigzag_alternates_and_ends_at_the_running_extreme(self):
        c = np.array([100, 101, 103, 102, 100.5, 99, 100, 101.5, 102.0])
        t = minutes(*[f"10:{i:02d}" for i in range(len(c))])
        piv = se.zigzag(t, c, 0.02)
        self.assertEqual([(float(p), k) for _, p, k in piv], [(100.0, -1), (103.0, 1), (99.0, -1), (102.0, 1)])
        self.assertEqual(piv[0][0], t[0])          # the open as a low: replay_day does not count it as a turn
        self.assertEqual(se.zigzag(t, np.full(9, 100.0), 0.02), [])                   # no swing


class Calls(unittest.TestCase):
    def frame(self):
        T = [f"{9 + (45 + 15 * i) // 60:02d}:{(45 + 15 * i) % 60:02d}" for i in range(8)]
        return pd.DataFrame({"day": "2026-12-22", "T": T, "score": [0.5, -0.4, 0.1, 0.3, -0.2, 0.6, 0.0, -0.9],
                             "price": 25000.0, "move_15": [10, -5, 3, -2, -4, 8, 1, 0],
                             "prior_15": [1, 1, -1, 1, 1, -1, np.nan, 1],
                             "move_30": [10, -5, 3, -2, -4, 8, 1, 0], "prior_30": [1] * 8})

    def test_non_overlapping_points_and_zero_moves(self):
        x = se.calls_at(self.frame(), 30)
        self.assertEqual(list(x["T"]), ["09:45", "10:15", "10:45", "11:15"][:len(x)])
        self.assertTrue((se.calls_at(self.frame(), 15).move_15 != 0).all())

    def test_evaluate_counts_hits_precision_recall(self):
        x = se.calls_at(self.frame(), 15)
        r = se.evaluate(x, se.score_dir(x), 15)
        # calls: 0.5 up (+10 right), -0.4 down (-5 right), 0.3 up (-2 wrong), -0.2 down (-4 right), 0.6 up (+8 right)
        self.assertEqual((r["n"], r["hits"]), (5, 4))
        self.assertAlmostEqual(r["prec_bull"], 2 / 3)
        self.assertAlmostEqual(r["prec_bear"], 1.0)
        self.assertAlmostEqual(r["recall_up"], 2 / 4)          # up moves: +10, +3, +8, +1
        self.assertAlmostEqual(r["false_bull"], 1 / 3)         # down moves: -5, -2, -4
        self.assertAlmostEqual(r["pts"], (10 + 5 - 2 + 4 + 8) / 5)
        self.assertAlmostEqual(r["cost"], 12.5)
        # momentum on the same calls: prior +1, +1, +1, +1, -1 vs outcomes +1, -1, -1, -1, +1
        self.assertAlmostEqual(r["momentum"], 1 / 5)


class FlowTest(unittest.TestCase):
    """The order-flow test (HYPOTHESES_ENGINE.md, addendum): nothing before the 40th session, then one run."""

    @staticmethod
    def usable(n: int) -> pd.DataFrame:
        days = pd.bdate_range("2026-12-01", periods=n).strftime("%Y-%m-%d")
        return pd.DataFrame({"day": days, "set": ["TEST"] * (n // 2) + ["FORWARD"] * (n - n // 2), "ok": True})

    @staticmethod
    def readings(days: pd.DataFrame) -> pd.DataFrame:
        """Moves of 60 points, up or down at random (seeded); the flow part always right, the score a coin."""
        rng = np.random.default_rng(7)
        rows = []
        for d, w in zip(days.day, days.set):
            for u in ("NIFTY", "BANKNIFTY"):
                for i in range(23):                                      # 09:45 .. 15:15
                    m = 585 + 15 * i
                    up = rng.choice([-1, 1])
                    row = {"day": d, "set": w, "index": u, "T": f"{m // 60:02d}:{m % 60:02d}", "price": 25000.0,
                           "part_flow": 0.5 * up, "score": 0.4 * rng.choice([-1, 1])}
                    for h in se.H:
                        row[f"move_{h}"] = 60.0 * up if m + h <= 930 else math.nan
                        row[f"prior_{h}"] = -60.0 * up
                    rows.append(row)
        return pd.DataFrame(rows)

    def test_a_perfect_part_passes_and_a_coin_fails(self):
        t = se.flow_tests(self.readings(self.usable(40)))
        f = t[t.set == "FLOW"]
        self.assertEqual(len(f), 12)                                     # 2 rules x 2 indices x 3 horizons
        self.assertEqual(set(f[f.subject == "flow part"].verdict), {"PASS"})
        self.assertNotIn("PASS", set(f[f.subject == "score with flow"].verdict))
        self.assertEqual(set(t.set), {"FLOW", "FORWARD", "BACKFILL"})
        self.assertFalse(t[t.set != "FLOW"].passes.any())                # the subgroups are reported, not tested

    def test_no_outcome_before_the_40th_session(self):
        import contextlib
        import io
        from unittest import mock
        out = io.StringIO()
        with mock.patch.object(se, "usable_sessions", return_value=self.usable(39)), \
                mock.patch.object(se, "replay", side_effect=AssertionError("looked early")), contextlib.redirect_stdout(out):
            self.assertEqual(se.flow_main(Path("/nowhere"), 1), 0)
        self.assertIn("39 of 40", out.getvalue())

    def test_the_run_uses_the_first_40_with_order_flow(self):
        import contextlib
        import io
        import tempfile
        from unittest import mock
        days = self.usable(45)
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(se, "usable_sessions", return_value=days), \
                mock.patch.object(se, "replay", return_value=self.readings(days.head(40))) as rp, \
                mock.patch.object(se, "RESULTS", Path(td)), mock.patch.object(se, "HERE", Path(td)), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(se.flow_main(Path("/nowhere"), 1), 0)
            self.assertEqual(list(rp.call_args.args[1]), list(days.day[:40]))
            self.assertTrue(rp.call_args.kwargs["side"])
            text = (Path(td) / "RESULTS_ENGINE_FLOW.md").read_text()
        self.assertIn("6 of 12 tests pass", text)
        self.assertIn("22 backfilled from the tapes, 18 recorded", text)


if __name__ == "__main__":
    unittest.main()
