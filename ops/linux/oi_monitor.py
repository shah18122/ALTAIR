#!/usr/bin/env python3
"""ops/linux/oi_monitor.py -- who is positioned where: participants, OI build-up, trapped traders.

Once a day per source, for NIFTY and BANKNIFTY (maths in research/oi/positioning.py):

  participants   FII / DII / Pro / Client long and short in index futures, calls, puts
                 (NSE participant-wise OI, out after ~18:00)
  build-up       near future and every strike +/- 5 % of spot: price change x OI change
                 -> long build-up / short build-up / short covering / long unwinding
  PCR, max pain, OI walls (most put OI = support, most call OI = resistance)
  trapped        OI-weighted entry price of open interest vs today's price: option writers
                 under water, futures longs/shorts under water (Rs)
  inferred       intraday share and hedged share per participant, straddle pairs, abnormal flags
  history        what followed each of today's conditions in 2019-2026 (research/oi/study_events.py)

Sources: FYERS first (the recorder's 1-minute bars of the day: near-ATM strikes only, so PCR
and walls are partial and nothing is "trapped" yet), replaced by the NSE end-of-day files (full
chain, allowed "if needed" since 2026-12-10) once NSE publishes them in the evening.

    ops/linux/oi_monitor.py                 # dry run: what it would read and write
    ops/linux/oi_monitor.py --go            # today (or the last weekday) -> files below
    ops/linux/oi_monitor.py --day 2026-12-16 --go

WRITES
    data/research/oi/<yyyy>/<day>.json   the day (the desktop's OI tab reads the newest)
    data/live/oi_monitor/latest.json     copy of the newest day
    data/research/oi/findings.csv        one row per index per day (Smit: findings daily)
NSE files are cached in data/store/nse_oi/ (research/oi/fetch_nse.py format).

The pre-registered test (research/oi/HYPOTHESES.md, RESULTS.md) decides whether any of this
may steer a trade; until something passes it is information only, and the JSON says so.
Read-only to the market: no orders, no FYERS calls. Light (seconds), safe in market hours.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from altair_ops import ROOT, ist_now, log  # noqa: E402

os.environ.setdefault("ALTAIR_OI_CACHE", str(ROOT / "data" / "store" / "nse_oi"))
sys.path.insert(0, str(ROOT / "research" / "oi"))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fetch_nse  # noqa: E402
import positioning as pz  # noqa: E402

OUT = ROOT / "data" / "research" / "oi"
LIVE = ROOT / "data" / "live" / "oi_monitor"
CACHE = fetch_nse.CACHE
INDEXES = ("NIFTY", "BANKNIFTY")
WARMUP = 80            # weekdays of NSE history for the trapped book and the 60-day PCR median
RESULTS = ROOT / "research" / "oi" / "RESULTS.md"
DATA_REPO = Path(os.environ.get("ALTAIR_DATA_REPO", "/srv/altair-data"))   # the altair-data clone
FINDINGS_COLS = ["day", "symbol", "source", "spot", "expiry", "fut_build", "fut_doi", "pcr", "pcr_prev", "max_pain",
                 "put_wall", "call_wall", "trap_ce_cr", "trap_pe_cr", "trap_long_cr", "trap_short_cr",
                 "fii_fut_net", "fii_fut_net_chg", "client_fut_net", "pro_fut_net", "dii_fut_net",
                 "F1", "O1", "O3", "O4", "T1", "T2", "reading"]


def weekdays_back(day: dt.date, n: int) -> list[dt.date]:
    out, d = [], day
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return out[::-1]


def nse_rows(day: dt.date) -> pd.DataFrame | None:
    f = CACHE / "fo" / f"{day:%Y}" / f"{day.isoformat()}.csv.gz"
    if not f.is_file():
        return None
    d = pd.read_csv(f)
    d["expiry"] = d.expiry.astype(str)
    return d


def participant_of_raw(day: dt.date):
    f = CACHE / "participant" / f"{day:%Y}" / f"fao_participant_oi_{day:%d%m%Y}.csv"
    try:
        return pz.participant(f) if f.is_file() else None
    except (ValueError, KeyError):
        return None


def participant_of(day: dt.date):
    f = CACHE / "participant" / f"{day:%Y}" / f"fao_participant_oi_{day:%d%m%Y}.csv"
    try:
        return pz.participant_view(pz.participant(f)) if f.is_file() else None
    except (ValueError, KeyError):
        return None


def participant_vol_of(day: dt.date):
    f = CACHE / "participant_vol" / f"{day:%Y}" / f"fao_participant_vol_{day:%d%m%Y}.csv"
    try:
        return pz.participant(f) if f.is_file() else None
    except (ValueError, KeyError):
        return None


FLAG_NAMES = {"A1": "Pro+Client option churn", "A2": "intraday share", "A3": "FII futures change",
              "A4": "FII hedged share", "A5": "fresh OI", "A6": "straddle pairs"}


def flow_values(d: dt.date, rows, prev_rows, o, o_prev, v) -> dict:
    """x1..x6 of research/oi/HYPOTHESES_FLOWS.md for one day: {'x1'.., 'NIFTY': {'x5', 'x6'}, ...}."""
    out: dict = {}
    if o is not None and o_prev is not None and v is not None:
        vw = pz.participant_view(o)
        out.update({"x1": pz.churn(o, v, ("Pro", "Client")), "x2": pz.intraday_share(o, o_prev, v),
                    "x3": vw["FII"]["fut_net"] - pz.participant_view(o_prev)["FII"]["fut_net"],
                    "x4": pz.hedged_share(vw["FII"])})
    for sym in INDEXES:
        r = rows[rows.symbol == sym]
        ex = pz.near_expiry(r, d)
        if ex and prev_rows is not None:
            ch, pch = pz.chain(r, ex), pz.chain(prev_rows[prev_rows.symbol == sym], ex)
            out[sym] = {"x5": pz.fresh_oi(ch, pch), "x6": pz.straddle_pair_share(pz.strike_changes(ch, pch))}
    return out


def fyers_rows(day: dt.date) -> pd.DataFrame | None:
    """The recorder's decoded 1-minute bars -> end-of-day rows in the NSE column layout."""
    for f in (ROOT / "data" / "store" / "ticks" / day.isoformat() / "bars_1m.csv",
              DATA_REPO / "bars" / f"{day:%Y}" / f"{day.isoformat()}.csv.gz"):
        if f.is_file():
            b = pd.read_csv(f)
            break
    else:
        return None
    b = b[b.underlying.isin(INDEXES) & b.kind.isin(["call", "put", "future"])].sort_values("time")
    if b.empty:
        return None
    g = b.groupby("fyers")
    last = g.tail(1).set_index("fyers")
    out = pd.DataFrame({
        "day": day.isoformat(), "instrument": np.where(last.kind == "future", "FUTIDX", "OPTIDX"),
        "symbol": last.underlying, "expiry": last.expiry.astype(str),
        "strike": last.strike.fillna(0).astype(float),
        "right": last.kind.map({"call": "CE", "put": "PE", "future": "XX"}),
        "close": last.close, "settle": last.close, "contracts": g.volume.sum().reindex(last.index),
        "oi": g.oi.apply(lambda s: s.dropna().iloc[-1] if s.notna().any() else np.nan).reindex(last.index),
    })
    return out.dropna(subset=["oi"]).reset_index(drop=True)


def fyers_spot(day: dt.date, sym: str) -> float:
    name = {"NIFTY": "nifty", "BANKNIFTY": "banknifty"}[sym]
    for f in (ROOT / "data" / "store" / "fyers" / "spot" / name / "1d" / f"{day.isoformat()}.csv",
              DATA_REPO / "candles" / "spot" / name / "1d" / f"{day.isoformat()}.csv"):
        if f.is_file():
            x = pd.read_csv(f)
            if len(x):
                return float(x.close.iloc[-1])
    return math.nan


def clean(x):
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else round(float(x), 4)
    if isinstance(x, np.integer):
        return int(x)
    return x


def reading(s: dict) -> str:
    """One short line a person can read: what was built and who is hurting."""
    parts = []
    f = s.get("future")
    if f and f["build"] != pz.FLAT:
        parts.append(f"futures {f['build']}")
    p, pp = s.get("pcr"), s.get("pcr_prev")
    if p is not None and np.isfinite(p):
        parts.append(f"PCR {p:.2f}" + (f" ({'up' if p > pp else 'down'})" if pp is not None and np.isfinite(pp) and p != pp else ""))
    if s.get("put_wall") and s.get("call_wall") and np.isfinite(s["put_wall"]) and np.isfinite(s["call_wall"]):
        parts.append(f"range {s['put_wall']:.0f}-{s['call_wall']:.0f}")
    to = s.get("trapped_options") or {}
    if to.get("ce_rs", 0) + to.get("pe_rs", 0) > 0:
        side = "call" if to["ce_rs"] > to["pe_rs"] else "put"
        parts.append(f"{side} writers trapped")
    tf = s.get("trapped_futures") or {}
    if tf.get("long_rs", 0) + tf.get("short_rs", 0) > 0:
        parts.append(("longs" if tf["long_rs"] > tf["short_rs"] else "shorts") + " under water")
    return "; ".join(parts)


EVENTS = ROOT / "research" / "oi" / "results" / "events.csv"


def history_after(sym: str, active: list[str]) -> list[dict]:
    """research/oi/study_events.py: what followed each of today's conditions, 2019-2026 (next open
    to close of the next session). Information only: no condition passed the test."""
    if not EVENTS.is_file() or not active:
        return []
    t = pd.read_csv(EVENTS)
    t = t[(t.symbol == sym) & (t.h == 1) & t.event.isin(active)]
    return [{"event": r.event, "days": int(r.n), "mean_bp": float(r.mean_bp), "base_bp": float(r.base_bp), "up": float(r.up),
             "size": float(r.size_vs_vix), "real": bool(r.dir_real or r.size_real)} for r in t.itertuples()]


def active_events(s: dict, pv: dict | None, pv_prev: dict | None) -> list[str]:
    """Today's conditions, named as in research/oi/study_events.py."""
    sys.path.insert(0, str(ROOT / "research" / "oi"))
    import study_events as se
    out = []
    b = (s.get("future") or {}).get("build")
    if b in se.BUILD:
        out.append(se.BUILD[b])
    sg = dict(s.get("signals") or {})
    if pv and pv_prev:
        sg["P1"] = np.sign(pv["FII"]["fut_ratio"] - pv_prev["FII"]["fut_ratio"])
        sg["P3"] = -np.sign(pv["Client"]["fut_ratio"] - pv_prev["Client"]["fut_ratio"])
        sg["P4"] = np.sign(pv["FII"]["opt_net"] - pv_prev["FII"]["opt_net"])
        sg["P5"] = np.sign(pv["Pro"]["fut_net"] - pv_prev["Pro"]["fut_net"])
    med = s.get("pcr_median_60d")
    if med is not None and s.get("pcr") is not None and np.isfinite(s["pcr"]):
        sg["O2"] = np.sign(s["pcr"] - med)
    for k, (up, dn) in se.SIDES.items():
        v = sg.get(k)
        if v is not None and np.isfinite(v) and v != 0:
            out.append(up if v > 0 else dn)
    flags = s.get("flags") or {}
    on = [a for a, f in flags.items() if f.get("flag")]
    out += [se.FLAGS[a] for a in on] + (["Any abnormal flag"] if on else [])
    return out


def verdict() -> str:
    if not RESULTS.is_file():
        return "Untested: information only."
    for line in RESULTS.read_text().splitlines():
        if line.startswith("**Verdict"):
            return line.strip("* ").replace("Verdict:", "").strip()
    return "See research/oi/RESULTS.md: information only."


def run(day: dt.date, go: bool, fetch: bool) -> int:
    days = weekdays_back(day, WARMUP)
    if not go:
        print(f"would read NSE {days[0]}..{day} from {CACHE} (fetching missing) and FYERS bars of {day}; "
              f"write {OUT}/{day:%Y}/{day}.json, {LIVE}/latest.json, {OUT}/findings.csv")
        return 0
    if fetch:
        mp = CACHE / "missing.txt"
        missing = set(mp.read_text().split()) if mp.is_file() else set()
        late = ist_now().time() < dt.time(18, 0) and day == ist_now().date()
        for d in days:
            if d == day and late:
                continue                       # NSE publishes in the evening
            try:
                fetch_nse.fetch_day(d, missing if d != day else set())
            except OSError as e:
                log("oi", "WARN", f"NSE fetch {d}: {e}")
        CACHE.mkdir(parents=True, exist_ok=True)
        (CACHE / "missing.txt").write_text("\n".join(sorted(m for m in missing if m != day.isoformat())) + "\n")
    book, prev_rows, pcrs = pz.TrappedBook(), None, {s: [] for s in INDEXES}
    last_nse = None
    fhist: dict[str, list] = {}             # flow values of the days before `day`
    today_flow: dict = {}
    o_prev = None
    for d in days:
        rows = nse_rows(d)
        if rows is None:
            continue
        book.update(rows)
        o = participant_of_raw(d)
        fv = flow_values(d, rows, prev_rows, o, o_prev, participant_vol_of(d))
        if o is not None:
            o_prev = o
        if d == day:
            today_flow = fv
        else:
            for k in ("x1", "x2", "x3", "x4"):
                fhist.setdefault(k, []).append(fv.get(k, math.nan))
            for sym in INDEXES:
                for k in ("x5", "x6"):
                    fhist.setdefault(f"{sym}.{k}", []).append(fv.get(sym, {}).get(k, math.nan))
        for sym in INDEXES:
            ex = pz.near_expiry(rows[rows.symbol == sym], d)
            if ex:
                pcrs[sym].append(pz.pcr(pz.chain(rows[rows.symbol == sym], ex)))
        if d == day:
            last_nse = (rows, prev_rows)
        else:
            prev_rows = rows
    source = "nse"
    if last_nse is None:
        fr = fyers_rows(day)
        prev_f = fyers_rows(days[-2]) if len(days) > 1 else None
        if fr is None:
            log("oi", "WARN", f"{day}: neither NSE end-of-day nor FYERS bars yet")
            return 1
        rows, prev = fr, (prev_f if prev_f is not None else prev_rows)
        source = "fyers"
        book_view = pz.TrappedBook()      # FYERS covers near-ATM strikes only: no trapped estimate from it
    else:
        rows, prev = last_nse
        book_view = book
    pv, pv_prev = participant_of(day), participant_of(days[-2]) if len(days) > 1 else None
    out = {"day": day.isoformat(), "source": source, "made": ist_now().isoformat(timespec="seconds"),
           "status": verdict(), "participants": [], "indices": []}
    if pv:
        for t in pz.TYPES:
            x = pv[t]
            px = pv_prev[t] if pv_prev else None
            out["participants"].append({"type": t, "fut_long": x["fut_long"], "fut_short": x["fut_short"],
                                        "fut_net": x["fut_net"], "fut_net_chg": x["fut_net"] - px["fut_net"] if px else None,
                                        "fut_ratio": x["fut_ratio"], "opt_net": x["opt_net"],
                                        "opt_net_chg": x["opt_net"] - px["opt_net"] if px else None,
                                        "call_long": x["call_long"], "call_short": x["call_short"],
                                        "put_long": x["put_long"], "put_short": x["put_short"]})
    # Inferred participants (estimates, research/oi/HYPOTHESES_FLOWS.md): intraday share, hedged share.
    pvol, praw, praw_prev = participant_vol_of(day), participant_of_raw(day), participant_of_raw(days[-2]) if len(days) > 1 else None
    if pv and pvol and praw_prev:
        for p in out["participants"]:
            t = p["type"]
            # Below 0 = more OI left than was traded (contracts expired): no reading that day.
            for seg in ("opt", "fut"):
                v = pz.intraday_share(praw, praw_prev, pvol, (t,), seg)
                p[f"intraday_{seg}"] = v if np.isfinite(v) and v >= 0 else None
            p["hedged"] = pz.hedged_share(pv[t])
    rows_out = []
    for sym in INDEXES:
        if rows[rows.symbol == sym].empty:
            continue
        spot = fyers_spot(day, sym)
        if not np.isfinite(spot):
            u = rows.loc[rows.symbol == sym, "underlying_price"].dropna() if "underlying_price" in rows else pd.Series(dtype=float)
            fut = rows[(rows.symbol == sym) & (rows.right == "XX")].sort_values("expiry")
            spot = float(u.iloc[0]) if len(u) else float(fut.close.iloc[0]) if len(fut) else math.nan
        s = pz.snapshot(day.isoformat(), sym, rows, prev, book_view, spot)
        if source == "fyers":
            s.pop("trapped_options", None)
            s["trapped_futures"] = {}
        sg = pz.signals(s, None)
        if source == "fyers":
            sg["T1"] = sg["T2"] = math.nan
        s["signals"] = sg
        hist = [p for p in pcrs[sym][:-1] if np.isfinite(p)][-60:] if source == "nse" else []
        s["pcr_median_60d"] = float(np.median(hist)) if len(hist) >= 40 else None
        flags = {}
        for a, k in (("A1", "x1"), ("A2", "x2"), ("A3", "x3"), ("A4", "x4"), ("A5", f"{sym}.x5"), ("A6", f"{sym}.x6")):
            x = today_flow.get(k, math.nan) if "." not in k else today_flow.get(sym, {}).get(k.split(".")[1], math.nan)
            z = pz.zscore(fhist.get(k, []), x) if source == "nse" else math.nan
            flags[a] = {"name": FLAG_NAMES[a], "x": x, "z": z, "flag": bool(np.isfinite(z) and abs(z) > 2)}
        s["flags"] = flags
        try:
            s["history"] = history_after(sym, active_events(s, pv, pv_prev))
        except (ImportError, OSError, ValueError, KeyError) as e:
            log("oi", "WARN", f"event history: {e}")
            s["history"] = []
        s["reading"] = reading(s)
        ab = [f"{v['name']} z {v['z']:+.1f}" for v in flags.values() if v["flag"]]
        if ab:
            s["reading"] += ("; " if s["reading"] else "") + "abnormal: " + ", ".join(ab)
        out["indices"].append(s)
        to, tf = s.get("trapped_options") or {}, s.get("trapped_futures") or {}
        cr = lambda v: round(v / 1e7, 2) if v is not None and np.isfinite(v) else None  # noqa: E731
        fii = next((p for p in out["participants"] if p["type"] == "FII"), {})
        typ = {p["type"]: p for p in out["participants"]}
        rows_out.append({
            "day": day.isoformat(), "symbol": sym, "source": source, "spot": spot, "expiry": s.get("expiry"),
            "fut_build": (s.get("future") or {}).get("build"), "fut_doi": (s.get("future") or {}).get("doi"),
            "pcr": s.get("pcr"), "pcr_prev": s.get("pcr_prev"), "max_pain": s.get("max_pain"),
            "put_wall": s.get("put_wall"), "call_wall": s.get("call_wall"),
            "trap_ce_cr": cr(to.get("ce_rs")), "trap_pe_cr": cr(to.get("pe_rs")),
            "trap_long_cr": cr(tf.get("long_rs")), "trap_short_cr": cr(tf.get("short_rs")),
            "fii_fut_net": fii.get("fut_net"), "fii_fut_net_chg": fii.get("fut_net_chg"),
            "client_fut_net": typ.get("Client", {}).get("fut_net"), "pro_fut_net": typ.get("Pro", {}).get("fut_net"),
            "dii_fut_net": typ.get("DII", {}).get("fut_net"),
            **{k: sg.get(k) for k in ("F1", "O1", "O3", "O4", "T1", "T2")}, "reading": s["reading"]})
    out = clean(out)
    dst = OUT / f"{day:%Y}" / f"{day.isoformat()}.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(out, indent=1)
    dst.write_text(text)
    LIVE.mkdir(parents=True, exist_ok=True)
    newest = sorted(OUT.glob("*/*.json"))[-1]
    tmp = LIVE / "latest.json.part"
    tmp.write_text(newest.read_text())
    tmp.replace(LIVE / "latest.json")
    write_findings(rows_out)
    log("oi", "INFO", f"OI monitor {day} ({source}): " + " | ".join(f"{r['symbol']}: {r['reading']}" for r in rows_out))
    return 0


def write_findings(rows: list[dict]) -> None:
    f = OUT / "findings.csv"
    old = []
    if f.is_file():
        with open(f, newline="") as h:
            old = [r for r in csv.DictReader(h)]
    keys = {(r["day"], r["symbol"]) for r in rows}
    keep = [r for r in old if (r["day"], r["symbol"]) not in keys]
    fmt = lambda v: "" if v is None or (isinstance(v, float) and not np.isfinite(v)) else (f"{v:.6g}" if isinstance(v, float) else v)  # noqa: E731
    allr = keep + [{k: fmt(r.get(k)) for k in FINDINGS_COLS} for r in rows]
    allr.sort(key=lambda r: (r["day"], r["symbol"]))
    tmp = f.with_suffix(".part")
    with open(tmp, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=FINDINGS_COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(allr)
    tmp.replace(f)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", default="")
    ap.add_argument("--go", action="store_true")
    ap.add_argument("--no-fetch", action="store_true", help="use only the cached NSE files")
    a = ap.parse_args(argv)
    day = dt.date.fromisoformat(a.day) if a.day else ist_now().date()
    while day.weekday() >= 5:
        day -= dt.timedelta(days=1)
    return run(day, a.go, not a.no_fetch)


if __name__ == "__main__":
    sys.exit(main())
