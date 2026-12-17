"""Tests for research/oi/positioning.py and ops/linux/oi_monitor.py on hand-made chains."""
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


class Monitor(unittest.TestCase):
    def test_end_to_end_from_cache(self):
        with tempfile.TemporaryDirectory() as t:
            cache = Path(t) / "nse_oi"
            os.environ["ALTAIR_OI_CACHE"] = str(cache)
            for mod in ("fetch_nse", "oi_monitor"):
                sys.modules.pop(mod, None)
            import oi_monitor as om
            om.OUT = Path(t) / "out"
            om.LIVE = Path(t) / "live"
            days = ["2026-12-15", "2026-12-16"]
            for i, d in enumerate(days):
                f = cache / "fo" / "2026" / f"{d}.csv.gz"
                f.parent.mkdir(parents=True, exist_ok=True)
                df = day_rows(d, 100 - 2 * i, 1000 + 200 * i, {100: (5 - 2 * i, 100 + 200 * i)}, {100: (5 + 2 * i, 100)})
                with gzip.open(f, "wt") as g:
                    df[COLS].to_csv(g, index=False)
                p = cache / "participant" / "2026" / f"fao_participant_oi_{d[8:]}{d[5:7]}{d[:4]}.csv"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(PART.format(fs=90 + 10 * i))
            om.fyers_spot = lambda day, sym: 98.0
            self.assertEqual(om.run(pd.Timestamp("2026-12-16").date(), go=True, fetch=False), 0)
            j = json.loads((om.LIVE / "latest.json").read_text())
            self.assertEqual(j["source"], "nse")
            fii = next(p for p in j["participants"] if p["type"] == "FII")
            self.assertEqual(fii["fut_net_chg"], -10)
            n = j["indices"][0]
            self.assertEqual(n["symbol"], "NIFTY")
            self.assertEqual(n["future"]["build"], pz.SHORT_BUILD)
            self.assertIn("short build-up", n["reading"])
            rows = list(csv.DictReader(io.StringIO((om.OUT / "findings.csv").read_text())))
            self.assertEqual([(r["day"], r["symbol"], r["source"]) for r in rows], [("2026-12-16", "NIFTY", "nse")])
            # a second run of the same day replaces its row
            self.assertEqual(om.run(pd.Timestamp("2026-12-16").date(), go=True, fetch=False), 0)
            self.assertEqual(len(list(csv.DictReader(io.StringIO((om.OUT / "findings.csv").read_text())))), 1)
            self.assertFalse(any(isinstance(v, float) and math.isnan(v) for v in n.values()))


if __name__ == "__main__":
    unittest.main()
