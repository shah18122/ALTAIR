"""Tests for research/oi/trades.py, research/oi/trade_idea.py, the trade idea in ops/linux/oi_live.py and the
first-minute measures of research/oi/study_trades_left.py and study_trades_first.py, on a hand-made NSE file,
hand-made minutes and hand-made quotes."""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "research" / "oi"))

try:
    import numpy as np
    import pandas as pd

    import study_trades_first as sf  # needs scipy
    import study_trades_left as sl
    import trade_idea as ti
except ImportError:           # pragma: no cover
    raise unittest.SkipTest("needs pandas, numpy and scipy")
import timeframes as tf  # noqa: E402
import trades as tr  # noqa: E402

DAY, EVE = dt.date(2026, 12, 22), dt.date(2026, 12, 21)      # a Tuesday, NIFTY's weekly expiry
NEXT = "2026-12-29"                                          # the next weekly, and BANKNIFTY's monthly
STRADDLE = {"suggest": True, "structure": "straddle", "stop": "2x", "hold": "1", "rule": "r"}
STRANGLE = STRADDLE | {"structure": "strangle"}


def eod(underlying="NIFTY", mid=25600.0, step=50.0, expiries=(DAY.isoformat(), NEXT), fut=NEXT) -> pd.DataFrame:
    """One session's NSE rows: a chain of 41 strikes per expiry with the closes of a 1.2% straddle, and the future."""
    rows = [dict(instrument="FUTIDX", symbol=underlying, expiry=fut, strike=0, right="XX", close=mid, contracts=9, oi=9)]
    for e in expiries:
        for i in range(-20, 21):
            k = mid + i * step
            tv = 0.006 * mid * math.exp(-abs(i) / 8)
            for right, itm in (("CE", max(mid - k, 0)), ("PE", max(k - mid, 0))):
                rows.append(dict(instrument="OPTIDX", symbol=underlying, expiry=e, strike=k, right=right, close=itm + tv,
                                 contracts=100, oi=1000 + i))
    return pd.DataFrame(rows)


class Minutes:
    """live.load_minutes' frame, by hand: bars at their START."""

    def __init__(self, underlying="NIFTY", expiry=DAY.isoformat()):
        self.u, self.e, self.rows = underlying, expiry, []

    def add(self, sym, kind, strike, hm, o, h=None, lo=None, c=None, vol=10.0, day=DAY):
        c = o if c is None else c
        self.rows.append(dict(fyers=sym, kind=kind, underlying=self.u, expiry="" if kind == "index" else self.e, strike=strike,
                              t=pd.Timestamp(f"{day} {hm}"), open=o, high=max(o, c) if h is None else h,
                              low=min(o, c) if lo is None else lo, close=c, volume=vol))
        return self

    def index(self, hm, o, c=None):
        return self.add(ti.live.INDEX_OF[self.u], "index", np.nan, hm, o, c=c)

    def opt(self, k, right, hm, o, **kw):
        return self.add(f"{self.u}{k:g}{right}", "call" if right == "CE" else "put", float(k), hm, o, **kw)

    def frame(self):
        return pd.DataFrame(self.rows)


def at(hm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{DAY} {hm}")


def idea(m: Minutes, now: str, pick=STRADDLE, fetch=None, rows=None, hol=()):
    return ti.idea(DAY, m.u, m.frame(), eod(m.u) if rows is None else rows, EVE, pick, list(hol), at(now), fetch)


class Rules(unittest.TestCase):
    def test_sell_legs_and_stop(self):
        k = np.arange(25000, 26001, 50.0)
        self.assertEqual(tr.legs("straddle", 25571.0, k, 0.01, {}, {}, math.nan, math.nan, math.nan),
                         [("CE", 25550.0), ("PE", 25550.0)])
        self.assertEqual(tr.legs("strangle", 25571.0, k, 0.01, {}, {}, math.nan, math.nan, math.nan),
                         [("CE", 25850.0), ("PE", 25300.0)])
        self.assertIsNone(tr.legs("strangle", 25571.0, k, math.nan, {}, {}, math.nan, math.nan, math.nan))
        self.assertIsNone(tr.stop_fill(100, 90, 99.9, False))
        self.assertEqual(tr.stop_fill(100, 90, 101, False), 100)
        self.assertEqual(tr.stop_fill(100, 120, 130, False), 120)     # gapped above: that open
        self.assertEqual(tr.stop_fill(100, 120, 130, True), 100)      # its own entry bar

    def test_shipped_picks(self):
        p = ti.picks()["picks"]
        self.assertEqual(set(p), {"NIFTY", "BANKNIFTY"})
        for x in p.values():
            if x["suggest"]:
                self.assertIn(x["structure"], tr.STRUCTURES)
                self.assertEqual(x["rule"], tr.rule_text(x["structure"], x["stop"], x["hold"], x["min_left"]))
                self.assertNotEqual(x["structure"], "ema")            # the EMA did not earn its place
                self.assertIn(x["stop"], tr.STOPS)
                self.assertEqual(x["hold"], "1")                      # idea() is out the same day
                self.assertGreater(x["net_measured"], 0)
                self.assertEqual(x["thin"], x["net_double"] <= 0)


class FirstMinute(unittest.TestCase):
    """study_trades_left.py: the 09:16 price at the index level of the opening prints."""

    def test_put_back_takes_the_index_move_out(self):
        k, sd = 25500.0, 0.012
        for right in ("CE", "PE"):
            seen = sl.b76(25580.0, k, sd, right)                        # the index ran 80 points in the minute
            self.assertAlmostEqual(sl.put_back(seen, 25580.0, 25500.0, k, right), sl.b76(25500.0, k, sd, right), places=6)
        self.assertEqual(sl.put_back(50.0, 25600.0, 25500.0, k, "CE"), 50.0)     # below its intrinsic value: as it is

    def test_forward_by_parity(self):
        px = {(k, r): sl.b76(25520.0, k, 0.012, r) for k in (25450.0, 25500.0, 25550.0) for r in ("CE", "PE")}
        self.assertAlmostEqual(sl.forward(px, 25460.0), 25520.0, places=6)
        self.assertAlmostEqual(sl.forward(px, math.nan), 25520.0, places=6)
        self.assertTrue(math.isnan(sl.forward({(25500.0, "CE"): 100.0}, 25500.0)))

    def test_slips_by_days_left_and_what_a_thin_group_borrows(self):
        row = lambda s, g, i, back, stops=0: {"index": s, "structure": "straddle", "day": f"d{i}", "group": g, "open": 100.0,  # noqa: E731
                                              "put_back": back, "at_0916": 100.0, "stops": stops, "stop_sum": 50.0 * stops,
                                              "late_sum": 55.0 * stops}
        days = pd.DataFrame([row("NIFTY", "0-1", i, 90.0, 1) for i in range(5)] + [row("NIFTY", "2+", i, 104.0) for i in range(6)]
                            + [row("BANKNIFTY", "2+", i, 98.0) for i in range(6)] + [row("BANKNIFTY", "0-1", 0, 50.0)])
        book = pd.DataFrame([{"index": s, "structure": "straddle", "group": "2+", "half_pct": h} for s, h in (("NIFTY", 0.17), ("BANKNIFTY", 0.81))])
        n, b = sl.slips("NIFTY", "straddle", days, book), sl.slips("BANKNIFTY", "straddle", days, book)
        self.assertEqual([round(x, 6) for x in n["cut"]], [0.1, 0.0])          # dearer at 09:16 is not credited
        self.assertEqual([round(x, 6) for x in b["cut"]], [0.1056, 0.0256])    # one near day: NIFTY's, plus its own spread
        self.assertEqual(b["from"], ["NIFTY", "BANKNIFTY"])
        self.assertAlmostEqual(n["stop"][0], 0.1)


class FirstSeconds(unittest.TestCase):
    """study_trades_first.py: what a machine sells into, seconds after the open."""

    @staticmethod
    def quotes(*rows):
        return tuple(np.array(x, float) for x in zip(*rows))

    def test_last_quote_by_then_or_the_first_after(self):
        q = self.quotes((400, 99.0, 101.0, 1), (4900, 95.0, 95.4, 0), (5100, 90.0, 90.4, 1))
        self.assertEqual(sf.quote_at(q, 5, 30), (4900.0, 95.0, 95.4, 0.0))
        late = self.quotes((8000, 91.0, 91.2, 1), (9000, 90.0, 90.2, 1))
        self.assertEqual(sf.quote_at(late, 5, 30)[:2], (8000.0, 91.0))
        self.assertIsNone(sf.quote_at(self.quotes((31000, 91.0, 91.2, 1)), 5, 30))
        self.assertIsNone(sf.quote_at(None, 5, 30))

    def test_sold_at_the_bids_put_back_to_the_opening_level(self):
        k, sd, f0, f1 = 25500.0, 0.012, 25500.0, 25540.0                 # the index ran 40 points before the sale
        fair = {r: sl.b76(f1, k, sd, r) for r in ("CE", "PE")}
        chain = {(k, r): self.quotes((900, p - 0.5, p + 0.5, 1)) for r, p in fair.items()}
        x = sf.sold(chain, [("CE", k), ("PE", k)], 5, f0)
        self.assertAlmostEqual(sf.forward_at(chain, 900), f1, places=6)
        self.assertAlmostEqual(x["bid"], sum(fair.values()) - 1.0, places=6)
        self.assertAlmostEqual(x["back"], sum(sl.b76(f0, k, sd, r) for r in ("CE", "PE")) - 1.0, delta=0.05)
        self.assertTrue(x["lot"])
        self.assertIsNone(sf.sold(chain, [("CE", k), ("PE", k - 50)], 5, f0))

    def test_what_a_rule_is_charged(self):
        old = {"cut": [0.07, 0.01], "plain": [0.04, 0.01], "stop": [0.03, 0.01]}
        row = lambda s, g, i, loss: {"index": s, "structure": "straddle", "sec": 5, "day": f"d{i}", "group": g, "open": 100.0,  # noqa: E731
                                     "back": 100.0 * (1 - loss), "bid": 100.0 * (1 - loss)}
        d = pd.DataFrame([row("NIFTY", "0-1", i, x) for i, x in enumerate((0.00, 0.02, 0.04, 0.06, 0.08))]
                         + [row("NIFTY", "2+", i, -0.01) for i in range(5)] + [row("BANKNIFTY", "0-1", 0, 0.5)])
        n, b = sf.first_slips("NIFTY", "straddle", d, old), sf.first_slips("BANKNIFTY", "straddle", d, old)
        se = float(np.std([0.0, 0.02, 0.04, 0.06, 0.08], ddof=1) / math.sqrt(5))
        self.assertAlmostEqual(n["cut"][0], 0.0375)                      # the mean less the costs' own 0.25%
        self.assertAlmostEqual(n["charged"][0], max(0.075, 0.0375 + se))
        self.assertEqual((n["cut"][1], n["charged"][1]), (0.0, 0.0))     # dearer than the open is not credited
        self.assertEqual((b["from"], b["days"]), (["NIFTY", "NIFTY"], [1, 0]))
        nobody = sf.first_slips("NIFTY", "straddle", d[d.group == "2+"], old)
        self.assertEqual((nobody["from"][0], nobody["cut"][0], nobody["charged"][0]), ("09:16", 0.07, 0.14))


class Evening(unittest.TestCase):
    def test_contract_vol_and_sessions(self):
        e = ti.evening(eod(), EVE, DAY, "NIFTY", [])
        self.assertEqual((e["expiry"], e["sessions"]), (DAY.isoformat(), 1))
        self.assertAlmostEqual(e["mv"], e["iv"] * math.sqrt(1 / 252))
        self.assertAlmostEqual(e["mv"], 0.012 * math.sqrt(math.pi / 2), delta=0.0001)   # straddle = 0.8 F sd
        hol = [np.datetime64("2026-12-25")]
        b = ti.evening(eod("BANKNIFTY", 62900.0, 100.0, (DAY.isoformat(), NEXT)), EVE, DAY, "BANKNIFTY", hol)
        self.assertEqual((b["expiry"], b["sessions"]), (NEXT, 5))      # the future's month, 25 Dec shut
        self.assertIsNone(ti.evening(eod(expiries=("2026-12-15",)), EVE, DAY, "NIFTY", []))


class Open(unittest.TestCase):
    def test_last_pre_open_price(self):
        m = Minutes().index("09:07", 25580.0).index("09:09", 25572.0, 25570.9)
        f = lambda now: ti.index_open(m.frame(), "NIFTY", DAY, at(now))  # noqa: E731
        self.assertTrue(math.isnan(f("09:09:30")))                     # the auction may still move it
        self.assertEqual(f("09:14"), 25570.9)
        m.index("09:15", 25579.1, 25600.0)
        self.assertEqual(f("10:00"), 25570.9)
        late = Minutes().index("09:15", 25579.1, 25600.0)              # the recorder started after the auction
        self.assertEqual(ti.index_open(late.frame(), "NIFTY", DAY, at("09:16")), 25579.1)


class Idea(unittest.TestCase):
    def day(self) -> Minutes:
        m = Minutes().index("09:09", 25570.9).index("09:15", 25579.1)
        return m.opt(25550, "CE", "09:15", 95.0, c=91.0).opt(25550, "PE", "09:15", 40.0, c=35.0)

    def test_planned_before_the_sale(self):
        m = Minutes().index("09:09", 25570.9).opt(25550, "CE", "15:29", 100.0, day=EVE)
        x = idea(m, "09:14:05")
        self.assertEqual((x["state"], x["expiry"], x["spot_open"]), ("planned", DAY.isoformat(), 25570.9))
        self.assertEqual([(g["right"], g["strike"], g["feed"]) for g in x["legs"]], [("CE", 25550.0, True), ("PE", 25550.0, False)])
        self.assertNotIn("net", x)
        self.assertEqual(idea(Minutes().index("09:05", 25600.0), "09:06")["state"], "waiting")

    def test_sells_at_the_0916_price_once_that_minute_is_over(self):
        self.assertEqual(idea(self.day(), "09:15:40")["state"], "planned")
        x = idea(self.day(), "09:16:05")
        self.assertEqual(x["state"], "open")
        self.assertEqual([(g["entry"], g["entry_t"], g["stop"]) for g in x["legs"]], [(91.0, "09:16", 182.0), (35.0, "09:16", 70.0)])

    def test_stop_close_and_net(self):
        m = self.day()
        m.opt(25550, "CE", "09:17", 90.0).opt(25550, "PE", "09:17", 60.0, h=70.0, c=65.0)
        m.opt(25550, "CE", "15:24", 11.0, c=10.0).opt(25550, "CE", "15:26", 5.0).opt(25550, "PE", "15:24", 1.0)
        x = idea(m, "10:00")
        self.assertEqual(x["state"], "open")
        self.assertEqual((x["legs"][1]["exit"], x["legs"][1]["exit_t"], x["legs"][1]["how"]), (70.0, "09:17", "stop"))
        x = idea(m, "15:27")
        self.assertEqual(x["state"], "done")
        self.assertEqual((x["legs"][0]["exit"], x["legs"][0]["exit_t"], x["legs"][0]["how"]), (10.0, "15:25", "close"))
        lot = tf.LOT["NIFTY"]
        self.assertAlmostEqual(x["gross"], (91 - 10 + 35 - 70) * lot)
        self.assertAlmostEqual(x["costs"], (tf.charges(91, 10, lot, False) + tf.charges(35, 70, lot, False)) * lot)
        self.assertAlmostEqual(x["net"], x["gross"] - x["costs"])
        # oi_live.py --day run after midnight: the day is over, whatever the clock says.
        late = ti.idea(DAY, m.u, m.frame(), eod(m.u), EVE, STRADDLE, [], at("02:30") + pd.Timedelta(days=1))
        self.assertEqual((late["state"], late.get("net")), ("done", x["net"]))

    def test_late_first_trade(self):
        m = self.day()
        m.rows = [r for r in m.rows if r["fyers"] != "NIFTY25550PE"]
        m.opt(25550, "PE", "15:29", 40.0, day=EVE)
        self.assertEqual(idea(m, "09:18")["state"], "planned")
        m.opt(25550, "PE", "09:21", 33.0)
        self.assertEqual(idea(m, "09:30")["state"], "none")

    def test_leg_outside_the_feed(self):
        asked = []

        def fetch(u, expiry, right, strike):
            asked.append((u, expiry, right, strike))
            return f"NSE:{right}", Minutes(u, expiry).opt(strike, right, "09:15", 150.0).opt(strike, right, "09:20", 140.0).frame()

        m = Minutes("BANKNIFTY", NEXT).index("09:09", 62877.5).index("09:15", 62898.0)
        rows = eod("BANKNIFTY", 62900.0, 100.0)
        x = idea(m, "09:15:30", STRANGLE, fetch, rows)
        self.assertEqual((x["state"], asked), ("planned", []))          # FYERS is not asked before the sale
        x = idea(m, "09:21:05", STRANGLE, fetch, rows)
        self.assertEqual((x["state"], len(asked)), ("open", 2))
        self.assertEqual([g["sym"] for g in x["legs"]], ["NSE:CE", "NSE:PE"])
        self.assertAlmostEqual(x["gross"], 2 * 10 * tf.LOT["BANKNIFTY"])
        ce, pe = (g["strike"] for g in x["legs"])
        self.assertTrue(ce > 62877.5 > pe)
        x = idea(m, "09:21:05", STRANGLE, None, rows)
        self.assertEqual(x["state"], "no price")
        self.assertIn(f"{ce:g} CE", x["why"])

    def test_no_sale_on_expiry_day_or_the_day_before(self):
        far = STRADDLE | {"min_left": 2}
        x = idea(self.day(), "10:00", far)                              # the hand-made chain expires that day
        self.assertEqual((x["state"], x["why"], x["legs"]), ("none", "not on expiry day", []))
        self.assertEqual(x["expiry"], DAY.isoformat())
        rows = lambda e: eod(expiries=(e,))  # noqa: E731
        m = Minutes(expiry="2026-12-23").index("09:09", 25570.9)
        self.assertEqual(idea(m, "09:14", far, rows=rows("2026-12-23"))["why"], "not the day before expiry")
        m = Minutes(expiry="2026-12-24").index("09:09", 25570.9)
        self.assertEqual(idea(m, "09:14", far, rows=rows("2026-12-24"))["state"], "planned")
        # a holiday in between: one session left, not two
        shut = [np.datetime64("2026-12-23")]
        self.assertEqual(idea(m, "09:14", far, rows=rows("2026-12-24"), hol=shut)["why"], "not the day before expiry")

    def test_nothing_to_suggest(self):
        self.assertEqual(idea(self.day(), "10:00", {"suggest": False})["state"], "none")
        self.assertEqual(idea(self.day(), "10:00", None)["legs"], [])
        x = ti.idea(DAY, "NIFTY", self.day().frame(), None, None, STRADDLE, [], at("10:00"))
        self.assertEqual(x["state"], "no data")


class Log(unittest.TestCase):
    def test_one_row_a_day_and_the_record_before_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "t.csv"
            leg = {"right": "CE", "strike": 25550.0, "entry": 91.0, "exit": 10.0, "exit_t": "15:25", "how": "close"}
            x = {"state": "done", "rule": "r", "expiry": "e", "legs": [leg], "gross": 1.0, "costs": 0.5, "net": 0.5, "spot_open": 1.0,
                 "iv": 0.1, "eod_day": "d"}
            ti.log_done(p, EVE, "NIFTY", x | {"net": -5.0}, "m")
            ti.log_done(p, EVE, "NIFTY", x | {"net": 20.0}, "m2")
            ti.log_done(p, DAY, "NIFTY", x | {"net": 7.0}, "m")
            ti.log_done(p, DAY, "BANKNIFTY", x | {"state": "open"}, "m")
            self.assertEqual([(r["day"], r["net"]) for r in ti.read_log(p)], [("2026-12-21", "20.00"), ("2026-12-22", "7.00")])
            self.assertEqual(ti.record(p, "NIFTY", DAY), {"days": 1, "net": 20.0, "won": 1, "since": "2026-12-21"})
            self.assertEqual(ti.record(p, "BANKNIFTY", DAY)["days"], 0)
            self.assertEqual((ti.record(p, "NIFTY", DAY, "r")["days"], ti.record(p, "NIFTY", DAY, "a new rule")["days"]), (1, 0))


class Monitor(unittest.TestCase):
    """The idea inside ops/linux/oi_live.py."""

    def setUp(self):
        import oi_live
        self.ol = oi_live
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        for name, value in (("LIVE_JSON", self.dir / "live.json"), ("TRADE_LOG", self.dir / "t.csv"),
                            ("last_eod", lambda day: (pd.concat([eod(), eod("BANKNIFTY", 62900.0, 100.0)]), EVE)),
                            ("log", lambda *a, **k: self.said.append(a[-1]))):
            p = mock.patch.object(oi_live, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.said = []

    def test_before_the_open_the_strikes_are_on_screen(self):
        bars = self.dir / "bars_1m.csv"
        pd.DataFrame([dict(time=f"{DAY}T09:09:00+05:30", fyers=s, kind="index", underlying=u, expiry="", strike="", open=x, high=x,
                           low=x, close=x, volume="", oi="") for u, s, x in
                      (("NIFTY", "NSE:NIFTY50-INDEX", 25570.9), ("BANKNIFTY", "NSE:NIFTYBANK-INDEX", 62877.5))]).to_csv(bars, index=False)
        now = dt.datetime(2026, 12, 22, 9, 14, 5, tzinfo=self.ol.IST)
        every_day = {"picks": {"NIFTY": STRADDLE, "BANKNIFTY": STRANGLE}}        # not the shipped picks: they change with the studies
        with mock.patch.object(self.ol, "decode", lambda day, root: (bars, None)), mock.patch.object(self.ol, "ist_now", lambda: now), \
                mock.patch.object(ti, "picks", lambda: every_day):
            self.ol.pre_open(DAY)
        d = json.loads((self.dir / "live.json").read_text())
        self.assertTrue(d["pre_open"])
        for v in d["indices"]:
            self.assertEqual(v["trade"]["state"], "planned", v["symbol"])
            self.assertEqual(len(v["trade"]["legs"]), 2)
        self.assertFalse((self.dir / "t.csv").exists())

    def test_a_failing_idea_does_not_cost_the_pass(self):
        views = [{"symbol": "NIFTY"}, {"symbol": "BANKNIFTY"}]
        good = {"state": "none", "legs": []}
        with mock.patch.object(ti, "idea", side_effect=[ValueError("x"), good]):
            self.ol.trade_ideas(views, DAY, pd.DataFrame(), at("10:00"), "m", True)
        self.assertIsNone(views[0]["trade"])
        self.assertEqual(views[1]["trade"]["state"], "none")
        self.assertIn("trade idea NIFTY", self.said[0])

    def test_option_symbol_and_its_minutes(self):
        master = self.dir / "NSE_FO.csv"
        e = int(dt.datetime(2026, 12, 29, 15, 30, tzinfo=self.ol.IST).timestamp())
        row = [""] * 21
        row[8], row[9], row[13], row[15], row[16] = str(e), "NSE:BANKNIFTY26DEC64400CE", "BANKNIFTY", "64400.0", "CE"
        master.write_text(",".join(row) + "\n")
        exe = self.dir / "altair_fyers_history"
        exe.write_text("")

        def run(cmd, **kw):
            self.assertEqual((cmd[cmd.index("--from") + 1], cmd[cmd.index("--to") + 1]), ("2026-12-22", "2026-12-22"))
            Path(cmd[cmd.index("--out") + 1]).write_text("time,open,high,low,close,volume\n2026-12-22T09:15:00+05:30,1,2,1,2,5\n")
            return mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(self.ol, "MASTER", master), mock.patch.object(self.ol, "_master_cache", {}), \
                mock.patch.object(self.ol, "tool", lambda n: exe), mock.patch.object(self.ol, "scratch", lambda: self.dir), \
                mock.patch.object(self.ol.subprocess, "run", run):
            sym, b = self.ol.fyers_minutes(DAY, "BANKNIFTY", NEXT, "CE", 64400.0)
            self.assertEqual((sym, b.t.iloc[0], b.close.iloc[0]), ("NSE:BANKNIFTY26DEC64400CE", at("09:15"), 2))
            self.assertIsNone(self.ol.fyers_minutes(DAY, "BANKNIFTY", NEXT, "CE", 99999.0))

    def test_the_longer_direction_test_replaces_the_first_once_it_has_run(self):
        first, longer = self.dir / "a.csv", self.dir / "b.csv"
        first.write_text("symbol,rule,n,hit_rate,days,holm_p,passes\nNIFTY,D,130,0.52,17,0.33,False\nNIFTY,always up,168,0.54,17,,\n")
        with mock.patch.object(self.ol, "TESTED", first), mock.patch.object(self.ol, "TESTED_FYERS", longer):
            self.assertEqual((self.ol.tested()["NIFTY"]["days"], self.ol.tested()["NIFTY"]["hit"]), (17, 0.52))
            longer.write_text("test,symbol,rule,days,n,hit_rate,holm_p,passes\nA,NIFTY,F,220,900,0.51,0.4,False\n"
                              "B,NIFTY,D,80,600,0.53,0.2,False\nB,NIFTY,always up,80,700,0.5,,\n")
            x = self.ol.tested()["NIFTY"]
        self.assertEqual((x["days"], x["n"], x["hit"], x["passes"], x["always_up"]), (80, 600, 0.53, False, 0.5))


if __name__ == "__main__":
    unittest.main()
