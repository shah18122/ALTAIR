"""Tests for research/oi/itm_orders.py (big new positions in in-the-money options, and the paper sale after one) and its part of
ops/linux/oi_live.py, on hand-made minutes."""
from __future__ import annotations

import datetime as dt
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
    import pandas as pd

    import itm_orders as io
    import timeframes as tf
except ImportError:           # pragma: no cover
    raise unittest.SkipTest("needs pandas and numpy")

DAY = dt.date(2026, 12, 28)
OPEN = pd.Timestamp("2026-12-28 09:15")
LOT = tf.LOT["BANKNIFTY"]
STRIKES = (62300, 62400, 62500, 62600, 62700)


def minutes(until: int = 375, orders=((3, "call", 62400, 900, 600, 400),), spot=lambda n: 62500.0 + 5 * n, px=lambda n, k, kind: 300.0,
            high=lambda n, k, kind: None) -> pd.DataFrame:
    """live.load_minutes' rows of BANKNIFTY, minutes 0 .. until-1. orders: (minute, kind, strike, new lots, bought, sold) in that minute."""
    rows = []
    for n in range(until):
        t = OPEN + pd.Timedelta(minutes=n)
        rows.append({"fyers": "NSE:NIFTYBANK-INDEX", "kind": "index", "underlying": "", "expiry": "", "strike": math.nan, "t": t,
                     "close": spot(n), "high": spot(n), "volume": math.nan, "oi": math.nan, "bought": math.nan, "sold": math.nan})
        for kind in ("call", "put"):
            for k in STRIKES:
                mine = [o for o in orders if o[1:3] == (kind, k)]
                now = next((o for o in mine if o[0] == n), None)
                p = px(n, k, kind)
                rows.append({"fyers": f"{kind}{k}", "kind": kind, "underlying": "BANKNIFTY", "expiry": "2026-12-29", "strike": float(k), "t": t,
                             "close": p, "high": high(n, k, kind) or p, "volume": 1500.0 * LOT if now else 10.0 * LOT,
                             "oi": (5000 + sum(o[3] for o in mine if o[0] <= n)) * LOT,
                             "bought": (now[4] if now else 5) * LOT, "sold": (now[5] if now else 5) * LOT})
    return pd.DataFrame(rows)


def at(n: int) -> pd.Timestamp:
    """The pass a few seconds after minute n has ended."""
    return OPEN + pd.Timedelta(minutes=n + 1, seconds=5)


class Orders(unittest.TestCase):
    def test_what_counts(self):
        def got(*orders):
            m = minutes(60, orders, spot=lambda n: 62500.0)
            return [(e["t"], f"{e['strike']:g} {e['right']}", e["follow"]) for e in io.today(DAY, "BANKNIFTY", m, None)]
        self.assertEqual(got((3, "call", 62400, 900, 600, 400)), [("09:19", "62400 CE", True)])        # 09:18's minute ends at 09:19
        self.assertEqual(got((3, "call", 62400, 900, 400, 600)), [("09:19", "62400 CE", False)])       # more sold: no call on the index
        self.assertEqual(got((3, "call", 62400, 690, 600, 400)), [])                                   # too small
        self.assertEqual(got((3, "call", 62500, 900, 600, 400)), [])                                   # at the money
        self.assertEqual(got((3, "put", 62700, 900, 600, 400)), [("09:19", "62700 PE", True)])
        # Three minutes together make the size; the next one of its side within half an hour is the same event, the other side's is not.
        self.assertEqual(got((3, "call", 62400, 300, 200, 100), (4, "call", 62400, 300, 200, 100), (5, "call", 62400, 300, 200, 100),
                             (20, "call", 62300, 900, 600, 400), (22, "put", 62700, 900, 600, 400), (40, "call", 62400, 900, 600, 400)),
                         [("09:21", "62400 CE", True), ("09:38", "62700 PE", True), ("09:56", "62400 CE", True)])

    def test_nothing_from_later_minutes(self):
        whole = minutes(60, ((3, "call", 62400, 900, 600, 400), (30, "put", 62700, 900, 600, 400)), spot=lambda n: 62500.0)
        shown = {}
        for n in range(60):
            for e in io.today(DAY, "BANKNIFTY", whole[whole.t <= at(n)], at(n)):     # the running minute's first seconds are there too
                shown.setdefault((e["t"], e["right"]), n)
        self.assertEqual(shown, {("09:19", "CE"): 3, ("09:46", "PE"): 30})           # each at the end of its own minute, never before

    def test_the_sale(self):
        rise = lambda n, k, kind: 300.0 - 2 * max(0, n - 4) if kind == "put" else 300.0 + 2 * max(0, n - 4)  # noqa: E731
        m = minutes(375, px=rise)
        e, = io.today(DAY, "BANKNIFTY", m, None)
        s = e["sale"]
        self.assertEqual((s["strike"], s["right"], s["entry_t"], s["exit_t"], s["how"]), (62500.0, "PE", "09:20", "09:50", "time"))
        self.assertAlmostEqual(s["net"], (60 - tf.charges(300.0, 240.0, LOT, False)) * LOT)
        self.assertEqual((e["done"], e["pts"], e["out_t"]), (True, 150.0, "09:50"))
        e, = io.today(DAY, "BANKNIFTY", m, at(3))                       # just seen: the sale is this minute's close
        self.assertIsNone(e["sale"])
        self.assertEqual((e["other"], e["pts"], e["done"]), ("62500 PE", None, False))
        e, = io.today(DAY, "BANKNIFTY", m, at(14))
        self.assertEqual((e["sale"]["how"], e["sale"]["px"], e["pts"]), (None, 280.0, 50.0))
        self.assertTrue(math.isnan(e["move30"]))
        # Through twice its price: out at that minute's close, however far.
        spike = lambda n, k, kind: 700.0 if n == 9 else None  # noqa: E731
        e, = io.today(DAY, "BANKNIFTY", minutes(375, px=lambda n, k, kind: 640.0 if n == 9 else 300.0, high=spike), None)
        self.assertEqual((e["sale"]["how"], e["sale"]["px"], e["sale"]["exit_t"]), ("stop", 640.0, "09:25"))

    def test_too_late_in_the_day(self):
        e, = io.today(DAY, "BANKNIFTY", minutes(375, ((370, "call", 62400, 900, 600, 400),)), at(372))
        self.assertEqual((e["done"], e["pts"], e["sale"]), (True, None, None))         # no half hour left: a line, no alert, no sale
        self.assertEqual(io.said(e), "15:26 62400 CE +900 lots, mostly bought: up")

    def test_a_put_order_sells_the_call(self):
        e, = io.today(DAY, "BANKNIFTY", minutes(375, ((3, "put", 62700, 900, 600, 400),)), None)
        self.assertEqual((e["says"], e["sale"]["right"]), (-1, "CE"))
        self.assertEqual(io.said(e).split(",")[1:3], [" mostly bought: down", " index +150 in 30 min"])

    def test_words(self):
        m = minutes(375, px=lambda n, k, kind: 300.0 - n)
        first, later = (io.today(DAY, "BANKNIFTY", m, at(n))[0] for n in (3, 14))
        log = {"n": 0, "right": 0, "net": 0.0}
        a = io.alert(DAY, "BANKNIFTY", first, {"right": 13, "n": 19}, log)
        self.assertEqual(a["title"], "BANKNIFTY: big buying in 62400 CE, +900 lots in 3 min at 09:19")
        self.assertEqual(a["text"], "13 of 19 like it went up in 30 min \u00b7 paper: sell the 62500 PE now, out 09:50")
        b = io.alert(DAY, "BANKNIFTY", later, {"right": 13, "n": 19}, log | {"n": 3, "right": 2})
        self.assertEqual((a["id"], a["until"]), (b["id"], "2026-12-28T09:50:00+05:30"))
        self.assertTrue(b["title"].endswith(" \u00b7 index +50 since"))
        self.assertIn("(live 2 of 3) \u00b7 paper: 62500 PE sold 296, now 286 (+\u20b9", b["text"])

    def test_the_log_is_written_before_the_outcome(self):
        with tempfile.TemporaryDirectory() as tmp:
            p, m = Path(tmp) / "live" / "itm_orders.csv", minutes(375)
            io.log_orders(p, DAY, "BANKNIFTY", io.today(DAY, "BANKNIFTY", m, at(3)), "09:19:07")
            r, = io.read_log(p)
            self.assertEqual((r["option"], r["new"], r["follow"], r["made"], r["right"], r["net"]), ("62400 CE", "900", "1", "09:19:07", "", ""))
            self.assertEqual(io.record([r], "BANKNIFTY")["n"], 0)
            rows = io.log_orders(p, DAY, "BANKNIFTY", io.today(DAY, "BANKNIFTY", m, at(34)), "09:50:07")
            self.assertEqual((rows[0]["made"], rows[0]["right"], rows[0]["how"], rows[0]["move60"]), ("09:19:07", "1", "time 09:50", ""))
            self.assertEqual({k: io.record(rows, "BANKNIFTY")[k] for k in ("n", "right")}, {"n": 1, "right": 1})
            stamp = p.stat().st_mtime_ns
            io.log_orders(p, DAY, "BANKNIFTY", io.today(DAY, "BANKNIFTY", m, at(34)), "09:50:09")
            self.assertEqual(p.stat().st_mtime_ns, stamp)               # nothing new, nothing written

    def test_the_tests_record(self):
        t = io.tested()                                                 # RESULTS_ITM.md, reading B, 30 minutes
        self.assertEqual({u: (x["n"], x["right"], round(x["net"])) for u, x in t.items()}, {"BANKNIFTY": (19, 13, 16233), "NIFTY": (15, 11, 14311)})


class Monitor(unittest.TestCase):
    def setUp(self):
        import oi_live
        self.live, self.tmp = oi_live, tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = Path(self.tmp.name) / "itm_orders.csv"
        p = mock.patch.object(oi_live, "ORDER_LOG", self.log)
        p.start()
        self.addCleanup(p.stop)

    def run_at(self, m, n, log=True):
        views = [{"symbol": "NIFTY", "reading": "quiet"}, {"symbol": "BANKNIFTY", "reading": "futures long build-up (15m)"}]
        return views, self.live.big_orders(views, DAY, m, at(n), "now", log)

    def test_alert_line_and_log(self):
        m = minutes(375, ((3, "call", 62400, 900, 600, 400), (10, "put", 62700, 900, 400, 600)))
        views, alerts = self.run_at(m, 12)
        self.assertEqual([a["title"].split(",")[0] for a in alerts], ["BANKNIFTY: big buying in 62400 CE"])       # the sold one is no alert
        self.assertEqual(views[0]["reading"], "quiet")
        self.assertTrue(views[1]["reading"].startswith("09:26 62700 PE +900 lots, mostly sold: no call; 09:19 62400 CE +900 lots, mostly bought: up"))
        self.assertTrue(views[1]["reading"].endswith("; futures long build-up (15m)"))
        self.assertEqual([r["follow"] for r in io.read_log(self.log)], ["1", "0"])
        self.assertEqual(self.run_at(m, 40)[1], [])                     # its half hour is over

    def test_a_busy_day_stays_short(self):
        orders = [(3 + 31 * i, "call", 62300, 900, 600, 400) for i in range(5)]
        views, _ = self.run_at(minutes(375, orders), 200)
        self.assertEqual([x.split(" ")[0] for x in views[1]["reading"].split("; ")], ["11:23", "10:52", "10:21", "2", "futures"])
        self.assertEqual(len(io.read_log(self.log)), 5)

    def test_a_replay_leaves_the_log_alone(self):
        self.assertEqual(len(self.run_at(minutes(60), 12, log=False)[1]), 1)
        self.assertFalse(self.log.exists())

    def test_a_failure_does_not_cost_the_pass(self):
        with mock.patch.object(self.live.itm_orders, "today", side_effect=KeyError("oi")), mock.patch.object(self.live, "log"):
            views, alerts = self.run_at(minutes(20), 12)
        self.assertEqual((alerts, views[1]["reading"]), ([], "futures long build-up (15m)"))


if __name__ == "__main__":
    unittest.main()
