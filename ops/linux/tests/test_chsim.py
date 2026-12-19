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


def write_gz(path, rows):
    import csv
    import gzip
    with gzip.open(path, "wt", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def leg(ev, nd, ce=(100.0, 80.0), pe=(90.0, 120.0)):
    return {"day": ev, "symbol": "NIFTY", "next_day": nd, "spot_open": "20000", "spot_close": "20100",
            "fut_expiry": "2023-01-25", "fut_open": "20050", "fut_close": "20120", "opt_expiry": "2023-01-05",
            "strike": "20000", "ce_open": ce[0], "ce_close": ce[1], "pe_open": pe[0], "pe_close": pe[1]}


class OiRulesTest(unittest.TestCase):
    """oi_* strategies: daily OI study rules priced from research/oi/results (no ClickHouse)."""

    def test_conditions(self):
        sig = {"fut_build": "short build-up", "F1": "-1", "O2": ""}
        self.assertTrue(chsim.oi_cond("short_build", sig, None))
        self.assertFalse(chsim.oi_cond("long_build", sig, None))
        self.assertTrue(chsim.oi_cond("F1-", sig, None))
        self.assertFalse(chsim.oi_cond("F1+", sig, None))
        self.assertIsNone(chsim.oi_cond("O2+", sig, None))            # warm-up: no reading
        self.assertTrue(chsim.oi_cond("A3", sig, {"A3": "1.0"}))
        self.assertIsNone(chsim.oi_cond("A3", sig, {"A3": ""}))
        self.assertIsNone(chsim.oi_cond("long_build", {}, None))
        for bad in ("A7", "F9+", "up"):
            with self.assertRaises(ValueError):
                chsim.oi_cond(bad, sig, {})

    def test_direction_trade(self):
        p = chsim.parse_params("oi_direction", "signal=F1")
        tt, why = chsim.oi_day("oi_direction", p, "NIFTY", leg("2023-01-02", "2023-01-03"), {"F1": "1"}, None)
        t = tt[0]
        self.assertEqual((t["side"], t["entry"], t["exit"], t["qty"]), ("long", 20000.0, 20100.0, 65))
        self.assertEqual(t["gross"], 100 * 65)
        self.assertAlmostEqual(t["costs"], 4e-4 * 20000 * 65, places=2)
        self.assertEqual(why, "F1 up on 2023-01-02")
        p = chsim.parse_params("oi_direction", "signal=F1,on=fut")
        t = chsim.oi_day("oi_direction", p, "NIFTY", leg("2023-01-02", "2023-01-03"), {"F1": "-1"}, None)[0][0]
        self.assertEqual((t["side"], t["gross"]), ("short", -70 * 65))
        self.assertEqual(chsim.oi_day("oi_direction", p, "NIFTY", leg("e", "d"), {"F1": "0"}, None)[0], [])
        self.assertIsNone(chsim.oi_day("oi_direction", p, "NIFTY", leg("e", "d"), {"F1": ""}, None)[0])

    def test_option_side_sells_the_signal_leg(self):
        p = chsim.parse_params("oi_option_side", "signal=O2")
        up = chsim.oi_day("oi_option_side", p, "NIFTY", leg("e", "d"), {"O2": "1"}, None)[0][0]
        self.assertEqual((up["symbol"], up["side"]), ("NIFTY 20000 PE 2023-01-05", "short"))
        self.assertEqual(up["gross"], (90 - 120) * 65)
        self.assertAlmostEqual(up["costs"], (0.0125 * 90 + 1.0) * 65, places=2)    # the study's cost
        down = chsim.oi_day("oi_option_side", p, "NIFTY", leg("e", "d"), {"O2": "-1"}, None)[0][0]
        self.assertEqual(down["symbol"], "NIFTY 20000 CE 2023-01-05")
        p = chsim.parse_params("oi_option_side", "signal=O2,cost_pts=5")
        t = chsim.oi_day("oi_option_side", p, "NIFTY", leg("e", "d"), {"O2": "-1"}, None)[0][0]
        self.assertAlmostEqual(t["costs"], (0.0125 * 100 + 5.0) * 65, places=2)
        gone = leg("e", "d", ce=("", ""))
        self.assertIsNone(chsim.oi_day("oi_option_side", p, "NIFTY", gone, {"O2": "-1"}, None)[0])

    def test_straddle_when(self):
        sig, flagged, calm = {}, {"A0": "1"}, {"A0": "0"}
        for when, fl, n in (("skip", flagged, 0), ("skip", calm, 2), ("only", flagged, 2), ("only", calm, 0),
                            ("all", flagged, 2)):
            p = chsim.parse_params("oi_straddle", f"cond=A0,when={when}")
            self.assertEqual(len(chsim.oi_day("oi_straddle", p, "NIFTY", leg("e", "d"), sig, fl)[0]), n, when)
        p = chsim.parse_params("oi_straddle", "cond=A0,when=skip")
        self.assertIsNone(chsim.oi_day("oi_straddle", p, "NIFTY", leg("e", "d"), sig, None)[0])

    def test_run_writes_the_usual_files(self):
        import csv
        import json
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            res, out = Path(tmp) / "res", Path(tmp) / "out"
            res.mkdir()
            write_gz(res / "signals_daily.csv.gz", [
                {"day": "2022-12-29", "symbol": "NIFTY", "fut_build": "long build-up", "F1": "1"},
                {"day": "2022-12-30", "symbol": "NIFTY", "fut_build": "short build-up", "F1": "-1"},
                {"day": "2023-01-02", "symbol": "NIFTY", "fut_build": "flat", "F1": "0"},
                {"day": "2023-01-02", "symbol": "BANKNIFTY", "fut_build": "flat", "F1": "1"}])
            write_gz(res / "legs_daily.csv.gz", [leg("2022-12-29", "2022-12-30"), leg("2022-12-30", "2023-01-02"),
                                                 leg("2023-01-02", "2023-01-03"),
                                                 dict(leg("2023-01-02", "2023-01-03"), symbol="BANKNIFTY")])
            write_gz(res / "flows_daily.csv.gz", [{"day": "2022-12-29", "symbol": "NIFTY", "A0": "0"}])
            with mock.patch.object(chsim, "OI_DIR", res), mock.patch.object(chsim, "OUT", out), \
                    mock.patch.object(chsim, "ClickHouse", side_effect=AssertionError("no ClickHouse for oi_*")):
                rc = chsim.main(["run", "--strategy", "oi_direction", "--under", "NIFTY", "--from", "2022-12-01",
                                 "--to", "2023-01-31", "--params", "signal=F1"])
                self.assertEqual(rc, 0)
                d = Path((out / "latest.txt").read_text().strip())
                s = json.loads((d / "summary.json").read_text())
                self.assertEqual((s["days"], s["trades"], s["skipped"]), (3, 2, 0))
                # long 2022-12-30 (+100 pts), short 2023-01-02 (-100 pts), each less 4 bp of 20000 a lot;
                # both evenings are in 2022, so both count in the dev part of the split
                self.assertAlmostEqual(s["split"]["2019-2022"], (6500 - 520) + (-6500 - 520), places=2)
                self.assertAlmostEqual(s["split"]["2023 on"], 0.0, places=2)
                days = list(csv.DictReader((d / "days.csv").read_text().splitlines()))
                self.assertEqual([r["day"] for r in days], ["2023-01-03", "2023-01-02", "2022-12-30"])  # newest first
                self.assertEqual(days[0]["note"], "F1 flat on 2023-01-02")
                self.assertEqual(len(list(csv.DictReader((d / "trades.csv").read_text().splitlines()))), 2)
                self.assertEqual(chsim.main(["run", "--strategy", "oi_straddle", "--params", "cond=up,when=only"]), 1)
                self.assertEqual(chsim.main(["run", "--strategy", "oi_direction", "--params", "signal=Z9"]), 1)


def tf_path(j: int, **over) -> dict:
    """paths_daily row for evening j of a 4-evening NIFTY week; expiry 2023-01-05 (session 5 after the first
    evening), final settlement 18100. ATM 18000 (close strikes) / 18050 (open strikes); 1-sd 18300 / 17700."""
    ev = ["2022-12-29", "2022-12-30", "2023-01-02", "2023-01-03"]
    ss = ["2022-12-30", "2023-01-02", "2023-01-03", "2023-01-04", "2023-01-05"]
    n_exp = 5 - j
    row = {"day": ev[j], "symbol": "NIFTY", "expiry": "2023-01-05", "F": "18000", "iv": "0.12", "n_t": str(n_exp),
           "n_exp": str(n_exp), "final": "18100", "open": "18040"}
    for k in range(1, 6):
        row[f"d{k}"] = ss[j + k - 1] if k <= n_exp else ""
    prices = {"ac": (18000, "CE", [100, 92, 84, 76, 68], [90, 80, 70, 60]),
              "ap": (18000, "PE", [110, 104, 98, 92, 86], [100, 95, 90, 85]),
              "oc": (18300, "CE", [30, 26, 22, 18, 14], [25, 20, 15, 10]),
              "op": (17700, "PE", [35, 31, 27, 23, 19], [30, 25, 20, 15]),
              "bc": (18050, "CE", [80, 74, 68, 62, 56], [70, 65, 60, 55]),
              "bp": (18050, "PE", [120, 114, 108, 102, 96], [110, 105, 100, 95]),
              "sc": (18300, "CE", [30, 26, 22, 18, 14], [25, 20, 15, 10]),
              "sp": (17700, "PE", [35, 31, 27, 23, 19], [30, 25, 20, 15])}
    for leg, (k, right, opens, closes) in prices.items():
        row[f"{leg}_k"], row[f"{leg}_o1"] = str(k), str(opens[j])
        for s in range(1, 6):
            i = j + s - 1
            if s > n_exp:
                row[f"{leg}_c{s}"] = ""
            elif s == n_exp:                                        # settles: intrinsic at 18100
                row[f"{leg}_c{s}"] = str(max(18100 - k, 0) if right == "CE" else max(k - 18100, 0))
            else:
                row[f"{leg}_c{s}"] = str(closes[i])
    row.update(over)
    return row


def tf_tables(*rows) -> tuple[dict, dict, dict]:
    paths = {(r["day"], r["symbol"]): r for r in (rows or [tf_path(j) for j in range(4)])}
    sigs = {(d, "NIFTY"): {"day": d, "symbol": "NIFTY", "F1": f, "fut_build": b}
            for d, f, b in (("2022-12-29", "1", "long build-up"), ("2022-12-30", "-1", "short build-up"),
                            ("2023-01-02", "0", "flat"), ("2023-01-03", "", ""))}
    flows = {(d, "NIFTY"): {"day": d, "symbol": "NIFTY", "A0": a}
             for d, a in (("2022-12-29", "1"), ("2022-12-30", "0"), ("2023-01-02", "0"), ("2023-01-03", ""))}
    return paths, sigs, flows


def charge(o: float, x: float, lot: int, settled: bool) -> float:
    """research/s1_straddle 2026 charges per unit for one leg, written out again for the test."""
    sl = lambda p: max(0.0025 * p, 0.10)  # noqa: E731
    stt, exch, sebi, brok = 0.0015 * o, 0.0003503 * o, 1e-6 * o, 20 / lot
    out = sl(o) + stt
    if not settled:
        out += sl(x) + 0.00003 * x
        exch, sebi, brok = exch + 0.0003503 * x, sebi + 1e-6 * x, brok + 20 / lot
    return out + exch + sebi + brok + 0.18 * (brok + exch + sebi)


class OiOptionsTest(unittest.TestCase):
    """oi_options: research/oi/timeframes.py positions (option selling held 1-5 sessions or to expiry)."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "research" / "oi"))
        import timeframes
        cls.tf = timeframes

    def run_rule(self, structure, hold, **kw):
        paths, sigs, flows = tf_tables()
        return self.tf.positions(paths, sigs, flows, "NIFTY", structure, hold, **kw)

    def test_intraday_straddle_gross_costs_net(self):
        pos, skipped = self.run_rule("straddle", "1")
        self.assertEqual([p["entry_day"] for p in pos], ["2022-12-30", "2023-01-02", "2023-01-03", "2023-01-04"])
        self.assertEqual(skipped, [])
        p = pos[0]
        self.assertEqual((p["exit_day"], p["settled"]), ("2022-12-30", False))
        self.assertEqual([x["label"] for x in p["legs"]], ["NIFTY 18000 CE 2023-01-05", "NIFTY 18000 PE 2023-01-05"])
        self.assertAlmostEqual(p["gross"], ((100 - 90) + (110 - 100)) * 65)
        costs = (charge(100, 90, 65, False) + charge(110, 100, 65, False)) * 65
        self.assertAlmostEqual(p["costs"], costs, places=6)
        self.assertAlmostEqual(p["net"], p["gross"] - costs, places=6)
        self.assertLess(p["net_2x"], p["net"])                       # double slippage costs more
        self.assertAlmostEqual(p["ret"], p["net"] / 65 / 18000)

    def test_expiry_settles_at_intrinsic_without_exit_charges(self):
        for hold in ("E", "5"):                                       # 5 sessions reach the expiry here
            pos, _ = self.run_rule("straddle", hold)
            self.assertEqual(len(pos), 1, hold)                       # one position at a time
            p = pos[0]
            self.assertEqual((p["entry_day"], p["exit_day"], p["settled"]), ("2022-12-30", "2023-01-05", True))
            self.assertEqual([x["exit"] for x in p["legs"]], [100.0, 0.0])       # final 18100
            self.assertAlmostEqual(p["gross"], ((100 - 100) + (110 - 0)) * 65)
            self.assertAlmostEqual(p["costs"], (charge(100, 0, 65, True) + charge(110, 0, 65, True)) * 65, places=6)

    def test_hold_waits_for_the_last_exit(self):
        pos, _ = self.run_rule("strangle", "2")
        self.assertEqual([(p["entry_day"], p["exit_day"]) for p in pos],
                         [("2022-12-30", "2023-01-02"), ("2023-01-03", "2023-01-04")])
        self.assertAlmostEqual(pos[0]["gross"], ((30 - 20) + (35 - 25)) * 65)
        self.assertAlmostEqual(pos[1]["gross"], ((22 - 10) + (27 - 15)) * 65)
        self.assertFalse(pos[1]["settled"])
        paths, sigs, flows = tf_tables(tf_path(3))                    # expiry is session 2: settles there
        p = self.tf.positions(paths, sigs, flows, "NIFTY", "strangle", "3")[0][0]
        self.assertEqual((p["exit_day"], p["settled"], [x["exit"] for x in p["legs"]]), ("2023-01-05", True, [0.0, 0.0]))

    def test_conditions_and_signal_legs(self):
        pos, skipped = self.run_rule("straddle", "1", cond="A0", when="only")
        self.assertEqual([p["day"] for p in pos], ["2022-12-29"])
        self.assertEqual(skipped, ["2023-01-03: no A0 reading"])
        pos, _ = self.run_rule("straddle", "1", cond="long_build", when="skip")
        self.assertEqual([p["day"] for p in pos], ["2022-12-30", "2023-01-02"])
        pos, skipped = self.run_rule("signal", "1", signal="F1")
        self.assertEqual([(p["day"], p["legs"][0]["right"]) for p in pos], [("2022-12-29", "PE"), ("2022-12-30", "CE")])
        self.assertEqual(skipped, ["2023-01-03: no F1 reading"])        # 2023-01-02 is flat: no trade
        self.assertTrue(pos[0]["why"].startswith("F1 up on 2022-12-29"))

    def test_strikes_at_the_open(self):
        pos, _ = self.run_rule("straddle", "1", strikes="open")
        self.assertEqual([x["strike"] for x in pos[0]["legs"]], [18050.0, 18050.0])
        self.assertAlmostEqual(pos[0]["gross"], ((80 - 70) + (120 - 110)) * 65)
        self.assertIn("strikes at the open", pos[0]["why"])
        pos, _ = self.run_rule("call", "1", strikes="close")
        self.assertEqual(pos[0]["legs"][0]["label"], "NIFTY 18000 CE 2023-01-05")

    def test_missing_prices_are_listed(self):
        rows = [tf_path(0, ac_o1=""), tf_path(1), tf_path(2, ap_c1=""), tf_path(3)]
        paths, sigs, flows = tf_tables(*rows)
        pos, skipped = self.tf.positions(paths, sigs, flows, "NIFTY", "straddle", "1")
        self.assertEqual([p["day"] for p in pos], ["2022-12-30", "2023-01-03"])
        self.assertEqual(skipped, ["2022-12-29: no open for the CE at t+1", "2023-01-02: no price for the PE at session 1"])
        far = tf_path(3, n_exp="", final="", d2="")                     # expiry after the last file
        paths, sigs, flows = tf_tables(far)
        self.assertEqual(self.tf.positions(paths, sigs, flows, "NIFTY", "put", "E")[1],
                         ["2023-01-03: expiry 2023-01-05 after the last file"])

    def test_bad_settings(self):
        paths, sigs, flows = tf_tables()
        for kw in ({"structure": "bogus"}, {"hold": "4"}, {"strikes": "mid"}, {"when": "maybe"},
                   {"structure": "signal", "signal": "Z9"}, {"when": "only", "cond": "up"}):
            args = {"structure": "straddle", "hold": "1", **kw}
            with self.assertRaises(ValueError, msg=str(kw)):
                self.tf.positions(paths, sigs, flows, "NIFTY", args.pop("structure"), args.pop("hold"), **args)

    def test_chsim_run_writes_gross_net_and_legs(self):
        import csv
        import json
        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as tmp:
            res, out = Path(tmp) / "res", Path(tmp) / "out"
            res.mkdir()
            paths, sigs, flows = tf_tables()
            write_gz(res / "paths_daily.csv.gz", list(paths.values()))
            write_gz(res / "signals_daily.csv.gz", list(sigs.values()))
            write_gz(res / "flows_daily.csv.gz", list(flows.values()))
            with mock.patch.object(chsim, "OI_DIR", res), mock.patch.object(chsim, "OUT", out), \
                    mock.patch.object(chsim, "ClickHouse", side_effect=AssertionError("no ClickHouse for oi_*")):
                rc = chsim.main(["run", "--strategy", "oi_options", "--under", "NIFTY", "--from", "2022-12-01",
                                 "--to", "2023-01-31", "--params", "structure=straddle,hold=E,strikes=close"])
                self.assertEqual(rc, 0)
                d = Path((out / "latest.txt").read_text().strip())
                s = json.loads((d / "summary.json").read_text())
                self.assertEqual((s["days"], s["trades"]), (1, 2))      # one position, two legs
                self.assertAlmostEqual(s["gross"], 110 * 65, places=2)
                self.assertAlmostEqual(s["net"], s["gross"] - s["costs"], places=1)
                self.assertAlmostEqual(s["split"]["2019-2022"], s["net"], places=1)   # decided 2022-12-29
                legs = list(csv.DictReader((d / "trades.csv").read_text().splitlines()))
                self.assertEqual([(t["symbol"], t["exit_time"]) for t in legs],
                                 [("NIFTY 18000 CE 2023-01-05", "2023-01-05 expiry"),
                                  ("NIFTY 18000 PE 2023-01-05", "2023-01-05 expiry")])
                days = list(csv.DictReader((d / "days.csv").read_text().splitlines()))
                self.assertEqual([r["day"] for r in days], ["2023-01-05"])
                for bad in ("structure=bogus", "hold=4", "strikes=mid", "nope=1"):
                    self.assertEqual(chsim.main(["run", "--strategy", "oi_options", "--params", bad]), 1, bad)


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
