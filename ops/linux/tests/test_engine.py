"""Tests for research/oi/engine.py: one test per formula, on hand-made minutes."""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(ROOT / "research" / "oi"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import engine as en  # noqa: E402
import live  # noqa: E402
import positioning as pz  # noqa: E402

DAY = dt.date(2026, 12, 21)
EXP = "2026-12-22"
CFG = en.load_config()


def ts(hh: int, mm: int, day: dt.date = DAY) -> pd.Timestamp:
    return pd.Timestamp.combine(day, dt.time(hh, mm))


def stamp(t: pd.Timestamp) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:00+05:30")


def opt(k: int, right: str) -> str:
    return f"NSE:NIFTY26D22{k}{right}"


class Tape:
    """bars_1m rows (bar START) and chain_iv_1m rows (minute END), as altair_store decode writes them."""

    def __init__(self):
        self.bars, self.chain = [], []

    def bar(self, t, sym, kind, close, oi="", vol=100.0, strike="", und="NIFTY", expiry=EXP, hi=None, lo=None, op=None):
        self.bars.append({"time": stamp(t), "fyers": sym, "kind": kind, "underlying": und, "expiry": expiry, "strike": strike,
                          "open": close if op is None else op, "high": close if hi is None else hi,
                          "low": close if lo is None else lo, "close": close, "volume": vol, "oi": oi, "trades": 1,
                          "source": "fyers_tape"})

    def index(self, t, px, hi=None, lo=None):
        self.bar(t, "NSE:NIFTY50-INDEX", "index", px, vol="", und="", expiry="", hi=hi, lo=lo)

    def future(self, t, px, oi, vol=1000.0):
        self.bar(t, "NSE:NIFTY26DECFUT", "future", px, oi=oi, vol=vol, expiry="2026-12-29")

    def option(self, t, k, right, px, oi, iv=0.12, delta=None, vol=500.0):
        sym = opt(k, right)
        self.bar(t, sym, "call" if right == "CE" else "put", px, oi=oi, vol=vol, strike=k)
        d = delta if delta is not None else (0.5 if right == "CE" else -0.5)
        self.chain.append({"time": stamp(t + en.MIN), "fyers": sym, "underlying": "NIFTY", "expiry": EXP, "strike": k,
                           "right": right, "price": px, "price_from": "mid", "forward": 0, "iv": iv, "delta": d,
                           "vega_1pt": 1, "oi": oi, "source": "fyers_tape"})

    def frames(self):
        b = pd.DataFrame(self.bars)
        c = pd.DataFrame(self.chain) if self.chain else None
        return live.load_minutes(b, c, DAY), c


def session(minutes: int = 40, put_writing: bool = True) -> Tape:
    """A small session: index and future drifting up, three strikes each side, puts written near ATM."""
    tp = Tape()
    for k in (25500, 25550, 25600):          # yesterday's close row (pre-open snapshot, dated the session before)
        for r in ("CE", "PE"):
            tp.option(pd.Timestamp("2026-12-18 15:29"), k, r, 100.0, 100_000)
    tp.future(pd.Timestamp("2026-12-18 15:29"), 25600.0, 1_000_000)
    for i in range(minutes):
        t = ts(9, 15) + i * en.MIN
        px = 25550.0 + i
        tp.index(t, px, hi=px + 2, lo=px - 2)
        tp.future(t, px + 50, 1_000_000 + 1000 * i)
        for k in (25500, 25550, 25600):
            c = max(px - k, 0) + 60.0
            p = max(k - px, 0) + 60.0
            tp.option(t, k, "CE", c, 100_000 + (i % 3), iv=0.12)
            # puts: OI rising steadily with IV easing -> writers opening (after the history builds up)
            grow = 4000 * max(i - 20, 0) if put_writing else 0
            tp.option(t, k, "PE", p, 100_000 + (i % 3) + grow, iv=0.12 - (0.0002 * max(i - 20, 0) if put_writing else 0))
    return tp


class Snapshots(unittest.TestCase):
    def test_value_at_is_the_last_bar_before_and_missing_is_nan(self):
        tp = Tape()
        tp.option(ts(9, 15), 25500, "CE", 100.0, 1000)
        tp.option(ts(9, 17), 25500, "CE", 110.0, 1600)
        m, _ = tp.frames()
        s = en.Series(m[m.fyers == opt(25500, "CE")])
        self.assertTrue(math.isnan(s.at("oi", ts(9, 15))))            # nothing known before the first bar
        self.assertEqual(s.at("oi", ts(9, 16)), 1000)
        self.assertEqual(s.at("oi", ts(9, 17)), 1000)                 # 09:16 had no trade: still 1000, not 0
        self.assertEqual(s.at("oi", ts(9, 18)), 1600)

    def test_change_is_a_snapshot_difference_never_a_sum(self):
        tp = Tape()
        for mm, oi in ((15, 1000), (16, 1400), (19, 1100)):           # 17 and 18 missing
            tp.option(ts(9, mm), 25500, "PE", 50.0 + mm, oi, vol=200.0)
        m, _ = tp.frames()
        s = en.Series(m[m.fyers == opt(25500, "PE")])
        ch = en.change(s, ts(9, 16), ts(9, 20))
        self.assertEqual(ch["doi"], 1100 - 1000)
        self.assertEqual(ch["volume"], 400.0)                         # bars 09:16 and 09:19
        self.assertEqual((ch["fresh"], ch["squared"]), (250.0, 150.0))  # (V + dOI)/2, (V - dOI)/2
        unknown = en.change(s, ts(9, 0), ts(9, 20))
        self.assertTrue(math.isnan(unknown["doi"]) and math.isnan(unknown["fresh"]))

    def test_duplicate_rows_and_a_second_pass_change_nothing(self):
        tp = session()
        m, chain = tp.frames()
        a = en.reading(DAY, "NIFTY", m, chain, cfg=CFG)
        dup = pd.concat([m, m.sample(frac=0.3, random_state=1)]).sample(frac=1, random_state=2)   # repeats, shuffled
        b = en.reading(DAY, "NIFTY", dup, chain, cfg=CFG)
        c = en.reading(DAY, "NIFTY", m, chain, cfg=CFG)
        js = lambda x: json.dumps(x, sort_keys=True, default=str)  # noqa: E731
        self.assertEqual(js(a), js(b))
        self.assertEqual(js(a), js(c))


class Classes(unittest.TestCase):
    def ch(self, dp, doi, div=math.nan, v=1000.0):
        fr, sq = en.fresh_squared(v, doi)
        return {"dp": dp, "dp_pct": math.nan, "doi": doi, "doi_pct": math.nan, "volume": v, "fresh": fr, "squared": sq, "div": div}

    def test_z_gate_and_history(self):
        tp = Tape()
        for i in range(30):
            tp.option(ts(9, 15) + i * en.MIN, 25500, "CE", 100.0, 1000 + (i % 2) * 10)
        m, _ = tp.frames()
        s = en.Series(m)
        z, n = en.doi_z(s, 500.0, ts(9, 35), ts(9, 45), ts(9, 15), 10)
        self.assertEqual(n, 29)
        self.assertGreater(z, 2.0)
        z2, n2 = en.doi_z(s, 500.0, ts(9, 15), ts(9, 20), ts(9, 15), 10)
        self.assertTrue(math.isnan(z2) and n2 == 4)                    # too little history: no z

    def test_actor_from_aggressor_then_iv_then_premium(self):
        # New put OI with the premium UP (price x OI: long build-up) but sellers hitting bids: writers opened.
        c = en.classify(self.ch(2.0, 5000.0, div=0.001), 3.0, 30, "PE", {"obi": -0.3}, {"imbalance": -0.4}, CFG)
        self.assertEqual((c["label"], c["actor"], c["side_from"]), (pz.SHORT_BUILD, "writers opened", "aggressor"))
        self.assertEqual(c["quadrant"], pz.LONG_BUILD)
        self.assertEqual(c["direction"], 1)                          # put writing leans bullish
        self.assertTrue(c["certain"])
        # base 0.4 + book agrees 0.2 - IV disagrees 0.1 - premium disagrees 0.1
        self.assertAlmostEqual(c["confidence"], 0.4)
        iv = en.classify(self.ch(-1.0, -3000.0, div=0.002), 3.0, 30, "CE", {}, {}, CFG)
        self.assertEqual((iv["label"], iv["side_from"], iv["direction"]), (pz.SHORT_COVER, "iv", 1))
        pr = en.classify(self.ch(-1.0, 3000.0), 3.0, 30, "", {}, {}, CFG)   # a future: premium decides
        self.assertEqual((pr["label"], pr["direction"]), (pz.SHORT_BUILD, -1))

    def test_uncertain_below_z_and_flat_without_change(self):
        u = en.classify(self.ch(1.0, 100.0), 0.8, 30, "CE", {}, {}, CFG)
        self.assertFalse(u["certain"])
        self.assertEqual(u["confidence"], CFG["oi"]["weak_confidence"])
        f = en.classify(self.ch(1.0, 0.0), 0.0, 30, "CE", {}, {}, CFG)
        self.assertEqual((f["label"], f["direction"]), (pz.FLAT, 0))
        miss = en.classify(self.ch(1.0, math.nan), math.nan, 30, "CE", {}, {}, CFG)
        self.assertIn("missing", miss["why"])


class SharedFixture(unittest.TestCase):
    """research/oi/fixtures/engine_formulas.json: the desktop's C++ port reads the same file."""

    def test_python_side(self):
        fx = json.loads((ROOT / "research" / "oi" / "fixtures" / "engine_formulas.json").read_text())
        f = lambda x: math.nan if x is None else float(x)  # noqa: E731
        rows = [(k, r, f(o)) for k, r, o in fx["rows"]]
        self.assertEqual([en.bucket(k, r, fx["atm"], fx["step"], fx["band"]) for k, r, _ in rows], fx["buckets"])
        p = en.pcr_from(rows, fx["atm"], fx["step"], fx["band"])
        for k, v in fx["pcr"].items():
            if v is None:
                self.assertTrue(math.isnan(p[k]), k)
            else:
                self.assertAlmostEqual(p[k], v, places=9, msg=k)
        for a, b, want in fx["quadrants"]:
            self.assertEqual(pz.build_up(f(a), f(b)), want)


class Golden(unittest.TestCase):
    """The score on one fixed session, without and with order flow, and the config it came from. A
    failure means the engine's output changed, so its replay test (research/oi/HYPOTHESES_ENGINE.md,
    RESULTS_ENGINE.md) and the order-flow test waiting for its 40 sessions no longer describe it:
    pre-register again, re-run research/oi/study_engine.py on sessions the change has not seen, then
    rewrite the file with ALTAIR_WRITE_GOLDEN=1."""

    PATH = ROOT / "research" / "oi" / "fixtures" / "engine_golden.json"

    @staticmethod
    def side(minutes: int) -> tuple[pd.DataFrame, pd.DataFrame]:
        """depth_1m and flow_1m of the future and the ATM pair: buyers lead in the future and in the
        calls, sellers in the puts, the book leans to the bid."""
        depth, flow = [], []
        for i in range(minutes):
            t = ts(9, 15) + i * en.MIN
            for sym, buy, sell, books, obi, ofi in (("NSE:NIFTY26DECFUT", 600, 400, 20, 3.0, 300.0),
                                                    (opt(25600, "CE"), 300, 100, 10, 1.0, 50.0),
                                                    (opt(25600, "PE"), 100, 300, 10, -1.0, -50.0)):
                flow.append({"time": stamp(t), "fyers": sym, "buy_vol": buy + i, "sell_vol": sell, "unclassified_vol": 0})
                depth.append({"time_end": stamp(t + en.MIN), "fyers": sym, "books": books, "obi1_sum": obi, "obi5_sum": obi,
                              "obi5w_sum": obi, "spread_bps_sum": 2.0 * books, "micro_bps_last": 0.0, "ofi5": ofi, "ofi5_abs": 1000.0})
        return pd.DataFrame(depth), pd.DataFrame(flow)

    def current(self) -> dict:
        import hashlib
        m, chain = session(40).frames()
        clean = lambda x: None if x is None or not np.isfinite(x) else round(float(x), 9)  # noqa: E731

        def one(depth=None, flow=None) -> dict:
            sc = en.reading(DAY, "NIFTY", m, chain, depth=depth, flow=flow, cfg=CFG)["score"]
            return {"value": clean(sc["value"]), "label": sc["label"], "parts": {p["name"]: clean(p["score"]) for p in sc["parts"]}}
        return {"config_sha256": hashlib.sha256(en.CONFIG.read_bytes()).hexdigest(), **one(), "with_flow": one(*self.side(40))}

    def test_score_and_config_unchanged(self):
        import os
        got = self.current()
        if os.environ.get("ALTAIR_WRITE_GOLDEN") == "1":
            self.PATH.write_text(json.dumps(got, indent=1) + "\n")
        want = json.loads(self.PATH.read_text())
        self.assertEqual(got["config_sha256"], want["config_sha256"],
                         "config/market_engine.json changed: the replay test no longer covers it (see the class note)")
        for g, w in ((got, want), (got["with_flow"], want["with_flow"])):
            self.assertEqual(g["label"], w["label"])
            for k in ["value"] + list(w["parts"]):
                a = g["value"] if k == "value" else g["parts"].get(k)
                b = w["value"] if k == "value" else w["parts"][k]
                if b is None:
                    self.assertIsNone(a, k)
                else:
                    self.assertAlmostEqual(a, b, places=7, msg=f"{k}: the engine's output changed (see the class note)")


class Chain(unittest.TestCase):
    def test_buckets_by_right(self):
        b = lambda k, r: en.bucket(k, r, 25600, 50, 1)  # noqa: E731
        self.assertEqual([b(25550, "CE"), b(25600, "PE"), b(25650, "CE")], ["ATM", "ATM", "ATM"])
        self.assertEqual([b(25500, "CE"), b(25500, "PE"), b(25700, "CE"), b(25700, "PE")], ["ITM", "OTM", "OTM", "ITM"])

    def test_pcr_counts_only_strikes_with_both_sides(self):
        tp = Tape()
        tp.index(ts(9, 15), 25600)
        tp.future(ts(9, 15), 25650, 1000)
        tp.option(ts(9, 15), 25600, "CE", 100, 1000, vol=10)
        tp.option(ts(9, 15), 25600, "PE", 100, 1500, vol=30)
        tp.option(ts(9, 15), 25700, "PE", 100, 9000, vol=5)          # its call is not subscribed
        m, _ = tp.frames()
        snap = en.Snap(DAY, m, "NIFTY")
        p = en.pcr_table(snap, ts(9, 16), 25600, CFG, t0=ts(9, 15))
        self.assertEqual((p["pcr"], p["strikes"]), (1.5, 1))          # the lone 25700 put does not count
        self.assertEqual(p["pcr_atm"], 1.5)
        self.assertEqual(p["volume_pcr"], 30 / 10)
        self.assertTrue(math.isnan(p["pcr_itm"]))

    def test_parity_forward_ignores_one_bad_strike(self):
        years = 7 / 365
        f, car = 25600.0, math.exp(en.RATE * years)
        q = [(k, max(f - k, 0) + 50.0) for k in (25400, 25500, 25600, 25700, 25800)]
        q = [(k, c, c - (f - k) / car) for k, c in q]                 # exact parity at F
        q[1] = (25500, q[1][1] + 30.0, q[1][2])                       # one stale call, Rs 30 rich
        r = en.parity_forward(q, years)
        self.assertEqual(r["strikes_used"], 5)
        self.assertAlmostEqual(r["forward"], f, places=6)
        self.assertAlmostEqual(en.parity_deviation(q[2][1], q[2][2], f, 25600, years), 0.0, places=9)

    def test_b76_gamma_is_the_second_derivative(self):
        def price(F):
            sd = 0.15 * math.sqrt(0.1)
            d1 = (math.log(F / 25600) + 0.5 * sd * sd) / sd
            n = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))  # noqa: E731
            return math.exp(-en.RATE * 0.1) * (F * n(d1) - 25600 * n(d1 - sd))
        h = 1.0
        fd = (price(25601) - 2 * price(25600) + price(25599)) / h ** 2
        self.assertAlmostEqual(en.b76_gamma(25600, 25600, 0.1, 0.15), fd, places=7)


def bars_1m(closes, start=None, spread=2.0):
    t0 = start or ts(9, 15)
    t = [t0 + i * en.MIN for i in range(len(closes))]
    c = np.asarray(closes, float)
    return pd.DataFrame({"t": t, "open": c, "high": c + spread, "low": c - spread, "close": c, "volume": 100.0})


class Trend(unittest.TestCase):
    def test_score_up_down_and_unknown(self):
        up = en.trend_score(en.tf_bars(bars_1m(25000 + np.arange(300) * 0.5 + 3 * np.sin(np.arange(300) / 3)), 5), CFG)
        dn = en.trend_score(en.tf_bars(bars_1m(25000 - np.arange(300) * 0.5 + 3 * np.sin(np.arange(300) / 3)), 5), CFG)
        self.assertGreaterEqual(up["score"], CFG["trend"]["strong"])
        self.assertLessEqual(dn["score"], -CFG["trend"]["strong"])
        few = en.trend_score(en.tf_bars(bars_1m([25000] * 20), 5), CFG)
        self.assertEqual(few["label"], "unknown")

    def test_completed_bars_only(self):
        b = en.tf_bars(bars_1m(np.arange(12) + 25000.0), 5, now=ts(9, 27))
        self.assertEqual(list(b.end), [ts(9, 20), ts(9, 25)])          # 09:25-09:30 not complete at 09:27

    def test_pullback_versus_structure_break(self):
        st = lambda hi, lo, px: en.trend_state(hi, lo, px, 25500.0, 25900.0, 60, CFG)["state"]  # noqa: E731
        self.assertEqual(st(0.7, [-0.5, -0.4, 0.1], 25600.0), "pullback")         # uptrend, dip above the swing low
        self.assertEqual(st(0.7, [-0.5, -0.4, 0.1], 25450.0), "structure break")  # dip through it
        self.assertEqual(st(-0.7, [0.5, 0.4], 25800.0), "pullback")
        self.assertEqual(st(-0.7, [0.5, 0.4], 25950.0), "structure break")
        self.assertEqual(st(0.7, [0.5, -0.4, 0.3], 25450.0), "aligned")           # the vote: 2 up, 1 down
        self.assertEqual(st(0.1, [-0.9, -0.9], 25450.0), "none")                  # no higher-timeframe trend
        self.assertEqual(st(0.7, [-0.1, 0.15], 25450.0), "aligned")               # nothing beyond the threshold

    def test_every_timeframe_on_completed_bars(self):
        x = np.arange(375 * 3)
        days = [DAY - dt.timedelta(days=d) for d in (3, 2, 1)]
        hist = pd.concat([bars_1m(25000 + 0.2 * x[i * 375:(i + 1) * 375], start=ts(9, 15, d)) for i, d in enumerate(days)])
        r = en.trend(hist, None, ts(15, 30, days[-1]), CFG)
        self.assertEqual([t["tf"] for t in r["tfs"]], [f"{m}m" for m in CFG["trend"]["timeframes"]])
        self.assertTrue(all(t["score"] > 0 for t in r["tfs"] if en._fin(t["score"])))
        self.assertEqual(r["state"], "aligned")
        self.assertEqual(next(t for t in r["tfs"] if t["tf"] == "60m")["bar_end"], "15:30")


class Levels(unittest.TestCase):
    def test_break_then_flip_and_rejections(self):
        # Price rejects 25,600 twice, breaks above it on two 5m closes, then retests it from above and holds.
        path = np.r_[np.linspace(25550, 25598, 30), np.linspace(25598, 25570, 10), np.linspace(25570, 25599, 10),
                     np.linspace(25599, 25640, 20), np.full(10, 25640), np.linspace(25640, 25602, 10),
                     np.linspace(25602, 25630, 10)]
        d = bars_1m(path, spread=1.0)
        now = d.t.iloc[-1] + en.MIN
        prev = {"high": 25600.0}
        lv = en.levels(d, now, 20.0, prev, math.nan, [], CFG)
        z = [x for x in lv["support"] + lv["resistance"] + lv["broken"] if abs(x["level"] - 25600) < 3]
        self.assertEqual(len(z), 1, lv)
        self.assertEqual(z[0]["state"], "flipped", z[0])
        self.assertEqual(z[0]["role"], "support")
        self.assertIsNotNone(z[0]["broken_at"])
        self.assertGreater(z[0]["touches"], 1)

    def test_nearby_levels_merge_into_one_zone(self):
        d = bars_1m(np.linspace(25500, 25520, 30))
        walls = [{"strike": 25600.0, "oi": 10, "share": 1.0, "side": "call", "src": "call OI wall"}]
        lv = en.levels(d, d.t.iloc[-1] + en.MIN, 20.0, {"high": 25602.0}, math.nan, walls, CFG)
        r = [x for x in lv["resistance"] if abs(x["level"] - 25601) < 5]
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0]["sources"], ["call OI wall", "yesterday's high"])

    def test_no_atr_no_levels(self):
        lv = en.levels(bars_1m([25000.0] * 5), ts(9, 20), math.nan, {}, math.nan, [], CFG)
        self.assertEqual(lv["support"], [])


class Flow(unittest.TestCase):
    def test_book_and_aggressor_sums(self):
        depth = pd.DataFrame({"time_end": [stamp(ts(9, 16)), stamp(ts(9, 17))], "fyers": ["X", "X"], "books": [10, 30],
                              "obi1_sum": [1.0, 3.0], "obi5_sum": [2.0, 6.0], "obi5w_sum": [4.0, 8.0],
                              "spread_bps_sum": [10.0, 30.0], "micro_bps_last": [0, 0], "ofi5": [50.0, -10.0], "ofi5_abs": [50.0, 30.0]})
        flow = pd.DataFrame({"time": [stamp(ts(9, 15)), stamp(ts(9, 16))], "fyers": ["X", "X"], "buy_vol": [300, 100],
                             "sell_vol": [100, 100], "unclassified_vol": [0, 5]})
        books = en._sides(depth, "time_end", en.MIN, ["books", "obi1_sum", "obi5_sum", "obi5w_sum", "spread_bps_sum", "ofi5", "ofi5_abs"])
        flows = en._sides(flow, "time", pd.Timedelta(0), ["buy_vol", "sell_vol", "unclassified_vol"])
        b = en.book_of(books, "X", ts(9, 15), ts(9, 17))
        self.assertAlmostEqual(b["obi"], 12.0 / 40)
        self.assertAlmostEqual(b["ofi"], 40.0 / 80)
        a = en.aggressor_of(flows, "X", ts(9, 15), ts(9, 17))
        self.assertAlmostEqual(a["imbalance"], (400 - 200) / 600)
        self.assertEqual(a["unclassified"], 5)
        self.assertTrue(math.isnan(en.book_of(books, "Y", ts(9, 15), ts(9, 17))["obi"]))   # no book: unknown, not 0


class Reading(unittest.TestCase):
    def setUp(self):
        self.m, self.chain = session().frames()

    def test_integrity_stale_missing_unsynchronized(self):
        tp = session(30)
        tp.option(pd.Timestamp("2026-12-18 15:29"), 25650, "CE", 10.0, 500)       # seen yesterday only: missing today
        late = [r for r in tp.bars if not (r["fyers"] == "NSE:NIFTY50-INDEX" and r["time"] >= stamp(ts(9, 40)))]
        tp.bars = late
        m, chain = tp.frames()
        r = en.reading(DAY, "NIFTY", m, chain, cfg=CFG)
        self.assertIn(opt(25650, "CE"), r["integrity"]["missing"])
        self.assertTrue(r["integrity"]["unsynchronized"])            # the index stopped at 09:40, the future did not
        tp2 = session(30)
        tp2.bars = [x for x in tp2.bars if not (x["fyers"] == opt(25600, "CE") and x["time"] >= stamp(ts(9, 30)))]
        m2, c2 = tp2.frames()
        r2 = en.reading(DAY, "NIFTY", m2, c2, cfg=CFG)
        stale = {x["sym"]: x["age_min"] for x in r2["integrity"]["stale"]}
        self.assertEqual(stale.get(opt(25600, "CE")), 15.0)

    def test_feed_age_after_the_close_is_frozen_and_never_negative(self):
        def late(last: pd.Timestamp, extra: pd.Timestamp | None = None) -> pd.DataFrame:
            tp = Tape()
            for i in range(int((last - ts(15, 0)) / en.MIN) + 1):
                tp.index(ts(15, 0) + i * en.MIN, 25550.0)
                tp.future(ts(15, 0) + i * en.MIN, 25600.0, 1_000_000)
            if extra is not None:
                tp.index(extra, 25560.0)                             # the index's closing ticks after 15:30
            return tp.frames()[0]
        closed = en.reading(DAY, "NIFTY", late(ts(15, 29), ts(15, 44)), wall=ts(16, 24), cfg=CFG)["integrity"]
        self.assertEqual(closed["feed_age_min"], 0.0)                # it read -14 before 2026-12-22
        self.assertFalse(closed["feed_stale"])
        dead = en.reading(DAY, "NIFTY", late(ts(15, 20)), wall=ts(16, 24), cfg=CFG)["integrity"]
        self.assertEqual(dead["feed_age_min"], 10.0)                 # stopped at 15:20: 10 minutes old at the close
        self.assertTrue(dead["feed_stale"])

    def test_put_writing_reads_as_bullish_accumulation(self):
        r = en.reading(DAY, "NIFTY", self.m, self.chain, cfg=CFG)
        pe = next(c for c in r["oi"]["contracts"] if c["sym"] == opt(25550, "PE"))
        w = pe["w"]["15m"]
        self.assertEqual((w["class"], w["actor"], w["side_from"], w["direction"]), (pz.SHORT_BUILD, "writers opened", "iv", 1))
        self.assertEqual(r["oi"]["accumulation"]["state"], "bullish accumulation")
        self.assertGreater(r["pcr"]["change_15m"], 0)

    def test_score_parts_weights_and_contributions(self):
        r = en.reading(DAY, "NIFTY", self.m, self.chain, cfg=CFG)
        s = r["score"]
        have = [p for p in s["parts"] if en._fin(p["score"])]
        self.assertAlmostEqual(sum(p["contribution"] for p in have), s["value"], places=12)
        self.assertIn("flow", s["missing"])                          # no depth / flow files: left out, said
        self.assertTrue(s["near_expiry"])                            # expiry tomorrow: OI parts at half weight
        self.assertEqual(s["weights"]["oi"], CFG["score"]["weights"]["oi"] * CFG["near_expiry_oi_weight"])
        self.assertLessEqual(s["weights"]["oi"] + s["weights"]["pcr"], CFG["score"]["oi_pcr_cap"])
        for p in s["parts"]:
            for k in ("name", "raw", "direction", "score", "weight", "contribution", "confidence", "as_of", "why"):
                self.assertIn(k, p)
        self.assertIn("descriptive", s["status"])

    def test_conflicting_and_bands(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["score"]["conflict"] = 0.0
        r = en.reading(DAY, "NIFTY", self.m, self.chain, cfg=cfg)
        s = r["score"]
        if s["positive"] > 0 and s["negative"] > 0:
            self.assertTrue(s["conflicting"])
        v = s["value"]
        want = "neutral"
        for thr, q in cfg["score"]["bands"]:
            if abs(v) >= thr:
                want = (q + " " if q else "") + ("bullish" if v > 0 else "bearish")
                break
        self.assertEqual(s["band"], want)

    def test_open_from_the_nse_close_when_the_tape_has_no_pre_open_row(self):
        tp = session(30)
        tp.bars = [b for b in tp.bars if not (b["fyers"] == opt(25600, "CE") and b["time"] < stamp(ts(9, 15)))]
        m, chain = tp.frames()
        r = en.reading(DAY, "NIFTY", m, chain, cfg=CFG)
        c = next(x for x in r["oi"]["chain"] if x["sym"] == opt(25600, "CE"))
        self.assertTrue(math.isnan(c["oi"]["open"]) and c["open_src"] is None)       # unknown, not 0
        self.assertIn(opt(25600, "CE"), r["integrity"]["open_unknown"])
        r2 = en.reading(DAY, "NIFTY", m, chain, cfg=CFG, open_oi={opt(25600, "CE"): (90_000.0, 55.0)},
                        open_day="2026-12-18")
        c2 = next(x for x in r2["oi"]["chain"] if x["sym"] == opt(25600, "CE"))
        self.assertEqual((c2["oi"]["open"], c2["open_src"]), (90_000.0, "NSE close"))
        self.assertEqual((r2["integrity"]["open_from_nse"], r2["integrity"]["open_nse_day"]), (1, "2026-12-18"))
        self.assertIsNone(r["integrity"]["open_nse_day"])
        other = next(x for x in r2["oi"]["chain"] if x["sym"] == opt(25550, "CE"))
        self.assertEqual(other["open_src"], "tape")                                  # the tape's own row wins
        k = next(x for x in r2["oi"]["contracts"] if x["sym"] == opt(25600, "CE"))
        self.assertEqual(k["w"]["open"]["doi"], c2["oi"]["now"] - 90_000.0)
        self.assertEqual(r2["oi"]["chain"][0]["oi"]["now"], r["oi"]["chain"][0]["oi"]["now"])  # nothing else moves

    def test_the_nse_open_fills_a_pre_open_row_without_oi_and_never_replaces_one_with_oi(self):
        s = en.Series(pd.DataFrame({"t": pd.to_datetime(["2026-12-21 15:44", "2026-12-22 09:15", "2026-12-22 09:16"]),
                                    "fyers": "X", "kind": "call", "underlying": "NIFTY", "expiry": "2026-12-29",
                                    "strike": 25600.0, "oi": [np.nan, 1000.0, 1100.0], "close": [50.0, 51.0, 52.0],
                                    "volume": [np.nan, 10.0, 20.0]}))
        start = pd.Timestamp("2026-12-22 09:15")
        self.assertTrue(math.isnan(s.at("oi", start)))
        self.assertTrue(s.set_open(start, 900.0, 49.0))
        self.assertEqual((s.at("oi", start), s.at("close", start)), (900.0, 49.0))
        self.assertEqual(s.vol_between(start, start + 2 * en.MIN), 30.0)              # no volume added
        self.assertEqual(s.at("oi", start + 2 * en.MIN), 1100.0)
        self.assertFalse(s.set_open(start, 1.0, 1.0))                                 # already has one
        self.assertEqual(s.at("oi", start), 900.0)

    def test_status_quotes_the_replay_test(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "engine_tests.csv"
            pd.DataFrame([
                {"family": "primary", "set": "TEST", "index": "NIFTY", "h": 30, "n": 96, "hit": 0.469, "B": 0.615,
                 "passes": False, "verdict": "fails (and under 200 calls)", "sessions": 16},
                {"family": "primary", "set": "TEST", "index": "NIFTY", "h": 15, "n": 208, "hit": 0.519, "B": 0.534,
                 "passes": False, "verdict": "fails", "sessions": 16},
                {"family": "primary", "set": "DESIGN", "index": "NIFTY", "h": 15, "n": 20, "hit": 0.9, "B": 0.5,
                 "passes": True, "verdict": "", "sessions": 2},
                {"family": "E1", "set": "TEST", "index": "NIFTY", "h": 15, "n": 9, "hit": 0.9, "B": 0.5,
                 "passes": True, "verdict": "", "sessions": 16}]).to_csv(f, index=False)
            t = en.tested(f)
            self.assertEqual([x["h"] for x in t["NIFTY"]["tests"]], [15, 30])           # TEST primary only, by h
            self.assertFalse(t["NIFTY"]["passes"])
            self.assertEqual(en.status_text(t["NIFTY"]), "no edge in replay without order flow (16 sessions): hit vs always up/down "
                                                          "15m 52% vs 53%, 30m 47% vs 62%; descriptive, not traded")
            self.assertEqual(en.tested(Path(d) / "none.csv"), {})
        self.assertEqual(en.status_text(None), en.DESCRIPTIVE)
        m, chain = session(30).frames()
        r = en.reading(DAY, "NIFTY", m, chain, cfg=CFG)
        self.assertEqual(r["score"]["status"], en.status_text(en.tested().get("NIFTY")))

    def test_chain_snapshots_match_the_contracts(self):
        r = en.reading(DAY, "NIFTY", self.m, self.chain, cfg=CFG)
        chain = {c["sym"]: c for c in r["oi"]["chain"]}
        self.assertEqual(len(chain), 6)
        for c in r["oi"]["contracts"]:
            if not c["right"]:
                continue
            for w in ("prev", "5m", "15m", "open"):
                x = c["w"][w]
                if en._fin(x["doi"]):
                    self.assertAlmostEqual(chain[c["sym"]]["oi"]["now"] - chain[c["sym"]]["oi"][w], x["doi"])

    def test_history_percentile(self):
        hist = pd.DataFrame({"day": [f"2026-11-{d:02d}" for d in range(1, 26)], "underlying": "NIFTY",
                             "pcr_close": np.linspace(0.5, 1.5, 25), "rv15_mean": 0.1, "rv15_p90": 0.2})
        r = en.reading(DAY, "NIFTY", self.m, self.chain, history=hist, cfg=CFG)
        self.assertEqual(r["pcr"]["sessions"], 25)
        self.assertTrue(0 <= r["pcr"]["percentile"] <= 100)
        row = en.history_row(DAY, "NIFTY", self.m, None)
        self.assertEqual(row["day"], DAY.isoformat())
        self.assertGreater(row["pcr_strikes"], 0)


    def test_risk_reversal_on_the_same_two_contracts(self):
        tp = Tape()
        for t, (c_iv, p_iv) in ((ts(9, 15), (0.13, 0.16)), (ts(9, 30), (0.135, 0.155))):
            tp.index(t, 25600)
            tp.option(t, 25700, "CE", 80, 1000, iv=0.12, delta=0.40)
            tp.option(t, 25800, "CE", 40, 1000, iv=c_iv, delta=0.24)
            tp.option(t, 25400, "PE", 40, 1000, iv=p_iv, delta=-0.26)
            tp.option(t, 25500, "PE", 80, 1000, iv=0.13, delta=-0.40)
        m, _ = tp.frames()
        r = en.risk_reversal(en.Snap(DAY, m, "NIFTY"), ts(9, 31), ts(9, 16))
        self.assertEqual((r["call"], r["put"]), (25800, 25400))
        self.assertAlmostEqual(r["rr"], 0.135 - 0.155)
        self.assertAlmostEqual(r["change"], 0.01)                     # calls bid against puts


class History(unittest.TestCase):
    def test_rows_replace_by_day_and_index(self):
        import tempfile
        import oi_live
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "h.csv"
            row = lambda d, u, x: {"day": d, "underlying": u, "pcr_close": x, "pcr_strikes": 10,  # noqa: E731
                                   "rv15_mean": 0.1, "rv15_p90": 0.2}
            oi_live.add_history([row("2026-12-18", "NIFTY", 1.0), row("2026-12-18", "BANKNIFTY", 0.9)], p)
            oi_live.add_history([row("2026-12-18", "NIFTY", 1.2), row("2026-12-21", "NIFTY", 0.8), None], p)
            h = pd.read_csv(p)
            self.assertEqual(len(h), 3)
            self.assertEqual(h[(h.day == "2026-12-18") & (h.underlying == "NIFTY")].pcr_close.tolist(), [1.2])
            self.assertEqual(list(h.columns), oi_live.HIST_COLS)


if __name__ == "__main__":
    unittest.main()
