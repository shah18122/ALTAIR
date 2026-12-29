#!/usr/bin/env python3
"""ops/linux/oi_live.py -- LIVE OI, the only OI system: every minute in market hours, marked to market.

Each minute: `altair_store decode` of today's recorder tape into a scratch folder (it only reads
the tape; nice 19, idle I/O; a second early in the day, about a minute for the ~2 GB tape of the
last hour, when the passes run back to back), then research/oi/live.py on the 1-minute bars and
chain IV, with yesterday's book from the NSE end-of-day cache (ops/linux/nse_eod.py) for the
entry price of the OI open before today. Who is writing, buying, rolling straddles, hedging,
trading intraday or trapped, each group's Rs mark to market, and the pre-registered direction
forecast with its tested and live hit rates (research/oi/HYPOTHESES_LIVE.md, RESULTS_LIVE.md).
Then the unified engine (research/oi/engine.py, config/market_engine.json) on the same minutes,
plus the decoder's order book (depth_1m.csv), trade side (flow_1m.csv) and vol (vol_1m.csv) and
prior sessions' candles: integrity, trend per timeframe, dynamic levels, OI classes with evidence
and confidence, ITM/ATM/OTM buckets, delta-weighted OI, PCR family, put-call parity and the
weighted score with every part shown, under each index's "engine" key. Then today's option-selling
trade idea (research/oi/trade_idea.py: the rule that passed research/oi/HYPOTHESES_TRADES.md), its
stops and its live result, under "trade"; before 09:15 the idea alone, so its strikes are on screen
ahead of the 09:16 sale. Big new positions in an in-the-money option (research/oi/itm_orders.py): each in the
index's "reading" line, and for the half hour after one with more bought than sold under "alerts", which the
desktop shows on every page (desktop/alert_box.hpp). And what the OI is used for (research/oi/uses.py:
straddles, strangles, hedges with futures, naked; opened today or carried), under "uses", on every strike: the
feed carries the ones near the money, FYERS's option chain the rest (one request an index and pass).

    ops/linux/oi_live.py                      # dry run: what it would read and write
    ops/linux/oi_live.py --go                 # loop 09:15-15:31 IST, then exit (the user timer)
    ops/linux/oi_live.py --go --once          # one pass now
    ops/linux/oi_live.py --go --day 2026-12-18 --bars F --chain F    # replay decoded files
    ops/linux/oi_live.py --go --backfill-history                     # engine_history.csv from data/store/ticks/

WRITES
    data/live/oi_monitor/live.json              the desktop's "OI live" tab reads it
    data/research/oi/live/forecasts.csv         each forecast when first made, scored 30 min later
    data/research/oi/live/<yyyy>/<day>.json     the day's last view (pushed to altair-data)
    data/research/oi/live/replay/<day>.json     a replay's view (--bars): live files untouched
    data/research/oi/live/engine_history.csv    each session's closing PCR and RV(15m) mean / p90 (the
                                                engine's 60-session percentiles), added at the close
    data/research/oi/live/trade_ideas.csv       each day's finished trade idea and its result, one lot
                                                after costs (the forward record of the backtest)
    data/research/oi/live/itm_orders.csv        each big in-the-money order when first seen, then what the index did and
                                                its paper sale (the forward record of RESULTS_ITM.md)
    data/research/oi/live/uses.json             the split of the open OI at the last close, rolled each morning
                                                over the days altair_fyers_chain has saved since

Between passes the tab moves every number that follows the price feed by itself, tick by tick
(desktop/oi_live_panel.hpp): live.json names each contract's feed symbol ("sym_ce", "sym_pe",
future "fyers", "spot_fyers"), the prices it was marked at ("px"), each group's MTM per rupee of
each leg ("d": {symbol: [mtm per rupee, weight in "now"]}) and "as_of", when the tape was read.

No orders and no connection to the price service. It reads files; it asks FYERS, read-only, for what the feed
does not carry: the day's minutes of a trade idea's leg (altair_fyers_history) and the OI of the strikes further
from the money (altair_fyers_quotes --option-chain).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import functools
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, IST, ist_now, log, tool  # noqa: E402

import nse_eod as eod  # noqa: E402  (sets the NSE cache path and imports research/oi)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import engine  # noqa: E402
import itm_orders  # noqa: E402
import live  # noqa: E402
import positioning as pz  # noqa: E402
import trade_idea  # noqa: E402
import uses  # noqa: E402

LIVE_JSON = ROOT / "data" / "live" / "oi_monitor" / "live.json"
OUT = ROOT / "data" / "research" / "oi" / "live"
FORECASTS = OUT / "forecasts.csv"
TESTED = ROOT / "research" / "oi" / "results" / "live_forecast_test.csv"
TESTED_FYERS = TESTED.with_name("live_fyers_test.csv")     # the longer one, on FYERS's OI history
FC_COLS = ["day", "symbol", "t", "made", "F", "W", "D", "spot", "spot_after", "move", "hit"]
ENGINE_HISTORY = OUT / "engine_history.csv"
TRADE_LOG = OUT / "trade_ideas.csv"
ORDER_LOG = OUT / "itm_orders.csv"
MASTER = ROOT / "data" / "live" / "fyers_masters" / "NSE_FO.csv"
USES = OUT / "uses.json"
# FYERS minutes with OI, a folder a day: the daily save, and the history fetched on 2026-12-22.
CHAINS = [ROOT / "data" / "store" / "fyers_chain", ROOT / "data" / "store" / "fyers_oi" / "chain"]
HIST_COLS = ["day", "underlying", "pcr_close", "pcr_strikes", "rv15_mean", "rv15_p90"]
# Prior sessions' 1m / 1d candles for the engine's trend and levels: the FYERS store, the decoded
# tape bars, then the altair-data clone (the first root that has a day wins).
HIST_ROOTS = [ROOT / "data" / "store" / "fyers", ROOT / "data" / "store" / "tape_bars", Path("/srv/altair-data/candles")]
_hist_cache: dict[tuple[str, str], dict] = {}
START, STOP = dt.time(9, 15, 30), dt.time(15, 31, 30)


def scratch() -> Path:
    shm = Path("/dev/shm")
    base = shm if shm.is_dir() and os.access(shm, os.W_OK) else Path(tempfile.gettempdir())
    return base / f"altair-oi-live-{os.getuid() if hasattr(os, 'getuid') else 0}"


def decode(day: dt.date, root: Path) -> tuple[Path, Path] | None:
    """Today's tapes -> root/data/store/ticks/<day>/{bars,vol,chain_iv,depth,flow}_1m.csv (read-only to
    the tapes). Returns the bars and chain paths; the rest sit beside them (siblings())."""
    tapes = ROOT / "data" / "store" / "tapes" / day.isoformat()
    if not any(tapes.glob("*.tape")):
        return None
    cmd = [str(tool("altair_store")), "decode", "--day", day.isoformat(), "--tapes", str(tapes), "--root", str(root)]
    if shutil.which("ionice"):
        cmd = ["ionice", "-c3"] + cmd
    if shutil.which("nice"):
        cmd = ["nice", "-n", "19"] + cmd
    # The whole day's tape each pass: ~2 GB by the close, about a minute at nice 19. 55 s timed
    # out every pass after ~14:10 on 2026-12-21; four minutes leaves room to the close.
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=240)
    out = root / "data" / "store" / "ticks" / day.isoformat()
    if r.returncode != 0 or not (out / "bars_1m.csv").is_file():
        log("oi_live", "WARN", f"decode {day} exit {r.returncode}: {(r.stdout + r.stderr)[-300:]}")
        return None
    return out / "bars_1m.csv", out / "chain_iv_1m.csv"


def siblings(bars: Path) -> dict[str, pd.DataFrame | None]:
    """The decoder's other minute files next to bars_1m.csv: vol_1m, depth_1m, flow_1m (None if absent)."""
    out = {}
    for name in ("vol", "depth", "flow"):
        p = Path(bars).parent / f"{name}_1m.csv"
        try:
            out[name] = pd.read_csv(p, low_memory=False) if p.is_file() else None
        except (OSError, ValueError, pd.errors.ParserError):
            out[name] = None
    return out


def engine_hist(day: dt.date, underlying: str) -> dict:
    """Prior sessions' candles, read once a day (they do not change during the session)."""
    key = (day.isoformat(), underlying)
    if key not in _hist_cache:
        _hist_cache[key] = engine.load_hist(day, underlying, HIST_ROOTS)
    return _hist_cache[key]


def add_history(rows: list[dict], path: Path = ENGINE_HISTORY) -> int:
    """Insert or replace each (day, underlying) row of engine_history.csv; atomic write."""
    rows = [r for r in rows if r]
    if not rows:
        return 0
    old = engine.load_history(path)
    new = pd.DataFrame(rows, columns=HIST_COLS)
    if old is not None and len(old):
        keys = set(zip(new.day, new.underlying))
        old = old[[(d, u) not in keys for d, u in zip(old.day.astype(str), old.underlying.astype(str))]]
        new = pd.concat([old.reindex(columns=HIST_COLS), new])
    new = new.sort_values(["day", "underlying"]).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    new.to_csv(tmp, index=False, float_format="%.6g")
    tmp.replace(path)
    return len(rows)


def backfill_history(ticks: Path, today: dt.date) -> int:
    """engine_history.csv rows for every decoded day before `today` in data/store/ticks/<day>/."""
    rows = []
    for d in sorted(p for p in ticks.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]") if p.is_dir()):
        day = dt.date.fromisoformat(d.name)
        if day >= today or not (d / "bars_1m.csv").is_file():
            continue
        b = pd.read_csv(d / "bars_1m.csv", low_memory=False)
        c = pd.read_csv(d / "chain_iv_1m.csv", low_memory=False) if (d / "chain_iv_1m.csv").is_file() else None
        m = live.load_minutes(b, c, day)
        vol = siblings(d / "bars_1m.csv")["vol"]
        for u in live.INDEX_OF:
            rows.append(engine.history_row(day, u, m, vol))
    return add_history(rows)


def open_refs(book: pz.TrappedBook | None, m: pd.DataFrame) -> dict[str, tuple[float, float]]:
    """{symbol: (OI, close)} at the NSE book's last close (nse_book: the last weekday before today
    with a file), for every option and future in the minutes: the engine's "open" snapshot when the
    tape has no pre-open row for a contract."""
    if book is None or m is None or not len(m) or not {"fyers", "kind", "underlying", "expiry", "strike"} <= set(m):
        return {}
    out = {}
    for sym, g in m.groupby("fyers", sort=False):
        r0 = g.iloc[0]
        kind = str(r0.kind)
        if kind not in ("call", "put", "future"):
            continue
        right = {"call": "CE", "put": "PE"}.get(kind, "XX")
        k = float(r0.strike) if kind != "future" and np.isfinite(float(r0.strike)) else 0.0
        p = book.book.get((str(r0.underlying), str(r0.expiry), k, right))
        if p is not None and np.isfinite(p.oi) and p.oi >= 0:
            out[str(sym)] = (float(p.oi), float(p.last))
    return out


def nse_book(day: dt.date) -> pz.TrappedBook | None:
    """Entry prices of the OI open before `day`, from the NSE end-of-day cache (ops/linux/nse_eod.py)."""
    book, n = pz.TrappedBook(), 0
    for d in eod.weekdays_back(day - dt.timedelta(days=1), eod.WARMUP):
        rows = eod.nse_rows(d)
        if rows is not None:
            book.update(rows)
            book.day = d                      # the close its OI is from (shown with the engine's open)
            n += 1
    return book if n else None


def last_eod(day: dt.date) -> tuple[pd.DataFrame, dt.date] | tuple[None, None]:
    """The NSE file of the session before `day` (the newest cached within a week): the trade idea's
    strikes, implied vol and contract come from it."""
    for d in reversed(eod.weekdays_back(day - dt.timedelta(days=1), 5)):
        rows = eod.nse_rows(d)
        if rows is not None:
            return rows, d
    return None, None


_master_cache: dict[tuple[str, str, str, float], str] = {}


def option_symbol(underlying: str, expiry: str, right: str, strike: float) -> str | None:
    """The FYERS symbol of one option, from FYERS's own contract list (instruments/fyers_master.hpp has
    its columns): 8 expiry in epoch seconds, 9 symbol, 13 underlying, 15 strike in rupees, 16 CE / PE."""
    if not _master_cache and MASTER.is_file():
        with open(MASTER, newline="") as f:
            for r in csv.reader(f):
                if len(r) == 21 and r[13] in live.INDEX_OF and r[16] in ("CE", "PE") and r[8].isdigit():
                    e = dt.datetime.fromtimestamp(int(r[8]), IST).date().isoformat()
                    _master_cache[(r[13], e, r[16], float(r[15]))] = r[9]
    return _master_cache.get((underlying, expiry, right, float(strike)))


def fyers_minutes(day: dt.date, underlying: str, expiry: str, right: str, strike: float) -> tuple[str, pd.DataFrame] | None:
    """The day's FYERS minutes of an option the feed does not carry (the feed holds the strikes near the
    money; a 1-sd BANKNIFTY strike is further out). Read-only; at most one request a leg and pass."""
    sym, exe = option_symbol(underlying, expiry, right, strike), tool("altair_fyers_history")
    if sym is None or not exe.is_file():
        return None
    out = scratch() / f"leg_{underlying}_{right}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        r = subprocess.run([str(exe), "--symbol", sym, "--resolution", "1", "--from", day.isoformat(), "--to", day.isoformat(),
                            "--out", str(out), "--force", "--go"], cwd=ROOT, capture_output=True, text=True, timeout=10)
        if r.returncode != 0:
            log("oi_live", "WARN", f"{sym} minutes: {(r.stdout + r.stderr).strip()[-200:]}")
            return None
        b = pd.read_csv(out)
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        log_line(f"{sym} minutes", e)
        return None
    b["t"] = pd.to_datetime(b["time"].astype(str).str.slice(0, 19))
    return sym, b


def trade_ideas(views: list[dict], day: dt.date, m: pd.DataFrame, now: pd.Timestamp | None, made: str, log: bool,
                fetch=None) -> None:
    """Each index's trade idea under its view's "trade" key; a finished one goes to TRADE_LOG when
    log. An idea that cannot be worked out must not cost the pass."""
    try:
        picks = trade_idea.picks().get("picks", {})
        rows, eday = last_eod(day)
        hol = trade_idea.holidays()
    except Exception as e:  # noqa: BLE001
        log_line("trade ideas", e)
        return
    for v in views:
        u = v["symbol"]
        try:
            t = trade_idea.idea(day, u, m, rows, eday, picks.get(u), hol, now, fetch)
            if log and t.get("state") == "done":
                trade_idea.log_done(TRADE_LOG, day, u, t, made)
            t["record"] = trade_idea.record(TRADE_LOG, u, day, t.get("rule"))
            v["trade"] = t
        except Exception as e:  # noqa: BLE001
            log_line(f"trade idea {u}", e)
            v["trade"] = None


def big_orders(views: list[dict], day: dt.date, m: pd.DataFrame, now: pd.Timestamp | None, made: str, log: bool) -> list[dict]:
    """The session's big new positions in in-the-money options (research/oi/itm_orders.py): each index's newest three in front of
    its "reading" line, and all written to ORDER_LOG when log. Returns the alerts for every page: more bought than sold, their half hour still
    running. Its failure must not cost the pass."""
    out = []
    try:
        proof = itm_orders.tested()
    except Exception as e:  # noqa: BLE001
        log_line("big orders: the test's record", e)
        proof = {}
    for v in views:
        u = v["symbol"]
        try:
            orders = itm_orders.today(day, u, m, now)
            rows = itm_orders.log_orders(ORDER_LOG, day, u, orders, made) if log else itm_orders.read_log(ORDER_LOG)
            lines = [itm_orders.said(e) for e in orders[:-4:-1]] + [f"{len(orders) - 3} earlier"] * (len(orders) > 3)
            v["reading"] = "; ".join(lines + [v["reading"]] * bool(v.get("reading")))
            out += [itm_orders.alert(day, u, e, proof.get(u), itm_orders.record(rows, u)) for e in orders if e["follow"] and not e["done"]]
        except Exception as e:  # noqa: BLE001
            log_line(f"big orders {u}", e)
    return sorted(out, key=lambda a: a["until"])


def carried_split(day: dt.date) -> dict[str, dict[str, uses.State]] | None:
    """{index: {expiry: how the OI open at the last close before `day` is split}}: the saved split, taken over
    every session since that FYERS's minutes are saved for. None when it is not known."""
    old = json.loads(USES.read_text()) if USES.is_file() else {"through": "", "books": {u: {} for u in live.INDEX_OF}}
    if old["through"] >= day.isoformat():
        return None                           # a replay of an earlier day
    through, books = old["through"], old["books"]
    days = sorted({p.name for root in CHAINS if root.is_dir() for p in root.glob("[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]")})
    for d in (d for d in days if through < d < day.isoformat()):
        got = {u: next((g for root in CHAINS if (g := uses.read_day(root / d, u)) is not None), None) for u in books}
        if None in got.values():
            continue
        for u, g in got.items():
            uses.roll_day(books[u], dt.date.fromisoformat(d), *g)
        through = d
    if through != old["through"]:
        USES.parent.mkdir(parents=True, exist_ok=True)
        tmp = USES.with_suffix(".part")
        tmp.write_text(json.dumps({"through": through, "books": books}))
        tmp.replace(USES)
        log("oi_live", "INFO", f"OI uses: split of the OI open at the close of {through}")
    return books if through else None


_far_ok = True


def far_strikes(day: dt.date, minute: int) -> pd.DataFrame | None:
    """OI and price of every strike within 50 of the money, nearest expiry, at each pass so far: FYERS's option
    chain now, added to the day's file in the scratch folder (a restart keeps the earlier passes)."""
    global _far_ok
    path, got = scratch() / f"far_{day}.csv", scratch() / "option_chain.json"
    if day != ist_now().date():               # the chain is today's
        return pd.read_csv(path) if path.is_file() else None
    path.parent.mkdir(parents=True, exist_ok=True)
    for old in set(path.parent.glob("far_*.csv")) - {path}:
        old.unlink()
    try:
        r = subprocess.run([str(tool("altair_fyers_quotes")), "--option-chain", ",".join(live.INDEX_OF.values()), "--out", str(got),
                            "--go"], cwd=ROOT, capture_output=True, text=True, timeout=15)
        if r.returncode != 0:
            raise RuntimeError((r.stdout + r.stderr).strip()[-200:])
        rows = chain_rows(json.loads(got.read_text()), minute)
        rows.to_csv(path, mode="a", header=not path.is_file(), index=False)
        _far_ok = True
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.TimeoutExpired) as e:
        if _far_ok:                           # once, not every minute
            log_line("option chain (strikes beyond the feed)", e)
        _far_ok = False
    return pd.read_csv(path) if path.is_file() else None


def chain_rows(j: dict, minute: int) -> pd.DataFrame:
    """The option rows of altair_fyers_quotes --option-chain's file, one response an index in INDEX_OF's order."""
    rows = []
    for u, r in zip(live.INDEX_OF, j["responses"]):
        for o in ((r.get("body") or {}).get("data") or {}).get("optionsChain") or []:
            if o.get("option_type") in ("CE", "PE") and o.get("oi") is not None:
                rows.append({"minute": minute, "underlying": u, "symbol": o["symbol"], "right": o["option_type"],
                             "strike": float(o["strike_price"]), "oi": float(o["oi"]), "prev_oi": o.get("prev_oi"),
                             "px": o.get("ltp"), "prev_close": (o.get("ltp") or 0) - (o.get("ltpch") or 0)})
    if not rows:
        raise ValueError("no option rows")
    return pd.DataFrame(rows)


def split_or_none(day: dt.date) -> dict | None:
    try:
        return carried_split(day)
    except Exception as e:  # noqa: BLE001
        log_line("carried OI split", e)
        return None


def oi_uses(views: list[dict], ld: live.LiveDay, split: dict | None, far: pd.DataFrame | None) -> None:
    """What each index's OI is used for, under its view's "uses" key; its failure must not cost the pass."""
    for v in views:
        u, exp = v["symbol"], v.get("expiry")
        try:
            more = {}
            for sym, g in (far[far.underlying == u].groupby("symbol") if far is not None else ()):
                r = g.iloc[0]
                if sym == option_symbol(u, exp, r.right, r.strike):
                    more[uses.key(r.right, r.strike)] = uses.Far(float(r.prev_oi), float(r.prev_close), list(g.minute), list(g.oi),
                                                                 list(g.px))
            v["uses"] = uses.view(ld, u, (split[u].get(exp, {}) if split is not None else None), more)
        except Exception as e:  # noqa: BLE001
            log_line(f"OI uses {u}", e)
            v["uses"] = None


def log_line(what: str, e: Exception) -> None:
    log("oi_live", "WARN", f"{what}: {type(e).__name__}: {e}")


def pre_open(day: dt.date) -> dict | None:
    """Before 09:15: the day's trade ideas alone. The strikes follow from the last pre-open price, so
    they are on screen before the sale at 09:16; the first full pass replaces this file."""
    as_of = ist_now()
    got = decode(day, scratch())
    if got is None:
        return None
    m = live.load_minutes(pd.read_csv(got[0], low_memory=False), None, day)
    made = as_of.isoformat(timespec="seconds")
    views = [{"symbol": u, "time": f"{as_of:%H:%M}", "groups": [], "strikes": [], "forecast": {}} for u in live.INDEX_OF]
    trade_ideas(views, day, m, pd.Timestamp(as_of.replace(tzinfo=None)), made, log=False)
    out = clean({"day": day.isoformat(), "made": made, "pre_open": True, "source": "tape", "indices": views})
    write_live(out)
    return out


def write_live(out: dict) -> None:
    LIVE_JSON.parent.mkdir(parents=True, exist_ok=True)
    tmp = LIVE_JSON.with_suffix(".part")
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(LIVE_JSON)


def tested() -> dict:
    """The direction call's test, {symbol: {...}} for the tab: on FYERS's OI history (study_live_fyers.py, its
    test B is the whole call) once that has run, else on the recorded days (study_live.py)."""
    if TESTED_FYERS.is_file():
        t = pd.read_csv(TESTED_FYERS)
        t = t[t.test == "B"]
    elif TESTED.is_file():
        t = pd.read_csv(TESTED)
    else:
        return {}
    out = {}
    for s in live.INDEX_OF:
        d = t[(t.symbol == s) & (t.rule == "D")]
        up = t[(t.symbol == s) & (t.rule == "always up")]
        if len(d):
            r = d.iloc[0]
            out[s] = {"days": int(r.days), "n": int(r.n), "hit": float(r.hit_rate), "holm_p": float(r.holm_p),
                      "passes": bool(r.passes) if str(r.passes) in ("True", "False") else False,
                      "always_up": float(up.iloc[0].hit_rate) if len(up) else None}
    return out


def read_forecasts() -> list[dict]:
    if not FORECASTS.is_file():
        return []
    with open(FORECASTS, newline="") as f:
        return list(csv.DictReader(f))


def log_forecasts(rows: list[dict], made: str) -> list[dict]:
    """Add forecasts not yet logged (keyed day, symbol, time); fill outcomes once known."""
    old = read_forecasts()
    have = {(r["day"], r["symbol"], r["t"]): r for r in old}
    fmt = lambda v: "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else (f"{v:.2f}" if isinstance(v, float) else str(v))  # noqa: E731
    for f in rows:
        k = (f["day"], f["symbol"], f["t"])
        r = have.get(k)
        if r is None:
            r = {"day": f["day"], "symbol": f["symbol"], "t": f["t"], "made": made, "F": fmt(f["F"]), "W": fmt(f["W"]),
                 "D": fmt(f["D"]), "spot": fmt(f["spot"]), "spot_after": "", "move": "", "hit": ""}
            have[k] = r
            old.append(r)
        if r["move"] == "" and f.get("move") is not None and np.isfinite(f["move"]):
            r["spot_after"], r["move"] = fmt(f["spot_after"]), fmt(f["move"])
            d = r["D"]
            r["hit"] = "" if d in ("", "0") or f["move"] == 0 else ("1" if np.sign(f["move"]) == int(d) else "0")
    old.sort(key=lambda r: (r["day"], r["symbol"], r["t"]))
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = FORECASTS.with_suffix(".part")
    with open(tmp, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=FC_COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(old)
    tmp.replace(FORECASTS)
    return old


def record(rows: list[dict], sym: str, day: str) -> dict:
    """Live hit rate of D: today and since the first live day."""
    def rate(rs):
        sc = [r for r in rs if r["symbol"] == sym and r["hit"] in ("0", "1")]
        return {"n": len(sc), "hits": sum(r["hit"] == "1" for r in sc)}
    return {"today": rate([r for r in rows if r["day"] == day]), "all": rate(rows),
            "since": min((r["day"] for r in rows if r["symbol"] == sym), default=day),
            "calls": [{"t": r["t"], "D": r["D"], "move": r["move"], "hit": r["hit"]} for r in rows if r["day"] == day and r["symbol"] == sym]}


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, (pd.Timestamp, dt.datetime, dt.date)):
        return x.isoformat()
    return x


def one_pass(day: dt.date, book, bars: Path | None, chain: Path | None, go: bool, final: bool = False,
             split: dict | None = None) -> dict | None:
    """One minute's view. A replay (bars given) writes data/research/oi/live/replay/<day>.json and
    leaves live.json and the live forecast log alone."""
    replay = bars is not None
    as_of = None
    if bars is None:
        as_of = ist_now()    # the tape holds every tick to here: the tab's base for its own ticks
        got = decode(day, scratch())
        if got is None:
            return None
        bars, chain = got
    b = pd.read_csv(bars, low_memory=False)
    c = pd.read_csv(chain, low_memory=False) if chain is not None and Path(chain).is_file() else None
    side = siblings(Path(bars))
    m = live.load_minutes(b, c, day, side["flow"])
    ld = live.LiveDay(day, book).run(m)
    made = ist_now().isoformat(timespec="seconds")
    fc = []
    views = []
    for u in live.INDEX_OF:
        if not ld.contracts(u)[0] and u not in ld.idx and live.INDEX_OF[u] not in ld.idx:
            continue
        views.append(ld.view(u))
        fc += live.day_forecasts(ld, u)
    if go and not replay:
        logged = log_forecasts(fc, made)
    else:
        logged = [{"day": f["day"], "symbol": f["symbol"], "t": f["t"], "D": "" if f["D"] is None else str(f["D"]),
                   "move": "" if not np.isfinite(f["move"]) else f"{f['move']:.2f}",
                   "hit": "" if f["D"] in (None, 0) or not np.isfinite(f["move"]) or f["move"] == 0
                   else ("1" if np.sign(f["move"]) == f["D"] else "0")} for f in fc]
    tst = tested()
    for v in views:
        v["forecast"]["tested"] = tst.get(v["symbol"])
        v["forecast"]["live"] = record(logged, v["symbol"], day.isoformat())
    # The unified engine on the same minutes (its own failure must not cost the pass).
    history = engine.load_history(ENGINE_HISTORY)
    cfg = engine.load_config()
    wall = pd.Timestamp(as_of.replace(tzinfo=None)) if as_of is not None else None
    hrows = []
    opens = open_refs(book, m)
    open_day = getattr(book, "day", None)
    for v in views:
        u = v["symbol"]
        try:
            v["engine"] = engine.reading(day, u, m, c, side["vol"], side["depth"], side["flow"], engine_hist(day, u),
                                         history, wall, cfg, opens,
                                         open_day.isoformat() if open_day is not None else None)
            if final and not replay:
                hrows.append(engine.history_row(day, u, m, side["vol"]))
        except Exception as e:  # noqa: BLE001
            log_line(f"engine {u}", e)
            v["engine"] = None
    trade_ideas(views, day, m, wall, made, log=go and not replay,
                fetch=None if replay else functools.partial(fyers_minutes, day))
    alerts = big_orders(views, day, m, wall, made, log=go and not replay)
    minute = int((ld.now - pd.Timestamp(day)) / live.MIN) - (9 * 60 + 15)
    oi_uses(views, ld, split, far_strikes(day, minute) if go and not replay else None)
    if go and hrows:
        add_history(hrows)
    out = clean({"day": day.isoformat(), "made": made, "data_to": ld.now.isoformat(),
                 "as_of": as_of.replace(tzinfo=None).isoformat(timespec="seconds") if as_of is not None else None,
                 "source": "tape",
                 "nse_book": book is not None, "status": "Inferred from tick OI, trades and IV; information only.",
                 "alerts": alerts, "indices": views})
    if go and replay:
        dst = OUT / "replay" / f"{day.isoformat()}.json"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(json.dumps(out, indent=1))
    elif go:
        write_live(out)
        if final:
            dst = OUT / f"{day:%Y}" / f"{day.isoformat()}.json"
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(json.dumps(out, indent=1))
    return out


def summary_line(out: dict) -> str:
    parts = []
    for v in out.get("indices", []):
        f = v.get("forecast") or {}
        d = {1: "up", -1: "down", 0: "no call"}.get(f.get("D"), "-")
        e = (v.get("engine") or {}).get("score") or {}
        eng = f" | engine: {e.get('label')} ({e.get('value')})" if e else ""
        t = v.get("trade") or {}
        idea = " + ".join(f"{g['strike']:g} {g['right']}" for g in t.get("legs", []))
        net = f" {t['net']:+,.0f}" if t.get("net") is not None else ""
        parts.append(f"{v['symbol']} {v.get('spot')} {v.get('reading') or ''} | 30m: {d}{eng} | sell {idea or '-'}: {t.get('state')}{net}")
    return " || ".join(parts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--once", action="store_true", help="one pass now, then exit")
    ap.add_argument("--day", default="")
    ap.add_argument("--bars", default="", help="a decoded bars_1m.csv instead of today's tape")
    ap.add_argument("--chain", default="", help="its chain_iv_1m.csv")
    ap.add_argument("--no-book", action="store_true", help="skip the NSE book (OI before today at yesterday's close)")
    ap.add_argument("--backfill-history", action="store_true",
                    help="write engine_history.csv rows for every decoded day in data/store/ticks/, then exit")
    a = ap.parse_args(argv)
    day = dt.date.fromisoformat(a.day) if a.day else ist_now().date()
    if a.backfill_history:
        if not a.go:
            print(f"would add a row per index for each day in {ROOT}/data/store/ticks/ before {day} to {ENGINE_HISTORY}")
            return 0
        n = backfill_history(ROOT / "data" / "store" / "ticks", day)
        log("oi_live", "INFO", f"engine history: {n} rows -> {ENGINE_HISTORY}")
        return 0
    bars = Path(a.bars) if a.bars else None
    chain = Path(a.chain) if a.chain else None
    if not a.go:
        print(f"would decode {ROOT}/data/store/tapes/{day} into {scratch()} each minute 09:15-15:31 IST "
              f"(or read {bars}), and write {LIVE_JSON}, {FORECASTS}, {OUT}/{day:%Y}/{day}.json")
        return 0
    if bars is None and np.datetime64(day) in trade_idea.holidays():
        log("oi_live", "INFO", f"OI live {day}: market holiday, the last session stays on the tab")
        return 0
    book = None if a.no_book else nse_book(day)
    if bars is not None or a.once:
        out = one_pass(day, book, bars, chain, True, split=split_or_none(day))
        if out is None:
            log("oi_live", "WARN", f"{day}: no tape or bars yet")
            return 1
        log("oi_live", "INFO", "OI live " + summary_line(out))
        return 0
    log("oi_live", "INFO", f"OI live {day}: start (NSE book {'yes' if book else 'no'})")
    last_log = 0.0
    if dt.time.fromisoformat(trade_idea.OPEN_KNOWN) <= ist_now().time() < START:
        try:
            out = pre_open(day)
            if out is not None:
                log("oi_live", "INFO", "OI live before the open: " + summary_line(out))
        except Exception as e:  # noqa: BLE001
            log_line("pre-open pass", e)
    split = split_or_none(day)
    while True:
        now = ist_now()
        if now.date() != day or now.time() > STOP:
            break
        if now.time() >= START:
            try:
                out = one_pass(day, book, None, None, True, final=ist_now().time() >= dt.time(15, 30, 30), split=split)
                if out is not None and time.time() - last_log > 900:
                    log("oi_live", "INFO", "OI live " + summary_line(out))
                    last_log = time.time()
            except Exception as e:    # noqa: BLE001  (one bad minute must not stop the day)
                log("oi_live", "WARN", f"pass failed: {type(e).__name__}: {e}")
        # The next minute's pass; at once when this one ran past it (a long tape late in the day).
        nxt = (now + dt.timedelta(minutes=1)).replace(second=5, microsecond=0)
        if ist_now().time() < START:
            nxt = dt.datetime.combine(day, START, tzinfo=IST)
        time.sleep(max(1.0, (nxt - ist_now()).total_seconds()))
    try:
        one_pass(day, book, None, None, True, final=True, split=split)
    except Exception as e:  # noqa: BLE001
        log("oi_live", "WARN", f"final pass failed: {type(e).__name__}: {e}")
    log("oi_live", "INFO", f"OI live {day}: done")
    return 0


if __name__ == "__main__":
    sys.exit(main())
