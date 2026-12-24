"""Tests for research/oi/live.py, research/oi/study_live.py, research/oi/study_hit80.py and
ops/linux/oi_live.py on hand-made minutes."""
from __future__ import annotations

import csv
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "research" / "oi"))

import pandas as pd  # noqa: E402

import live  # noqa: E402
import study_live  # noqa: E402

try:
    import numpy as np  # noqa: E402
    import study_hit80  # noqa: E402  (needs scipy)
except ImportError:                       # pragma: no cover
    study_hit80 = None

DAY = dt.date(2026, 12, 21)
EXP = "2026-12-22"


def stamp(hh: int, mm: int, day: dt.date = DAY) -> str:
    return f"{day.isoformat()}T{hh:02d}:{mm:02d}:00+05:30"


class Tape:
    """Minute bars (bar START times), chain IV rows (END of the minute) and the volume bought at the ask and sold
    into the bid (START), as altair_store decode writes."""

    def __init__(self):
        self.bars, self.chain, self.flow = [], [], []

    def bar(self, hh, mm, sym, kind, und, strike, close, oi, vol=100.0, expiry=EXP, day=DAY, op=None):
        self.bars.append({"time": stamp(hh, mm, day), "fyers": sym, "kind": kind, "underlying": und, "expiry": expiry,
                          "strike": strike, "open": close if op is None else op, "high": close, "low": close, "close": close,
                          "volume": vol, "oi": oi, "trades": 1, "source": "fyers_tape"})

    def iv(self, hh, mm, sym, price, iv, delta, day=DAY):
        end = dt.datetime.combine(day, dt.time(hh, mm)) + dt.timedelta(minutes=1)
        self.chain.append({"time": end.strftime("%Y-%m-%dT%H:%M:00+05:30"), "fyers": sym, "underlying": "NIFTY", "expiry": EXP,
                           "strike": 0, "right": "", "price": price, "price_from": "mid", "forward": 0, "iv": iv, "delta": delta,
                           "vega_1pt": 1, "oi": 0, "source": "fyers_tape"})

    def index(self, hh, mm, px, op=None):
        self.bar(hh, mm, "NSE:NIFTY50-INDEX", "index", "", "", px, "", vol="", expiry="", op=op)

    def trades(self, hh, mm, sym, bought, sold):
        self.flow.append({"time": stamp(hh, mm), "fyers": sym, "buy_vol": bought, "sell_vol": sold, "unclassified_vol": 0})

    def day(self, book=None) -> live.LiveDay:
        m = live.load_minutes(pd.DataFrame(self.bars), pd.DataFrame(self.chain) if self.chain else None, DAY,
                              pd.DataFrame(self.flow) if self.flow else None)
        return live.LiveDay(DAY, book).run(m)


def opt(k: int, right: str) -> str:
    return f"NSE:NIFTY26D22{k}{right}"


class Books(unittest.TestCase):
    def test_add_take(self):
        b = live.Book()
        b.add(100, 10.0)
        b.add(100, 20.0)
        self.assertAlmostEqual(b.avg, 15.0)
        self.assertEqual(b.take(150), 150)
        self.assertEqual(b.units, 50)
        self.assertAlmostEqual(b.avg, 15.0)
        self.assertEqual(b.take(80), 50)
        self.assertEqual((b.units, b.avg), (0.0, 0.0))

    def test_strike_step(self):
        self.assertEqual(live.strike_step([25500, 25550, 25600, 25600]), 50)


class Classify(unittest.TestCase):
    def tape(self, iv_path, oi_path, px_path, trades=()):
        t = Tape()
        s = opt(25600, "CE")
        t.bar(15, 29, s, "call", "NIFTY", 25600, 100.0, 1000, day=dt.date(2026, 12, 18))   # yesterday's last print
        t.iv(15, 29, s, 100.0, 0.15, 0.5, day=dt.date(2026, 12, 18))
        for i, (v, o, p) in enumerate(zip(iv_path, oi_path, px_path)):
            t.bar(9, 15 + i, s, "call", "NIFTY", 25600, p, o)
            t.iv(9, 15 + i, s, p, v, 0.5)
            t.index(9, 15 + i, 25600.0)
        for i, (bought, sold) in enumerate(trades):
            t.trades(9, 15 + i, s, bought, sold)
        return t.day().c[s]

    def test_baseline_from_snapshot(self):
        c = self.tape([0.15], [1000], [100.0])
        self.assertEqual((c.prev_oi, c.prev_close), (1000, 100.0))
        self.assertEqual(c.before.units, 1000)

    def test_iv_down_new_oi_is_writers(self):
        c = self.tape([0.14, 0.13], [1200, 1500], [101.0, 102.0])   # price up, IV down: writers
        self.assertEqual(c.w.units, 500)
        self.assertEqual(c.b.units, 0)

    def test_iv_up_new_oi_is_buyers_and_covering_takes_writers(self):
        c = self.tape([0.14, 0.16, 0.17], [1300, 1500, 1350], [99.0, 98.0, 97.0])
        self.assertEqual(c.b.units, 200)          # minute 2: IV up, +200 bought
        self.assertEqual(c.w.units, 150)          # minute 1: IV down, +300 written; minute 3: IV up, -150 covered
        c2 = self.tape([0.14, 0.15], [1300, 1100], [99.0, 99.5])  # minute 2: IV up, -200: writers cover first
        self.assertEqual(c2.w.units, 100)
        self.assertEqual(c2.before.units, 1000)

    def test_iv_unknown_falls_back_to_price(self):
        c = self.tape([float("nan"), float("nan")], [1200, 1300], [101.0, 100.0])
        self.assertEqual(c.b.units, 200)          # price up: buyers
        self.assertEqual(c.w.units, 100)          # price down: writers

    def test_trades_share_the_oi_whatever_iv_does(self):
        c = self.tape([0.14, 0.13], [1300, 1210], [100.0, 90.0], [(100, 200), (60, 30)])   # IV down in both minutes
        self.assertAlmostEqual(c.w.units, 200 - 60)          # +300, a third of it bought; then -90, two thirds bought back
        self.assertAlmostEqual(c.b.units, 100 - 30)
        self.assertAlmostEqual(c.w.realized, 60 * 10.0)      # covered 10 lower
        self.assertAlmostEqual(c.b.realized, -30 * 10.0)
        self.assertEqual(c.before.units, 1000)

    def test_a_futures_shorts_are_what_was_sold(self):
        t, s = Tape(), "NSE:NIFTY26DECFUT"
        for i, oi in enumerate((1000, 1200)):
            t.bar(9, 15 + i, s, "future", "NIFTY", "", 25600.0 + i, oi)           # price up
            t.trades(9, 15 + i, s, 50, 150)
        c = t.day().c[s]
        self.assertAlmostEqual(c.w.units, 150)
        self.assertAlmostEqual(c.b.units, 50)

    def test_trades_wait_for_the_next_oi_update(self):
        c = self.tape([0.14, 0.13, 0.12], [1000, 1400, 1500], [100.0] * 3, [(300, 0), (0, 100), (0, 50)])
        self.assertAlmostEqual(c.b.units, 300)               # minute 1 left the OI alone: its 300 bought count in minute 2
        self.assertAlmostEqual(c.w.units, 100 + 100)         # and only once: minute 3 has its own trades alone


class MissingSides(unittest.TestCase):
    def test_pcr_counts_only_strikes_with_both_sides(self):
        """A strike whose put is not subscribed must not count as zero put OI."""
        t = Tape()
        for i in range(2):
            t.bar(9, 15 + i, opt(25600, "CE"), "call", "NIFTY", 25600, 100.0, 1000)
            t.bar(9, 15 + i, opt(25600, "PE"), "put", "NIFTY", 25600, 90.0, 1500)
            t.bar(9, 15 + i, opt(25700, "CE"), "call", "NIFTY", 25700, 60.0, 9000)     # no 25700 PE in the window
            t.index(9, 15 + i, 25610.0)
        v = t.day().view("NIFTY")
        self.assertAlmostEqual(v["pcr"], 1.5)
        self.assertEqual(v["pcr_strikes"], 1)
        self.assertEqual(v["call_wall"], 25700)          # a wall is a strike that is there

    def test_no_oi_at_all_is_unknown_not_zero(self):
        t = Tape()
        s = opt(25600, "CE")
        t.bar(9, 15, s, "call", "NIFTY", 25600, 100.0, "")
        t.bar(9, 16, s, "call", "NIFTY", 25600, 101.0, 800)
        t.index(9, 15, 25600.0)
        t.index(9, 16, 25600.0)
        d = t.day()
        c = d.c[s]
        self.assertTrue(np.isnan(c.prev_oi))
        self.assertEqual(c.oi, 800)
        row = next(r for r in d.view("NIFTY")["strikes"] if r["strike"] == 25600)
        self.assertTrue(row["doi_ce"] is None or np.isnan(row["doi_ce"]))    # not +800 of "build-up"


class Fresh(unittest.TestCase):
    def test_split(self):
        self.assertEqual(live.fresh_squared(1000, 200), (600.0, 400.0))
        self.assertEqual(live.fresh_squared(100, 300), (300.0, 0.0))        # a late OI update: all fresh
        self.assertEqual(live.fresh_squared(100, -300), (0.0, 300.0))
        self.assertEqual(live.fresh_squared(float("nan"), 50), (50.0, 0.0))

    def test_books_follow_the_net_change_and_book_what_they_close(self):
        t = Tape()
        s = opt(25600, "CE")
        y = dt.date(2026, 12, 18)
        t.bar(15, 29, s, "call", "NIFTY", 25600, 100.0, 1000, day=y)
        t.iv(15, 29, s, 100.0, 0.15, 0.5, day=y)
        # 09:15 IV down: +300 written at 101 on 1,000 traded; 09:16 IV up: 200 covered at 99 on 600 traded
        for i, (iv, oi, px, vol) in enumerate([(0.14, 1300, 101.0, 1000.0), (0.16, 1100, 99.0, 600.0)]):
            t.bar(9, 15 + i, s, "call", "NIFTY", 25600, px, oi, vol=vol)
            t.iv(9, 15 + i, s, px, iv, 0.5)
            t.index(9, 15 + i, 25600.0)
        d = t.day()
        c = d.c[s]
        self.assertEqual((c.w.units, c.w.closed, c.before.units), (100, 200, 1000))
        self.assertAlmostEqual(c.w.realized, 200 * (101.0 - 99.0))         # writers bought back cheaper
        self.assertEqual((c.fresh, c.squared), (850.0, 750.0))             # 650/350 then 200/400
        v = d.view("NIFTY")
        self.assertEqual((v["flows"]["calls"]["fresh"], v["flows"]["calls"]["squared"]), (850.0, 750.0))
        self.assertAlmostEqual(v["flows"]["calls"]["net"], 100 / 1600)
        g = next(x for x in v["groups"] if x["name"] == "Call writers today")
        self.assertEqual((g["units"], g["closed"]), (100, 200))
        self.assertAlmostEqual(g["realized"], 400.0)
        k = next(x for x in v["strikes"] if x["strike"] == 25600)
        self.assertEqual((k["fresh_ce"], k["squared_ce"]), (850.0, 750.0))


class Views(unittest.TestCase):
    def straddle_tape(self) -> Tape:
        """Spot 25600 for 15 minutes (sellers write the 25600 straddle), then 25650 (they roll to 25650)."""
        t = Tape()
        y = dt.date(2026, 12, 18)
        for k in (25550, 25600, 25650, 25700):
            for r in ("CE", "PE"):
                t.bar(15, 29, opt(k, r), "call" if r == "CE" else "put", "NIFTY", k, 100.0, 10_000, day=y)
                t.iv(15, 29, opt(k, r), 100.0, 0.15, 0.5 if r == "CE" else -0.5, day=y)
        t.bar(15, 29, "NSE:NIFTY26DECFUT", "future", "NIFTY", "", 25600.0, 50_000, expiry="2026-12-29", day=y)
        for i in range(30):
            mm, hh = (15 + i) % 60, 9 + (15 + i) // 60
            spot = 25600.0 if i < 15 else 25650.0
            t.index(hh, mm, spot)
            for k in (25550, 25600, 25650, 25700):
                for r in ("CE", "PE"):
                    oi = 10_000
                    if k == 25600:
                        oi += 100 * min(i + 1, 15) - (100 * (i - 14) if i >= 15 else 0)
                    if k == 25650 and i >= 15:
                        oi += 100 * (i - 14)
                    iv = 0.15 - 0.001 * (i + 1)          # IV falls all morning: sellers
                    px = 100.0 - 0.5 * (i + 1)
                    t.bar(hh, mm, opt(k, r), "call" if r == "CE" else "put", "NIFTY", k, px, oi)
                    t.iv(hh, mm, opt(k, r), px, iv, 0.5 if r == "CE" else -0.5)
            t.bar(hh, mm, "NSE:NIFTY26DECFUT", "future", "NIFTY", "", 25600.0 + i, 50_000 + 100 * i, expiry="2026-12-29")
        return t

    def test_straddle_centre_and_roll(self):
        v = self.straddle_tape().day().view("NIFTY")
        self.assertEqual(v["straddle"]["centre_first"], 25600)
        self.assertEqual(v["straddle"]["centre"], 25650)
        self.assertTrue(any(r["from"] == 25600 and r["to"] == 25650 for r in v["straddle"]["rolls"]))

    def test_writers_mtm_and_futures_longs(self):
        v = self.straddle_tape().day().view("NIFTY")
        g = {x["name"]: x for x in v["groups"]}
        self.assertGreater(g["Call writers today"]["units"], 0)
        self.assertGreater(g["Call writers today"]["mtm"], 0)        # premium fell: writers in profit
        self.assertEqual(g["Futures longs today"]["units"], 2900)    # OI up on up minutes
        self.assertGreater(g["Futures longs today"]["mtm"], 0)
        self.assertEqual(g["Futures shorts today"]["units"], 0)
        self.assertEqual(v["future"]["build"], "long build-up")
        self.assertNotIn("Futures longs today", v["trapped"])
        self.assertEqual(v["atm"], 25650)
        self.assertEqual(len(v["strikes"]), 4)
        self.assertIsNotNone(v["intraday"]["options_day"])

    def test_tick_fields_move_mtm_like_a_reprice(self):
        """The tab moves each group's MTM and "now" between passes with d = {symbol: [MTM per rupee,
        weight in now]}: a re-marked view must agree with old + d x price change, for every group."""
        d = self.straddle_tape().day()
        v0 = d.view("NIFTY")
        self.assertEqual(v0["spot_fyers"], "NSE:NIFTY50-INDEX")
        self.assertEqual(v0["strikes"][1]["sym_ce"], opt(25600, "CE"))
        self.assertEqual(v0["strikes"][1]["sym_pe"], opt(25600, "PE"))
        self.assertEqual(v0["future"]["fyers"], "NSE:NIFTY26DECFUT")
        self.assertAlmostEqual(v0["px"][opt(25600, "CE")], 85.0)
        self.assertIn("NSE:NIFTY26DECFUT", v0["px"])
        bump = {}
        for i, (sym, c) in enumerate(sorted(d.c.items())):
            bump[sym] = 0.5 + 0.25 * i
            c.last += bump[sym]
        v1 = d.view("NIFTY")
        seen = 0
        for g0, g1 in zip(v0["groups"], v1["groups"]):
            self.assertEqual(g0["name"], g1["name"])
            if not g0["units"]:
                self.assertEqual(g0["d"], {})
                continue
            seen += 1
            dm = sum(k * bump[s] for s, (k, _) in g0["d"].items())
            dn = sum(w * bump[s] for s, (_, w) in g0["d"].items())
            self.assertAlmostEqual(g1["mtm"], g0["mtm"] + dm, places=6, msg=g0["name"])
            self.assertAlmostEqual(g1["now"], g0["now"] + dn, places=6, msg=g0["name"])
        self.assertGreaterEqual(seen, 4)   # writers and futures longs, today's and before

    def test_forecast_rule(self):
        d = self.straddle_tape().day()
        f = live.forecast(d, "NIFTY", pd.Timestamp("2026-12-21 09:45"))
        self.assertEqual(f["F"], 1)               # futures price and OI up: long build-up
        self.assertEqual(f["W"], 0)               # calls and puts added alike
        self.assertEqual(f["D"], 1)
        early = live.forecast(d, "NIFTY", pd.Timestamp("2026-12-21 09:30"))
        self.assertIsNone(early["D"])             # less than 30 minutes of session


class Study(unittest.TestCase):
    def test_binomial_and_holm(self):
        self.assertAlmostEqual(study_live.binom_p(2, 2), 0.25)
        self.assertAlmostEqual(study_live.binom_p(0, 3), 1.0)
        self.assertEqual(study_live.holm([0.01, 0.04]), [0.02, 0.04])

    def test_score(self):
        f = pd.DataFrame({"day": ["2026-11-04", "2026-12-07", "2026-12-08"], "symbol": "NIFTY", "D": [1, -1, 0],
                          "F": [1, 1, 1], "W": [0, 0, 0], "momentum": [1, 1, 1], "move": [5.0, -3.0, 2.0]})
        r = study_live.score(f, "D", "NIFTY")
        self.assertEqual((r["n"], r["hits"], r["nov_hit"], r["dec_hit"]), (2, 2, 1.0, 1.0))
        up = study_live.score(f, "always up", "NIFTY")
        self.assertEqual((up["n"], up["hits"]), (3, 2))


class Runner(unittest.TestCase):
    def test_log_forecasts_once_then_scores(self):
        import oi_live
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(oi_live, "OUT", Path(tmp)), mock.patch.object(oi_live, "FORECASTS", Path(tmp) / "f.csv"):
                row = {"day": "2026-12-21", "symbol": "NIFTY", "t": "09:45", "F": 1, "W": 1, "D": 1, "spot": 100.0,
                       "spot_after": float("nan"), "move": float("nan")}
                oi_live.log_forecasts([row], "2026-12-21T09:45:05+05:30")
                later = dict(row, D=-1, spot_after=110.0, move=10.0)      # a recompute never changes the logged call
                rows = oi_live.log_forecasts([later], "2026-12-21T10:15:05+05:30")
                self.assertEqual(len(rows), 1)
                self.assertEqual((rows[0]["D"], rows[0]["made"], rows[0]["hit"]), ("1", "2026-12-21T09:45:05+05:30", "1"))
                rec = oi_live.record(rows, "NIFTY", "2026-12-21")
                self.assertEqual(rec["today"], {"n": 1, "hits": 1})
                with open(Path(tmp) / "f.csv", newline="") as h:
                    self.assertEqual(len(list(csv.DictReader(h))), 1)

    def test_a_market_holiday_keeps_the_last_session(self):
        import oi_live
        with mock.patch.object(oi_live, "decode") as decode, mock.patch.object(oi_live, "nse_book") as book:
            self.assertEqual(oi_live.main(["--go", "--day", "2026-12-25"]), 0)     # Christmas, config/nse_holidays.csv
            decode.assert_not_called()
            book.assert_not_called()

    def test_replay_leaves_live_files_alone(self):
        import oi_live
        t = Views().straddle_tape()
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp)
            pd.DataFrame(t.bars).to_csv(tp / "bars.csv", index=False)
            pd.DataFrame(t.chain).to_csv(tp / "chain.csv", index=False)
            with mock.patch.object(oi_live, "OUT", tp / "out"), mock.patch.object(oi_live, "FORECASTS", tp / "out" / "f.csv"), \
                    mock.patch.object(oi_live, "LIVE_JSON", tp / "live.json"):
                out = oi_live.one_pass(DAY, None, tp / "bars.csv", tp / "chain.csv", True)
                self.assertFalse((tp / "live.json").exists())
                self.assertFalse((tp / "out" / "f.csv").exists())
                saved = json.loads((tp / "out" / "replay" / f"{DAY}.json").read_text())
                self.assertEqual(saved["indices"][0]["symbol"], "NIFTY")
                self.assertIsNone(saved["as_of"])     # a replay has no live feed to follow
                self.assertEqual(out["indices"][0]["forecast"]["live"]["today"]["n"], 0)
                eng = saved["indices"][0]["engine"]             # the unified engine rides along
                self.assertEqual(eng["as_of"], out["indices"][0]["engine"]["as_of"])
                self.assertIn("parts", eng["score"])
                self.assertIsNone(eng["integrity"]["feed_age_min"])   # no wall clock in a replay
                json.dumps(out)      # plain JSON: no numpy values left
                self.assertGreater(self.units(out, "Call writers today"), 0)
                for r in t.bars:     # the decoder's flow_1m.csv next to the bars: every trade at the ask
                    if r["kind"] == "call":
                        t.flow.append({"time": r["time"], "fyers": r["fyers"], "buy_vol": 100, "sell_vol": 0, "unclassified_vol": 0})
                pd.DataFrame(t.flow).to_csv(tp / "flow_1m.csv", index=False)
                out = oi_live.one_pass(DAY, None, tp / "bars.csv", tp / "chain.csv", False)
                self.assertEqual(self.units(out, "Call writers today"), 0)
                self.assertGreater(self.units(out, "Call buyers today"), 0)

    @staticmethod
    def units(out: dict, name: str) -> float:
        return next(g["units"] for g in out["indices"][0]["groups"] if g["name"] == name)


@unittest.skipIf(study_hit80 is None, "needs scipy")
class Hit80(unittest.TestCase):
    def test_way_round_is_picked_on_the_first_half_only(self):
        call = np.array([1, 1, 1, 1, 1, 1], float)
        y = np.array([-1, -1, -1, 1, 1, 1], float)          # fading wins the first half, following the second
        half = np.array([0, 0, 0, 1, 1, 1])
        e = study_hit80.evaluate(call, y, half, 0.5, move=np.array([-2, -2, -2, 3, 3, 3], float))
        self.assertEqual(e["way"], -1)
        self.assertEqual((e["n_dev"], e["hit_dev"]), (3, 1.0))
        self.assertEqual((e["n_hold"], e["hit_hold"]), (3, 0.0))
        self.assertAlmostEqual(e["gain_hold"], -3.0)

    def test_null_is_the_second_half_drift_when_above_half(self):
        call = np.array([1, 1, 1, 1], float)
        y = np.array([1, 1, 1, 1], float)
        e = study_hit80.evaluate(call, y, np.array([0, 0, 1, 1]), base_up=0.7)
        self.assertAlmostEqual(e["null"], 0.7)
        self.assertAlmostEqual(e["p"], 0.49)                 # 0.7 ** 2

    def test_overlapping_days_are_dropped(self):
        keep = study_hit80.declutter(np.arange(7), np.ones(7, bool), 3)
        self.assertEqual(list(np.flatnonzero(keep)), [0, 3, 6])

    def test_holm_and_luck(self):
        self.assertEqual(list(np.round(study_hit80.holm([0.01, 0.04, 0.03]), 6)), [0.03, 0.06, 0.06])
        self.assertAlmostEqual(study_hit80.luck80(20), 2 * 0.0059089661, places=6)

    def test_volume_checked_calls(self):
        nan = float("nan")
        r = {"MOM": np.array([5, 5, -5, -5, 5.0]), "FOI": np.array([100, 100, 100, -100, -100.0]),
             "NFUT": np.array([0.5, 0.01, 0.5, -0.5, -0.01]), "NPC": np.array([0.2, -0.2, 0.05, nan, 0.0]),
             "NC": np.array([0.1, 0.1, -0.1, -0.2, 0.1]), "NP": np.array([0.3, -0.1, -0.05, -0.1, 0.2])}
        c = study_hit80.fresh_calls({}, r, {"NFUT": 0.3, "NFUT_LO": 0.02, "NPC": 0.1})
        self.assertEqual(list(c["VLB"]), [1, 0, 0, 0, 0])                  # minute 2's build-up is turnover (N 0.01)
        self.assertEqual(list(c["VSB"]), [0, 0, 1, 0, 0])
        self.assertEqual(list(c["VLU"]), [0, 0, 0, 1, 0])
        self.assertEqual(list(c["VCHURN"]), [0, 1, 0, 0, 1])
        self.assertEqual(list(c["STRONG_FRESH_PC"][:3]), [1, -1, 0])
        self.assertEqual(list(c["BUILDING"]), [1, 0, 0, 0, 1])
        self.assertEqual(list(c["SQUARING"]), [0, 0, 1, 1, 0])
        self.assertEqual(list(c["D_V"][:3]), [1, -1, 0])

    def test_build_up_and_momentum_calls(self):
        n = study_hit80.SESSION
        k = np.array([25600.0, 25650.0])
        a = {"start": 0, "fut": 25600 + np.arange(n, dtype=float), "idx": 25590 + np.arange(n, dtype=float),
             "foi": 1000 + 10 * np.arange(n, dtype=float), "fvol": np.ones(n), "vix": np.full(n, 12.0),
             "pcr": np.ones(n), "ivatm": np.full(n, 0.1), "skew": np.zeros(n), "strikes": k, "step": 50.0,
             "atm": np.zeros(n, int), "oic": np.full((n, 2), 100.0), "oip": np.full((n, 2), 100.0)}
        a["oip"][:, 0] += np.arange(n)                       # put OI building at the ATM
        r = study_hit80.raw(a, 15)
        self.assertTrue(np.isnan(r["MOM"][14]))
        self.assertEqual(r["MOM"][15], 15.0)
        self.assertEqual(r["W"][20], 15.0)
        c = study_hit80.calls(a, r, {"MOM": 99, "W": 1, "PCR": 1, "IV": 1, "VIX": 1, "BASIS": 1, "VOL": 15})
        self.assertEqual((c["LB"][20], c["SB"][20], c["D"][20], c["AGREE"][20]), (1.0, 0.0, 1.0, 1.0))
        self.assertEqual((c["STRONG_MOM"][20], c["STRONG_W"][20], c["VOLSURGE"][20]), (0.0, 1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
