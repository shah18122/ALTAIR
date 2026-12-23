"""Tests for research/oi/uses.py (what the OI is used for) and its part of ops/linux/oi_live.py, on positions
whose use is known because the test opened them."""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2] / "research" / "oi"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import oi_live  # noqa: E402
import uses  # noqa: E402
import test_oi_live as tape  # noqa: E402
from test_oi_live import DAY, EXP, opt  # noqa: E402
from uses import HEDGE, NAKED, OLDER, STRADDLE, STRANGLE  # noqa: E402

STRIKES = [25400, 25450, 25500, 25550, 25600]          # the index at 25,500: ATM in the middle
KEYS = [uses.key(r, k) for k in STRIKES for r in ("CE", "PE")] + [uses.FUT]


def session(trades: list[tuple[int, str, float]], minutes: int = 45, prev: float = 1000.0) -> uses.Session:
    """`prev` units open in every contract, then each (minute, contract, units opened or closed)."""
    d = np.zeros((minutes, len(KEYS)))
    for i, k, n in trades:
        d[i, KEYS.index(k)] += n
    p = np.full(len(KEYS), prev)
    px = np.full((minutes, len(KEYS)), 100.0)
    return uses.Session(KEYS, p, p + d.cumsum(axis=0), px, np.full(minutes, 25500.0), 25500.0)


def units(u: np.ndarray, use: int) -> dict[str, float]:
    return {k: round(float(v), 6) for k, v in zip(KEYS, u[use]) if abs(v) > 1e-9}


class Today(unittest.TestCase):
    def split(self, *trades, **kw):
        return uses.split_today(session(list(trades), **kw))[0]

    def test_a_call_and_a_put_of_one_strike_are_a_straddle(self):
        u = self.split((3, "C25500", 100), (9, "P25500", 100))        # legs six minutes apart
        self.assertEqual(units(u, STRADDLE), {"C25500": 100, "P25500": 100})
        self.assertAlmostEqual(u.sum(), 200)

    def test_a_call_above_and_a_put_below_are_a_strangle_and_the_rest_is_naked(self):
        u = self.split((3, "C25600", 100), (3, "P25400", 60))
        self.assertEqual(units(u, STRANGLE), {"C25600": 60, "P25400": 60})
        self.assertEqual(units(u, NAKED), {"C25600": 40})

    def test_straddles_first_then_strangles(self):
        u = self.split((3, "C25500", 100), (3, "P25500", 70), (3, "P25450", 50))
        self.assertEqual(units(u, STRADDLE), {"C25500": 70, "P25500": 70})
        self.assertEqual(units(u, STRANGLE), {"C25500": 30, "P25450": 30})
        self.assertEqual(units(u, NAKED), {"P25450": 20})

    def test_legs_opened_in_different_quarter_hours_are_naked(self):
        u = self.split((3, "C25500", 100), (18, "P25500", 100))
        self.assertEqual(units(u, NAKED), {"C25500": 100, "P25500": 100})

    def test_the_future_hedges_what_is_left_in_delta_units(self):
        half = uses.deltas(np.array([25500.0]), 25500.0, 200.0)[0][0]           # about 0.5
        u = self.split((3, "C25500", 100), (4, uses.FUT, 30))
        self.assertAlmostEqual(units(u, HEDGE)[uses.FUT], 30)
        self.assertAlmostEqual(units(u, HEDGE)["C25500"], 30 / half, places=4)
        self.assertAlmostEqual(units(u, NAKED)["C25500"], 100 - 30 / half, places=4)
        alone = self.split((4, uses.FUT, 30))
        self.assertEqual((units(alone, HEDGE), units(alone, NAKED)), ({}, {uses.FUT: 30}))

    def test_what_closes_again_is_not_counted(self):
        u = self.split((3, "C25500", 100), (3, "P25500", 100), (20, "C25500", -50), (20, "P25500", -50))
        self.assertEqual(units(u, STRADDLE), {"C25500": 50, "P25500": 50})
        # A fall beyond the day's own OI closes older OI.
        _, _, before = uses.split_today(session([(3, "C25500", 100), (20, "C25500", -150)]))
        self.assertEqual(before[KEYS.index("C25500")], 950)

    def test_every_unit_is_counted_once(self):
        rng = np.random.default_rng(7)
        for _ in range(20):
            s = session([])
            s.oi = np.maximum(s.prev + rng.normal(0, 300, s.oi.shape).cumsum(axis=0), 0)
            x = uses.split(s, {k: list(rng.uniform(0, 9, 5)) for k in KEYS[::2]})
            np.testing.assert_allclose((x.today + x.carried).sum(axis=0), s.oi[-1], atol=1e-6)
            self.assertGreaterEqual(min(x.today.min(), x.carried.min()), -1e-9)
            for k in STRIKES:                          # a straddle has two legs
                self.assertAlmostEqual(x.today[STRADDLE, KEYS.index(f"C{k}")], x.today[STRADDLE, KEYS.index(f"P{k}")], places=6)


class Carried(unittest.TestCase):
    def carry(self, state, now):
        return uses.carry(state, KEYS, np.array([now.get(k, 0.0) for k in KEYS]))

    def test_a_straddle_whose_put_closes_leaves_a_naked_call(self):
        st = {"C25500": [100, 0, 0, 0, 0], "P25500": [100, 0, 0, 0, 0]}
        u = self.carry(st, {"C25500": 100, "P25500": 40})
        self.assertEqual(units(u, STRADDLE), {"C25500": 40, "P25500": 40})
        self.assertEqual(units(u, NAKED), {"C25500": 60})

    def test_a_strangle_and_a_hedge_lose_their_other_side_too(self):
        st = {"C25600": [0, 100, 0, 0, 0], "P25400": [0, 100, 0, 0, 0], "C25500": [0, 0, 80, 0, 0], uses.FUT: [0, 0, 40, 0, 0]}
        u = self.carry(st, {"C25600": 25, "P25400": 100, "C25500": 80, uses.FUT: 20})
        self.assertEqual(units(u, STRANGLE), {"C25600": 25, "P25400": 25})
        self.assertEqual(units(u, HEDGE), {"C25500": 40, uses.FUT: 20})
        self.assertEqual(units(u, NAKED), {"P25400": 75, "C25500": 40})

    def test_oi_the_history_does_not_know_is_older(self):
        u = self.carry({"C25500": [0, 0, 0, 110, 0]}, {"C25500": 100, "P25500": 70})
        self.assertEqual(units(u, NAKED), {"C25500": 100})             # the exchange's close is below 15:29's
        self.assertEqual(units(u, OLDER), {"P25500": 70})


class History(unittest.TestCase):
    """FYERS's saved days, as app/fyers_chain.hpp writes them."""

    @staticmethod
    def save(root: Path, day: str, oi: dict[tuple[str, str, float], list], cut: str = "NIFTY") -> None:
        d = root / day
        d.mkdir(parents=True)
        meta = [("NSE:NIFTY50-INDEX", "SPOT", "", 0)] + [(f"{r}{e}{k}", r, e, k) for r, e, k in oi]
        pd.DataFrame(meta, columns=["ticker", "kind", "expiry", "strike"]).to_csv(d / f"{cut}.csv", index=False)
        rows = [("NSE:NIFTY50-INDEX", f"{day}T09:{15 + i}:00+05:30", 25500, 25500, 25500, None) for i in range(20)]
        rows += [(f"{r}{e}{k}", f"{day}T09:{15 + i}:00+05:30", 100, 100, 100, v) for (r, e, k), vs in oi.items() for i, v in enumerate(vs)]
        pd.DataFrame(rows, columns=["ticker", "time", "high", "low", "close", "oi"]).to_csv(d / f"{cut}_1m.csv", index=False)

    def test_days_add_up_and_expired_contracts_go(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, wk, mo = Path(tmp), "2026-12-22", "2026-12-29"
            far_f = {("FUT", "2026-12-15", 0): [900], ("FUT", mo, 0): [10, 10]}
            self.save(root, "2026-12-17", {("CE", wk, 25500): [0, 100], ("PE", wk, 25500): [0, 100], ("CE", mo, 25600): [40, 40],
                                           ("PE", wk, 25400): [0, 0], **far_f})
            self.save(root, "2026-12-18", {("CE", wk, 25500): [100, 130], ("PE", wk, 25500): [100, 60], ("PE", wk, 25400): [0, 30],
                                           ("PE", mo, 25400): [5, 5], ("FUT", mo, 0): [10, 10]})
            books: dict = {}
            for d in ("2026-12-17", "2026-12-18"):
                uses.roll_day(books, dt.date.fromisoformat(d), *uses.read_day(root / d, "NIFTY"))
            w = books[wk]
            self.assertEqual(w["C25500"], [60, 30, 0, 40, 0])          # 60 straddles left, 30 new with the put below, 40 lost their put
            self.assertEqual(w["P25500"], [60, 0, 0, 0, 0])
            self.assertEqual(w["P25400"], [0, 30, 0, 0, 0])
            self.assertEqual(w[uses.FUT], [0, 0, 0, 0, 10])            # the future that expires with or after the options
            self.assertEqual(books[mo]["C25600"], [0, 0, 0, 0, 40])    # no trade on the second day: as it was
            uses.roll_day(books, dt.date(2026, 12, 22), *uses.read_day(root / "2026-12-18", "NIFTY"))
            self.assertEqual(list(books), [mo])                        # expired on the 22nd

    def test_a_day_without_oi_is_not_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.save(Path(tmp), "2026-12-17", {("CE", "2026-12-22", 25500): [0, 100]})
            f = Path(tmp) / "2026-12-17" / "NIFTY_1m.csv"
            pd.read_csv(f).drop(columns="oi").to_csv(f, index=False)
            self.assertIsNone(uses.read_day(f.parent, "NIFTY"))
            self.assertIsNone(uses.read_day(Path(tmp) / "2026-12-18", "NIFTY"))

    def test_the_service_rolls_each_new_day_once_and_keeps_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, wk = Path(tmp), "2026-12-22"
            for d, n in (("2026-12-16", 50), ("2026-12-17", 80)):
                for u in ("NIFTY", "BANKNIFTY"):
                    (root / u).mkdir(exist_ok=True)
                    self.save(root / u, d, {("CE", wk, 25500): [0, n], ("PE", wk, 25500): [0, n], ("CE", wk, 25600): [0, 0]}, u)
            # One folder a day holds both indices, spread over the two places a day can be saved in.
            for d, dst in (("2026-12-16", "old"), ("2026-12-17", "new")):
                (root / dst / d).mkdir(parents=True)
                for u in ("NIFTY", "BANKNIFTY"):
                    for f in (root / u / d).iterdir():
                        f.rename(root / dst / d / f.name)
            with mock.patch.object(oi_live, "USES", root / "out" / "uses.json"), \
                    mock.patch.object(oi_live, "CHAINS", [root / "new", root / "old"]):
                one = oi_live.carried_split(dt.date(2026, 12, 17))
                self.assertEqual(one["NIFTY"][wk]["C25500"], [50, 0, 0, 0, 0])       # not the day itself
                two = oi_live.carried_split(dt.date(2026, 12, 18))
                self.assertEqual(two["BANKNIFTY"][wk]["P25500"], [80, 0, 0, 0, 0])
                saved = json.loads(oi_live.USES.read_text())
                self.assertEqual((saved["through"], saved["books"]), ("2026-12-17", two))
                with mock.patch.object(uses, "read_day", side_effect=AssertionError("nothing new to read")):
                    self.assertEqual(oi_live.carried_split(dt.date(2026, 12, 18)), two)
                self.assertIsNone(oi_live.carried_split(dt.date(2026, 12, 17)))        # a replay of an earlier day


class Live(unittest.TestCase):
    """The recorder's minutes of test_oi_live's morning: straddles written at 25,600, then rolled to 25,650."""

    def setUp(self):
        self.ld = tape.Views().straddle_tape().day()

    def table(self, v):
        return {r["name"]: r for r in v["rows"]}

    def test_every_open_unit_is_in_the_table(self):
        v = uses.view(self.ld, "NIFTY", None)
        opts, futs, _ = self.ld.contracts("NIFTY")
        self.assertAlmostEqual(v["today"] + v["carried"], sum(c.oi for c in opts) + futs[0].oi)
        t = self.table(v)
        self.assertAlmostEqual(sum(r["today"] for r in v["rows"]), v["today"])
        self.assertAlmostEqual(t["Short straddles"]["today"], 2 * 1500)     # all of the new option OI
        self.assertGreater(t["Short straddles"]["mtm"], 0)                  # the premium fell after they sold
        self.assertAlmostEqual(t["Naked futures"]["today"], 2900)
        self.assertIsNone(t["Naked futures"]["mtm"])
        self.assertAlmostEqual(t["Older, not split"]["carried"], v["carried"])

    def test_strikes_beyond_the_feed_join_in(self):
        far = {"C26000": uses.Far(500, 12.0, [2, 20], [900, 600], [10.0, 6.0]), "P25200": uses.Far(300, 9.0, [2], [400], [8.0]),
               "C25600": uses.Far(1, 1.0, [0], [1], [1.0])}                 # on the feed: the feed's own OI stands
        state = {"C26000": [0, 0, 0, 500, 0], "P25000": [0, 0, 0, 50, 0]}   # 25,000 is in neither: as at the last close
        base, v = uses.view(self.ld, "NIFTY", state), uses.view(self.ld, "NIFTY", state, far)
        self.assertEqual((base["far"], v["far"], v["strikes"]), (0, 2, 10))
        self.assertAlmostEqual(v["today"] - base["today"], 100 + 100)
        t = self.table(v)
        self.assertAlmostEqual(t["Short strangles"]["today"], 200)
        self.assertAlmostEqual(t["Short strangles"]["mtm"], 100 * (10 - 6))      # calls sold at 10, now 6; puts at 8, now 8
        self.assertAlmostEqual(t["Naked puts"]["carried"], 50)
        self.assertEqual((t["Naked calls"]["carried"], t["Naked calls"]["mtm"]), (500, 500 * (12 - 6)))   # from the last close
        self.assertEqual(t["Naked calls"]["d"], {})                              # off the feed: no ticks to follow

    def test_ticks_move_the_profit_like_a_new_pass(self):
        v0 = uses.view(self.ld, "NIFTY", {"C25600": [0, 0, 0, 10_000, 0], uses.FUT: [0, 0, 50_000, 0, 0], "P25550": [0, 0, 10_000, 0, 0]})
        bump = {}
        for i, (sym, c) in enumerate(sorted(self.ld.c.items())):
            bump[sym] = 0.001 * (i + 1)                 # small: a hedge's two sides are weighed by the live deltas
            c.last += bump[sym]
        v1 = uses.view(self.ld, "NIFTY", {"C25600": [0, 0, 0, 10_000, 0], uses.FUT: [0, 0, 50_000, 0, 0], "P25550": [0, 0, 10_000, 0, 0]})
        seen = 0
        for a, b in zip(v0["rows"], v1["rows"]):
            if a["mtm"] is None:
                self.assertEqual((a["name"] in ("Naked futures", "Older, not split"), b["mtm"]), (True, None))
                continue
            seen += a["d"] != {}
            self.assertAlmostEqual(b["mtm"], a["mtm"] + sum(k * bump[s] for s, (k, _) in a["d"].items()), delta=0.05, msg=a["name"])
        self.assertGreaterEqual(seen, 3)

    def test_a_hedged_seller_has_the_futures_side_too(self):
        s = session([(3, "C25500", 100), (3, uses.FUT, 50)], prev=0.0)
        x = uses.split(s, {})
        entry, now = np.full(len(KEYS), 100.0), np.full(len(KEYS), 100.0)
        now[KEYS.index("C25500")], now[KEYS.index(uses.FUT)] = 130.0, 150.0
        r = next(r for r in uses.rows(s, x, entry, now, 25500.0, (100.0, 100.0)) if r["name"] == "Hedged with futures")
        calls = units(x.today, HEDGE)["C25500"]
        self.assertAlmostEqual(r["mtm"], -30 * calls + 50 * 50, places=4)      # calls sold lose, the futures bought gain


class OptionChain(unittest.TestCase):
    ROW = {"symbol": opt(26000, "CE"), "option_type": "CE", "strike_price": 26000, "oi": 900, "prev_oi": 500, "ltp": 10.0, "ltpch": -2.0}

    def body(self, *rows):
        return {"status": 200, "body": {"s": "ok", "data": {"optionsChain": [{"symbol": "NSE:NIFTY50-INDEX", "option_type": ""}, *rows]}}}

    def test_rows(self):
        d = oi_live.chain_rows({"responses": [self.body(self.ROW), {"status": 429, "body": None}]}, 7)
        self.assertEqual(d.to_dict("records"), [{"minute": 7, "underlying": "NIFTY", "symbol": opt(26000, "CE"), "right": "CE", "strike": 26000.0,
                                                 "oi": 900.0, "prev_oi": 500, "px": 10.0, "prev_close": 12.0}])
        with self.assertRaises(ValueError):
            oi_live.chain_rows({"responses": [self.body(), self.body()]}, 7)

    def test_each_pass_is_kept_and_a_refusal_costs_nothing(self):
        def tool(cmd, **_):
            Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps({"responses": [self.body(self.ROW)]}))
            return subprocess.CompletedProcess(cmd, 0, "", "")
        now = dt.datetime.combine(DAY, dt.time(9, 21))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(oi_live, "scratch", lambda: Path(tmp) / "s"), \
                mock.patch.object(oi_live, "log") as said, mock.patch.object(oi_live, "ist_now", lambda: now):
            with mock.patch.object(oi_live.subprocess, "run", tool):
                oi_live.far_strikes(DAY, 5)
                self.assertEqual(list(oi_live.far_strikes(DAY, 6).minute), [5, 6])
            with mock.patch.object(oi_live.subprocess, "run", return_value=subprocess.CompletedProcess([], 2, "no session", "")):
                for _ in range(3):
                    self.assertEqual(len(oi_live.far_strikes(DAY, 7)), 2)
            self.assertEqual(said.call_count, 1)                         # said once, not every minute
            now += dt.timedelta(1)
            with mock.patch.object(oi_live.subprocess, "run", side_effect=AssertionError("the chain is not that day's")):
                self.assertEqual(len(oi_live.far_strikes(DAY, 374)), 2)
            with mock.patch.object(oi_live.subprocess, "run", tool):
                self.assertEqual(len(oi_live.far_strikes(now.date(), 1)), 1)
            self.assertEqual([f.name for f in (Path(tmp) / "s").glob("far_*")], [f"far_{now.date()}.csv"])

    def test_only_the_expiry_on_the_page(self):
        ld = tape.Views().straddle_tape().day()
        far = pd.DataFrame([{"minute": 3, "underlying": "NIFTY", "symbol": s, "right": "CE", "strike": 26000.0, "oi": 900.0, "prev_oi": 500.0,
                             "px": 10.0, "prev_close": 12.0} for s in (opt(26000, "CE"), "NSE:NIFTY2710526000CE")])
        views = [ld.view("NIFTY")]
        with mock.patch.object(oi_live, "option_symbol", lambda u, e, r, k: opt(int(k), r) if e == EXP else None):
            oi_live.oi_uses(views, ld, {"NIFTY": {}}, far)
        self.assertEqual((views[0]["uses"]["far"], views[0]["uses"]["strikes"]), (1, 9))
        with mock.patch.object(uses, "view", side_effect=ValueError("x")), mock.patch.object(oi_live, "log"):
            oi_live.oi_uses(views, ld, None, None)
        self.assertIsNone(views[0]["uses"])                              # its failure does not cost the pass


if __name__ == "__main__":
    unittest.main()
