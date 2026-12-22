"""Tests for research/oi/positioning.py and ops/linux/nse_eod.py on hand-made chains."""
from __future__ import annotations

import csv
import gzip
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "research" / "oi"))

import pandas as pd  # noqa: E402

import positioning as pz  # noqa: E402

COLS = ["day", "instrument", "symbol", "expiry", "strike", "right", "open", "high", "low", "close", "settle",
        "contracts", "oi", "chg_oi", "underlying_price", "lot", "source"]
PART = ('"Participant wise Open Interest (no. of contracts) in Equity Derivatives as on Dec 16, 2026",,\n'
        "Client Type,Future Index Long,Future Index Short,Future Stock Long,Future Stock Short\t,Option Index Call Long,"
        "Option Index Put Long,Option Index Call Short,Option Index Put Short,Option Stock Call Long,Option Stock Put Long,"
        "Option Stock Call Short,Option Stock Put Short,Total Long Contracts\t,Total Short Contracts\t\n"
        "Client,100,50,0,0,10,20,30,40,0,0,0,0,0,0\nDII,5,5,0,0,0,0,0,0,0,0,0,0,0,0\n"
        "FII,40,{fs},0,0,1,2,3,4,0,0,0,0,0,0\nPro,7,9,0,0,0,0,0,0,0,0,0,0,0,0\nTOTAL,152,154,0,0,0,0,0,0,0,0,0,0,0,0\n")


def row(day, sym, expiry, strike, right, close, oi):
    return {"day": day, "instrument": "FUTIDX" if right == "XX" else "OPTIDX", "symbol": sym, "expiry": expiry,
            "strike": strike, "right": right, "open": close, "high": close, "low": close, "close": close, "settle": close,
            "contracts": 10, "oi": oi, "chg_oi": 0, "underlying_price": "", "lot": 75, "source": "nse"}


def day_rows(day, fut_px, fut_oi, ce, pe):
    """ce/pe: {strike: (close, oi)}."""
    r = [row(day, "NIFTY", "2026-12-29", 0, "XX", fut_px, fut_oi)]
    r += [row(day, "NIFTY", "2026-12-22", k, "CE", p, o) for k, (p, o) in ce.items()]
    r += [row(day, "NIFTY", "2026-12-22", k, "PE", p, o) for k, (p, o) in pe.items()]
    return pd.DataFrame(r)


class Positioning(unittest.TestCase):
    def test_build_up(self):
        self.assertEqual(pz.build_up(1, 1), pz.LONG_BUILD)
        self.assertEqual(pz.build_up(-1, 1), pz.SHORT_BUILD)
        self.assertEqual(pz.build_up(1, -1), pz.SHORT_COVER)
        self.assertEqual(pz.build_up(-1, -1), pz.LONG_UNWIND)
        self.assertEqual(pz.build_up(float("nan"), 1), pz.FLAT)
        self.assertEqual([pz.build_sign(k) for k in (pz.LONG_BUILD, pz.SHORT_BUILD, pz.SHORT_COVER)], [1, -1, 0])

    def test_chain_stats(self):
        d = day_rows("2026-12-16", 100, 1000, {100: (5, 300), 110: (2, 900)}, {90: (1, 800), 100: (6, 400)})
        ch = pz.chain(d, "2026-12-22")
        self.assertAlmostEqual(pz.pcr(ch), 1200 / 1200)
        self.assertEqual(pz.walls(ch), (90.0, 110.0))
        # payout at 100: calls 0, puts 0 -> max pain 100
        self.assertEqual(pz.max_pain(ch), 100.0)
        self.assertEqual(pz.near_expiry(d, "2026-12-16"), "2026-12-22")
        self.assertIsNone(pz.near_expiry(d, "2026-12-22"))

    def test_participant(self):
        p = pz.participant_view(pz.participant(PART.format(fs=90).encode()))
        self.assertEqual(p["FII"]["fut_net"], -50)
        self.assertAlmostEqual(p["FII"]["fut_ratio"], 40 / 130)
        self.assertEqual(p["Client"]["opt_net"], 10 - 30 - 20 + 40)
        with self.assertRaises(ValueError):
            pz.participant(b"Client Type,Future Index Long\nClient,1\n")

    def test_trapped_writers_and_futures(self):
        b = pz.TrappedBook()
        b.update(day_rows("2026-12-15", 100, 1000, {100: (5, 100)}, {100: (5, 100)}))
        # day 2: call doubles in price with 100 more written at 10; put falls
        b.update(day_rows("2026-12-16", 104, 1400, {100: (10, 200)}, {100: (2, 100)}))
        o = b.options("NIFTY", "2026-12-22")
        # writers' average = (100*5 + 100*10)/200 = 7.5; last 10 -> 2.5 * 200 under water
        self.assertAlmostEqual(o["ce_rs"], 500.0)
        self.assertEqual(o["pe_rs"], 0.0)
        f = b.futures("NIFTY")
        # first day: 500 long + 500 short at 100; day 2 up with +400 -> longs at 104
        self.assertAlmostEqual(f["short_rs"], 500 * 4)
        self.assertEqual(f["long_rs"], 0.0)
        # day 3 down to 101 with OI falling 300: long unwinding out of longs
        b.update(day_rows("2026-12-17", 101, 1100, {100: (8, 200)}, {100: (3, 100)}))
        f = b.futures("NIFTY")
        self.assertAlmostEqual(f["long_avg"], (500 * 100 + 400 * 104 - 300 * ((500 * 100 + 400 * 104) / 900)) / 600)
        self.assertGreater(f["long_rs"], 0)

    def test_snapshot_and_signals(self):
        prev = day_rows("2026-12-15", 100, 1000, {100: (5, 100), 105: (2, 100)}, {95: (1, 100), 100: (5, 100)})
        today = day_rows("2026-12-16", 98, 1200, {100: (3, 300), 105: (1, 500)}, {95: (2, 100), 100: (7, 100)})
        b = pz.TrappedBook()
        b.update(prev)
        b.update(today)
        s = pz.snapshot("2026-12-16", "NIFTY", today, prev, b, 98.0)
        self.assertEqual(s["future"]["build"], pz.SHORT_BUILD)
        self.assertLess(s["pcr"], s["pcr_prev"])
        sg = pz.signals(s, None)
        self.assertEqual(sg["F1"], -1.0)
        self.assertEqual(sg["O1"], -1.0)
        self.assertEqual({r["strike"] for r in s["strikes"]}, {95.0, 100.0})
        self.assertEqual(next(r for r in s["strikes"] if r["strike"] == 100.0)["build_ce"], pz.SHORT_BUILD)


class Inferred(unittest.TestCase):
    def test_intraday_hedged_pairs_z(self):
        oi_prev = pz.participant(PART.format(fs=90).encode())
        oi = pz.participant(PART.format(fs=100).encode())
        vol = pz.participant(PART.format(fs=60).encode())       # traded contracts, same layout
        # FII futures: short OI +10, traded 40 + 60 = 100 -> 90 % did not change OI
        self.assertAlmostEqual(pz.intraday_share(oi, oi_prev, vol, ("FII",), "fut"), 0.9)
        self.assertAlmostEqual(pz.churn(oi, vol, ("Client",)), 1.0)
        v = pz.participant_view(oi)
        self.assertEqual(pz.hedged_share(v["FII"]), 0.0)          # short futures, net short options: same side
        self.assertAlmostEqual(pz.hedged_share({"fut_net": 100, "opt_net": -40}), 0.4)   # long futures + long puts
        sc = pd.DataFrame({"doi_ce": [100, 0, -50], "doi_pe": [60, 40, 10]})
        self.assertAlmostEqual(pz.straddle_pair_share(sc), 2 * (60 + 0 + 0) / (100 + 60 + 40 + 10))
        self.assertTrue(math.isnan(pz.zscore([1.0] * 10, 5.0)))
        h = [float(i % 5) for i in range(60)]
        self.assertGreater(pz.zscore(h, 10.0), 2)


class MissingIsNotZero(unittest.TestCase):
    def test_strike_new_to_a_partial_window_is_not_build_up(self):
        prev = pz.chain(day_rows("2026-12-15", 100, 1000, {100: (5, 100)}, {100: (5, 100)}), "2026-12-22")
        today = pz.chain(day_rows("2026-12-16", 101, 1000, {100: (6, 120), 150: (2, 5000)}, {100: (4, 90)}), "2026-12-22")
        sc = pz.strike_changes(today, prev)
        self.assertTrue(math.isnan(sc.loc[150, "doi_ce"]))          # came into view: unknown, not +5000
        self.assertEqual(sc.loc[150, "build_ce"], pz.FLAT)
        self.assertEqual(sc.loc[100, "doi_ce"], 20)
        self.assertEqual(sc.loc[100, "build_ce"], pz.LONG_BUILD)
        full = pz.strike_changes(today, prev, new_is_zero=True)      # NSE full chain: not listed = 0 OI
        self.assertEqual(full.loc[150, "doi_ce"], 5000)

    def test_option_classes_point_the_right_way(self):
        self.assertEqual(pz.market_direction(pz.LONG_BUILD, "XX"), 1)
        self.assertEqual(pz.market_direction(pz.LONG_BUILD, "CE"), 1)
        self.assertEqual(pz.market_direction(pz.LONG_BUILD, "PE"), -1)      # puts bought: bearish
        self.assertEqual(pz.market_direction(pz.SHORT_BUILD, "PE"), 1)      # puts written: bullish
        self.assertEqual(pz.market_direction(pz.SHORT_COVER, "CE"), 1)
        self.assertEqual(pz.market_direction(pz.LONG_UNWIND, "PE"), 1)
        self.assertEqual(pz.market_direction(pz.FLAT, "PE"), 0)


class NseEod(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["ALTAIR_OI_CACHE"] = str(Path(self.tmp.name) / "nse_oi")
        for mod in ("fetch_nse", "nse_eod"):
            sys.modules.pop(mod, None)
        import nse_eod
        self.eod = nse_eod

    def tearDown(self):
        os.environ.pop("ALTAIR_OI_CACHE", None)
        for mod in ("fetch_nse", "nse_eod"):
            sys.modules.pop(mod, None)
        self.tmp.cleanup()

    def test_weekdays_and_cached_rows(self):
        import datetime as dt
        days = self.eod.weekdays_back(dt.date(2026, 12, 21), 3)          # Monday
        self.assertEqual(days, [dt.date(2026, 12, 17), dt.date(2026, 12, 18), dt.date(2026, 12, 21)])
        self.assertIsNone(self.eod.nse_rows(dt.date(2026, 12, 18)))
        f = self.eod.CACHE / "fo" / "2026" / "2026-12-18.csv.gz"
        f.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(f, "wt") as g:
            day_rows("2026-12-18", 100, 1000, {100: (5, 100)}, {100: (5, 100)})[COLS].to_csv(g, index=False)
        rows = self.eod.nse_rows(dt.date(2026, 12, 18))
        self.assertEqual(len(rows), 3)
        self.assertTrue(all(isinstance(x, str) for x in rows.expiry))       # expiry compared as text downstream

    def test_fetch_skips_today_before_nse_publishes_and_never_marks_it_missing(self):
        import datetime as dt
        from unittest import mock
        asked = []

        def fake(d, missing):
            asked.append(d)
            if d == dt.date(2026, 12, 18):
                missing.add(d.isoformat())                                # a holiday answers 404
        self.eod.WARMUP = 3
        day = dt.date(2026, 12, 21)
        with mock.patch.object(self.eod.fetch_nse, "fetch_day", side_effect=fake):
            r = self.eod.fetch(day, now=dt.datetime(2026, 12, 21, 15, 47, tzinfo=self.eod.ist_now().tzinfo))
            self.assertTrue(r["skipped_today"])
            self.assertEqual(asked, [dt.date(2026, 12, 17), dt.date(2026, 12, 18)])
            asked.clear()
            r = self.eod.fetch(day, now=dt.datetime(2026, 12, 21, 20, 0, tzinfo=self.eod.ist_now().tzinfo))
            self.assertFalse(r["skipped_today"])
            self.assertIn(day, asked)
        missing = (self.eod.CACHE / "missing.txt").read_text().split()
        self.assertEqual(missing, ["2026-12-18"])


if __name__ == "__main__":
    unittest.main()
