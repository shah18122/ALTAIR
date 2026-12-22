"""Unit tests for the Linux ops jobs (python3 -m unittest discover -s ops/linux/tests)."""

from __future__ import annotations

import datetime as dt
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
OPS = HERE.parent
sys.path.insert(0, str(OPS))

import altair_ops  # noqa: E402
import chain_snapshot  # noqa: E402
import nightly  # noqa: E402
import push_data  # noqa: E402
import session_check  # noqa: E402


class Secrets(unittest.TestCase):
    def test_masks_values_not_keys(self):
        s = altair_ops.hide_secrets('access_token="abc.def" pin: 1234 Authorization: Bearer XYZ ok=1')
        self.assertNotIn("abc.def", s)
        self.assertNotIn("1234", s)
        self.assertNotIn("XYZ", s)
        self.assertIn("access_token", s)
        self.assertIn("ok=1", s)

    def test_one_line(self):
        self.assertNotIn("\n", altair_ops.hide_secrets("a\nb\r\nc"))


class Calendar(unittest.TestCase):
    def test_last_tuesday(self):
        self.assertEqual(altair_ops.last_tuesday(2026, 11), dt.date(2026, 11, 24))
        self.assertEqual(altair_ops.last_tuesday(2026, 12), dt.date(2026, 12, 29))

    def test_near_future_rolls_after_expiry(self):
        # No universe.csv in a clean checkout's data/live: the fallback is used.
        if (altair_ops.ROOT / "data/live/universe.csv").exists():
            self.skipTest("a live universe.csv is present")
        self.assertEqual(nightly.near_future("NIFTY", dt.date(2026, 11, 24)), "NSE:NIFTY26NOVFUT")
        self.assertEqual(nightly.near_future("NIFTY", dt.date(2026, 11, 25)), "NSE:NIFTY26DECFUT")
        self.assertEqual(nightly.near_future("BANKNIFTY", dt.date(2026, 12, 30)), "NSE:BANKNIFTY27JANFUT")


class Push(unittest.TestCase):
    def test_refuses_public_repo(self):
        self.assertTrue(push_data.public_origin("https://github.com/shah18122/ALTAIR.git"))
        self.assertTrue(push_data.public_origin(""))
        self.assertFalse(push_data.public_origin("git@github.com:shah18122/altair-data.git"))

    def test_content_fence(self):
        self.assertTrue(push_data.CONTENT_FENCE.search('"access_token": "abcdefghijklmnop"'))
        self.assertFalse(push_data.CONTENT_FENCE.search("ltp,bid,ask"))

    def test_fyers_chain_layout(self):
        with tempfile.TemporaryDirectory() as d:
            store = Path(d)
            self.assertEqual(push_data.fyers_chain_files(store, "2026-12-07"), [])
            day = store / "fyers_chain" / "2026-12-07"
            day.mkdir(parents=True)
            for n in ("NIFTY.csv", "BANKNIFTY_1m.csv", "notes.txt"):
                (day / n).write_text("x\n")
            (store / "fyers_chain" / "2026-12-06").mkdir()
            (store / "fyers_chain" / "2026-12-06" / "NIFTY.csv").write_text("x\n")
            got = [rel for _, rel in push_data.fyers_chain_files(store, "2026-12-07")]
            self.assertEqual(got, ["fyers_chain/2026-12-07/BANKNIFTY_1m.csv.gz", "fyers_chain/2026-12-07/NIFTY.csv.gz"])

    def test_fyers_oi_history_goes_once(self):
        with tempfile.TemporaryDirectory() as d:
            store, repo = Path(d) / "store", Path(d) / "repo"
            self.assertEqual(push_data.fyers_oi_files(store, repo), [])
            for rel in ("fut/NIFTY.csv", "chain/2026-12-22/NIFTY_1m.csv"):
                f = store / "fyers_oi" / rel
                f.parent.mkdir(parents=True)
                f.write_text("x\n")
            (repo / "fyers_oi" / "fut").mkdir(parents=True)
            (repo / "fyers_oi" / "fut" / "NIFTY.csv.gz").write_text("")
            self.assertEqual([rel for _, rel in push_data.fyers_oi_files(store, repo)],
                             ["fyers_oi/chain/2026-12-22/NIFTY_1m.csv.gz"])


class SessionCheck(unittest.TestCase):
    """A synthetic clean day is COMPLETE; a gap in the future or the chain is not."""

    def _day(self, d: Path, drop_fut: range = range(0), drop_chain: range = range(0)) -> None:
        day = "2026-11-12"
        (d / "reports" / day).mkdir(parents=True)
        (d / "reports" / day / "decode.json").write_text(json.dumps({"disconnects": 0, "books": 10}))
        (d / "bars" / "2026").mkdir(parents=True)
        (d / "chain_iv" / "2026").mkdir(parents=True)
        bars = ["time,fyers,kind,underlying,expiry,strike,open,high,low,close,volume,oi,trades,source"]
        chain = ["time,fyers,underlying,expiry,strike,right,price,price_from,forward,iv,delta,vega_1pt,oi,source"]
        for m in range(375):
            t = 9 * 60 + 15 + m
            ts = f"{day}T{t // 60:02d}:{t % 60:02d}:00+05:30"
            syms = ["NSE:NIFTY50-INDEX", "NSE:NIFTYBANK-INDEX", "NSE:INDIAVIX-INDEX", "NSE:BANKNIFTY26NOVFUT"]
            if m not in drop_fut:
                syms.append("NSE:NIFTY26NOVFUT")
            bars += [f"{ts},{s},x,,,,1,1,1,1,1,,1,fyers_tape" for s in syms]
            if m in drop_chain:
                continue
            for u, fwd, step, exp in (("NIFTY", 25010, 50, "2026-11-17"), ("BANKNIFTY", 57020, 100, "2026-11-23")):
                for i in range(-5, 6):
                    for rt in ("CE", "PE"):
                        chain.append(f"{ts},X,{u},{exp},{fwd // step * step + i * step},{rt},10,last,{fwd},0.2,0,0,0,fyers_tape")
        import gzip
        with gzip.open(d / "bars" / "2026" / f"{day}.csv.gz", "wt") as f:
            f.write("\n".join(bars) + "\n")
        with gzip.open(d / "chain_iv" / "2026" / f"{day}.csv.gz", "wt") as f:
            f.write("\n".join(chain) + "\n")

    def test_clean_day_complete(self):
        with tempfile.TemporaryDirectory() as d:
            self._day(Path(d))
            r = session_check.check("2026-11-12", Path(d))
            self.assertEqual(r["complete"], "yes", r["why"])
            self.assertEqual(r["nifty_expiry"], "2026-11-17")

    def test_gaps_make_it_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            self._day(Path(d), drop_fut=range(100, 120), drop_chain=range(200, 210))
            r = session_check.check("2026-11-12", Path(d))
            self.assertEqual(r["complete"], "no")
            self.assertIn("nifty_fut", r["why"])
            self.assertIn("nifty chain", r["why"])
            self.assertIn("10:55-11:14", r["gaps"])


class Quotes(unittest.TestCase):
    def test_read_quotes(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "q.json"
            p.write_text(json.dumps({"responses": [{"body": {"d": [
                {"n": "NSE:A", "s": "ok", "v": {"lp": 1}}, {"n": "NSE:B", "s": "error", "v": {"lp": 2}}]}},
                {"body": None}]}))
            self.assertEqual(chain_snapshot.read_quotes(p), {"NSE:A": {"lp": 1}})


class DryRuns(unittest.TestCase):
    """Each job's dry run, against stub tools, writes nothing and exits 0."""

    def test_dry_runs(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("altair_feed_recorder", "altair_price_service", "altair_fyers_quotes", "altair_fyers_chain",
                      "altair_store", "altair_iv_record", "altair_fyers_history", "altair_forecast_curriculum"):
                p = Path(d) / n
                p.write_text("#!/bin/sh\nexit 0\n")
                p.chmod(p.stat().st_mode | stat.S_IEXEC)
            env = dict(os.environ, ALTAIR_BIN=d)
            for script in ("record_session.py", "nightly.py", "fyers_chain.py", "train_all.py"):
                r = subprocess.run([sys.executable, str(OPS / script)], env=env, capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, script + r.stdout + r.stderr)


class OpsAlerts(unittest.TestCase):
    def test_raise_then_clear(self):
        import ops_alerts
        with tempfile.TemporaryDirectory() as d:
            old = ops_alerts.PATH
            ops_alerts.PATH = Path(d) / "ops_alerts.json"
            try:
                ops_alerts.raise_alert("feed", "no ticks")
                first = ops_alerts.active()["feed"]["since"]
                ops_alerts.raise_alert("feed", "still no ticks")
                self.assertEqual(ops_alerts.active()["feed"]["since"], first)  # since = first time
                self.assertEqual(ops_alerts.active()["feed"]["text"], "still no ticks")
                ops_alerts.clear_alert("feed")
                self.assertEqual(ops_alerts.active(), {})
            finally:
                ops_alerts.PATH = old


if __name__ == "__main__":
    unittest.main()
