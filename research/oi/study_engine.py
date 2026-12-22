"""research/oi/study_engine.py -- the unified engine's replay test (research/oi/HYPOTHESES_ENGINE.md).

Replays research/oi/engine.py on every recorded session named in the pre-registration: a reading
every 15 minutes from 09:45 with only what was known then, the score's direction against the
near-month future's move 15, 30 and 60 minutes later, beside always-up/down and momentum.

    python3 research/oi/study_engine.py --data /srv/altair-data          # bars/ chain_iv/ vol/ candles/
    python3 research/oi/study_engine.py --data D --report-only           # tests from engine_replay.csv
    python3 research/oi/study_engine.py --data D --flow                  # the order-flow test: only counts its
                                                                         # sessions until the 40th, then runs once

WRITES
    research/oi/results/engine_replay.csv   every reading: day, set, index, T, score, parts, timeframes, moves
    research/oi/results/engine_tests.csv    every test of the pre-registration
    research/oi/RESULTS_ENGINE.md           the same in words
    --flow: results/engine_flow_replay.csv, results/engine_flow_tests.csv, RESULTS_ENGINE_FLOW.md
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import engine  # noqa: E402
import live  # noqa: E402

RESULTS = HERE / "results"
TEST = ["2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13",
        "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15",
        "2026-12-16", "2026-12-17"]
DESIGN = ["2026-12-18", "2026-12-21"]
NO_TAPE = {"2026-11-10", "2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20", "2026-11-23",
           "2026-12-01"}
LAST_DESIGN = dt.date(2026, 12, 21)          # FORWARD = every later session with a tape

H = (15, 30, 60)
FIRST = (9, 45)
STEP = 15
BAND = 0.15                                  # the score's "mildly" band: below it the label is neutral
WARM_MIN = 30                                # minutes of the session's future before a reading counts
FRESH_MIN = 5                                # a price is the last bar's close only if it started this recently
COST_BP = 5.0                                # STT alone on a futures round trip since 2026-04-01
SEED, BOOT = 20261222, 10_000
FLOW_SESSIONS = 40                           # the order-flow part is tested once, on the first 40 usable sessions
FLOW_MIN = 60                                # minutes of classified trades and of book rows each future needs
ZIGZAG = {"NIFTY": 0.0025, "BANKNIFTY": 0.0035}
TFS = ("1m", "3m", "5m", "15m", "30m", "60m", "1d")
MIN = pd.Timedelta(minutes=1)


# ---- statistics -----------------------------------------------------------------------------------

def wilson(k: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return math.nan, math.nan
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def holm(ps) -> list[float]:
    """Holm step-down adjusted p values (NaN stays NaN and does not count)."""
    ps = [float(p) for p in ps]
    idx = [i for i, p in enumerate(ps) if np.isfinite(p)]
    order = sorted(idx, key=lambda i: ps[i])
    out, run, m = [math.nan] * len(ps), 0.0, len(idx)
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[i]))
        out[i] = run
    return out


def binom_greater(k: int, n: int, p0: float) -> float:
    if n == 0 or not np.isfinite(p0):
        return math.nan
    return float(stats.binomtest(k, n, p0, alternative="greater").pvalue)


def baseline(outcomes: np.ndarray) -> float:
    """The better of always-up and always-down over these outcomes (+1 / -1), in hindsight."""
    if not len(outcomes):
        return math.nan
    up = float(np.mean(outcomes > 0))
    return max(up, 1 - up)


def boot_share(days: np.ndarray, hit: np.ndarray, out: np.ndarray, n: int = BOOT, seed: int = SEED) -> float:
    """Share of day-block resamples where hit rate - baseline > 0 (calls of a day stay together)."""
    uniq = np.unique(days)
    if len(uniq) < 2:
        return math.nan
    rng = np.random.default_rng(seed)
    groups = [np.flatnonzero(days == d) for d in uniq]
    hits = np.array([hit[g].sum() for g in groups], float)
    ups = np.array([(out[g] > 0).sum() for g in groups], float)
    cnt = np.array([len(g) for g in groups], float)
    pick = rng.integers(0, len(uniq), size=(n, len(uniq)))
    k, u, c = hits[pick].sum(1), ups[pick].sum(1), cnt[pick].sum(1)
    ok = c > 0
    rate = np.where(ok, k / np.maximum(c, 1), np.nan)
    up = np.where(ok, u / np.maximum(c, 1), np.nan)
    diff = rate - np.maximum(up, 1 - up)
    return float(np.mean(diff[ok] > 0))


# ---- prices and turns -----------------------------------------------------------------------------

def price_at(t: np.ndarray, close: np.ndarray, tau: pd.Timestamp, fresh: int = FRESH_MIN) -> float:
    """Close of the last bar that started before tau, if it started within `fresh` minutes of tau."""
    x = np.datetime64(tau)
    i = int(np.searchsorted(t, x, side="left")) - 1
    if i < 0 or x - t[i] > np.timedelta64(fresh, "m"):
        return math.nan
    return float(close[i])


def zigzag(t: np.ndarray, close: np.ndarray, pct: float) -> list[tuple[np.datetime64, float, int]]:
    """Hindsight swing extremes (time, price, +1 high / -1 low). A high is a swing once price falls
    `pct` below it, a low once price rises `pct` above it; highs and lows alternate. The last entry
    is the running extreme at the end (where the last leg ended), confirmed or not."""
    n = len(close)
    if n < 2:
        return []
    piv: list[tuple[np.datetime64, float, int]] = []
    hi_i = lo_i = 0
    d = 0                                    # 0 no swing yet, +1 in an up leg, -1 in a down leg
    for i in range(1, n):
        c = float(close[i])
        if d >= 0 and c > close[hi_i]:
            hi_i = i
        if d <= 0 and c < close[lo_i]:
            lo_i = i
        if d >= 0 and hi_i < i and c <= close[hi_i] * (1 - pct):
            piv.append((t[hi_i], float(close[hi_i]), 1))
            d, lo_i = -1, i
        elif d <= 0 and lo_i < i and c >= close[lo_i] * (1 + pct):
            piv.append((t[lo_i], float(close[lo_i]), -1))
            d, hi_i = 1, i
    if piv:
        last = hi_i if d > 0 else lo_i
        if t[last] > piv[-1][0]:
            piv.append((t[last], float(close[last]), d))
    return piv


# ---- the replay -------------------------------------------------------------------------------------

def _file(data: Path, kind: str, day: str) -> Path:
    p = data / kind / day[:4] / f"{day}.csv.gz"
    return p if p.is_file() else data / kind / f"{day}.csv.gz"


def sessions(data: Path, forward: bool = True) -> dict[str, str]:
    """{day: set} for TEST, DESIGN and (with forward) every later day that has a tape."""
    out = {d: "TEST" for d in TEST} | {d: "DESIGN" for d in DESIGN}
    if forward:
        for p in sorted((data / "bars").glob("**/*.csv.gz")):
            d = p.name[:10]
            try:
                day = dt.date.fromisoformat(d)
            except ValueError:
                continue
            if day > LAST_DESIGN and d not in NO_TAPE:
                out[d] = "FORWARD"
    return dict(sorted(out.items()))


def load_day(data: Path, day: str):
    d = dt.date.fromisoformat(day)
    bf, cf, vf = _file(data, "bars", day), _file(data, "chain_iv", day), _file(data, "vol", day)
    if not bf.is_file():
        return None
    chain = pd.read_csv(cf, low_memory=False) if cf.is_file() else None
    vol = pd.read_csv(vf, low_memory=False) if vf.is_file() else None
    m = live.load_minutes(pd.read_csv(bf, low_memory=False), chain, d)
    return d, m, chain, vol


def load_side(data: Path, day: str) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """The day's depth_1m and flow_1m, None where the file is missing."""
    f = [_file(data, kind, day) for kind in ("depth", "flow")]
    return tuple(pd.read_csv(p, low_memory=False) if p.is_file() else None for p in f)


def flow_minutes(args: tuple[str, str]) -> dict[str, tuple[int, int]]:
    """{index: (minutes with classified trades, minutes with book rows)} of its near future in the session."""
    data, day = Path(args[0]), args[1]
    out = {u: (0, 0) for u in live.INDEX_OF}
    depth, flow = load_side(data, day)
    x = load_day(data, day) if depth is not None and flow is not None else None
    if x is None:
        return out
    d, m = x[0], x[1]
    lo, hi = pd.Timestamp.combine(d, engine.OPEN), pd.Timestamp.combine(d, engine.CLOSE)
    traded = flow[pd.to_numeric(flow.buy_vol, errors="coerce").fillna(0) + pd.to_numeric(flow.sell_vol, errors="coerce").fillna(0) > 0]
    for u in live.INDEX_OF:
        fut = engine.Snap(d, m, u).future
        if fut is None:
            continue
        ts = [pd.to_datetime(f.loc[f.fyers == fut.sym, col].astype(str).str.slice(0, 19), errors="coerce") - shift
              for f, col, shift in ((traded, "time", pd.Timedelta(0)), (depth, "time_end", MIN))]
        out[u] = tuple(int(t[(t >= lo) & (t < hi)].dt.floor("min").nunique()) for t in ts)
    return out


def history_rows(data: Path, days: list[str]) -> pd.DataFrame:
    rows = []
    for day in days:
        x = load_day(data, day)
        if x is None:
            continue
        d, m, _, vol = x
        for u in live.INDEX_OF:
            r = engine.history_row(d, u, m, vol)
            if r is not None:
                rows.append(r)
    return pd.DataFrame(rows)


def grid(day: dt.date) -> list[pd.Timestamp]:
    t = pd.Timestamp.combine(day, dt.time(*FIRST))
    end = pd.Timestamp.combine(day, engine.CLOSE)
    out = []
    while t < end:
        out.append(t)
        t += pd.Timedelta(minutes=STEP)
    return out


def _dir(label: str | None) -> int:
    s = str(label or "")
    return 1 if "bull" in s else -1 if "bear" in s else 0


def replay_day(args: tuple[str, str, str, str, bool]) -> list[dict]:
    """Every reading of one session, both indices (runs in a worker). `side`: with depth and flow, for
    the order-flow test; the main test was pre-registered without them, so it never loads them."""
    data, day, which, hist_csv, side = args
    data = Path(data)
    x = load_day(data, day)
    if x is None:
        return []
    d, m, chain, vol = x
    depth, flow = load_side(data, day) if side else (None, None)
    history = pd.read_csv(hist_csv) if hist_csv and Path(hist_csv).is_file() else None
    if history is not None and len(history):
        history = history[history.day < day]
    cfg = engine.load_config()
    rows = []
    for u in live.INDEX_OF:
        snap = engine.Snap(d, m, u)
        fut = snap.future
        if fut is None or snap.now is None:
            continue
        start, end = snap.start, snap.end
        sel = (fut.t >= np.datetime64(start)) & (fut.t < np.datetime64(end))
        ok = sel & np.isfinite(fut.close)
        if not ok.any():
            continue
        ft, fc = fut.t[ok], fut.close[ok]
        fo, fh, fl = fut.open[ok], fut.high[ok], fut.low[ok]
        first = pd.Timestamp(ft[0])
        day_open, day_close = float(fo[0]) if np.isfinite(fo[0]) else float(fc[0]), float(fc[-1])
        day_range = float(np.nanmax(fh) - np.nanmin(fl)) if len(fh) else math.nan
        trend_day = bool(np.isfinite(day_range) and day_range > 0 and abs(day_close - day_open) >= 0.5 * day_range)
        hist = engine.load_hist(d, u, [data / "candles"])
        for T in grid(d):
            p0 = price_at(ft, fc, T)
            if T - first < pd.Timedelta(minutes=WARM_MIN) or not np.isfinite(p0):
                continue
            r = engine.reading(d, u, m[m.t < T], chain, vol, depth, flow, hist, history, None, cfg)
            if r is None or r.get("as_of") != T.strftime("%H:%M"):     # the snapshot must be T itself
                continue
            sc = r["score"]
            row = {"day": day, "set": which, "index": u, "T": T.strftime("%H:%M"), "score": sc["value"],
                   "label": sc["label"], "near_expiry": bool(sc.get("near_expiry")), "rv_15m": sc.get("rv_15m"),
                   "uncertain": bool(sc.get("uncertain")), "conflicting": bool(sc.get("conflicting")),
                   "missing_parts": ",".join(sc.get("missing") or []), "price": p0, "trend_day": trend_day}
            for p in sc["parts"]:
                row[f"part_{p['name']}"] = p["score"]
            tr = r.get("trend") or {}
            row["trend_state"] = tr.get("state")
            stf = tr.get("structure_tf")
            for tf in tr.get("tfs") or []:
                row[f"tf_{tf['tf']}"] = _dir(tf.get("label"))
                if tf["tf"] == stf:
                    row["structure_score"] = tf.get("score")
            row["trend_call"] = cfg["trend"]["call"]
            for h in H:
                p1 = price_at(ft, fc, T + pd.Timedelta(minutes=h)) if T + pd.Timedelta(minutes=h) <= end else math.nan
                pb = price_at(ft, fc, T - pd.Timedelta(minutes=h))
                row[f"move_{h}"] = p1 - p0 if np.isfinite(p1) else math.nan
                row[f"prior_{h}"] = p0 - pb if np.isfinite(pb) and T - pd.Timedelta(minutes=h) >= first else math.nan
            rows.append(row)
        # hindsight swings of the session, for E5
        piv = [x for x in zigzag(ft, fc, ZIGZAG[u]) if x[0] != ft[0]]      # the open is not a turn
        for i in range(len(piv)):
            rows.append({"day": day, "set": which, "index": u, "T": None, "swing_t": pd.Timestamp(piv[i][0]).strftime("%H:%M"),
                         "swing_px": piv[i][1], "swing_kind": piv[i][2]})
    return rows


def replay(data: Path, days: dict[str, str], workers: int, side: bool = False) -> pd.DataFrame:
    hist = history_rows(data, list(days))
    RESULTS.mkdir(parents=True, exist_ok=True)
    hist_csv = RESULTS / ("engine_flow_history.csv" if side else "engine_replay_history.csv")
    hist.to_csv(hist_csv, index=False)
    jobs = [(str(data), d, w, str(hist_csv), side) for d, w in days.items()]
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for d, out in zip(days, ex.map(replay_day, jobs)):
            n = sum(1 for r in out if r.get("T"))
            print(f"  {d} ({days[d]}): {n} readings", flush=True)
            rows.extend(out)
    return pd.DataFrame(rows)


# ---- the tests -------------------------------------------------------------------------------------

def calls_at(r: pd.DataFrame, h: int) -> pd.DataFrame:
    """Non-overlapping as-of points for horizon h (09:45 + k*h) with a known, non-zero outcome."""
    t = pd.to_datetime(r["T"], format="%H:%M")
    mins = (t.dt.hour * 60 + t.dt.minute) - (FIRST[0] * 60 + FIRST[1])
    x = r[(mins % h == 0) & r[f"move_{h}"].notna() & (r[f"move_{h}"] != 0)].copy()
    x["out"] = np.sign(x[f"move_{h}"]).astype(int)
    return x


def evaluate(x: pd.DataFrame, direction: pd.Series, h: int) -> dict:
    """One direction rule over as-of points x (outcome `out`): the report of the pre-registration."""
    dirn = direction.reindex(x.index).fillna(0).astype(int)
    c = x[dirn != 0]
    cd = dirn[dirn != 0]
    n = len(c)
    hit = (cd.values == c.out.values)
    k = int(hit.sum())
    lo, hi = wilson(k, n)
    B = baseline(c.out.values)
    mom = np.sign(c[f"prior_{h}"].values)
    mom_hit = np.where(np.isfinite(mom) & (mom != 0), (mom == c.out.values).astype(float), 0.5)
    pts = cd.values * c[f"move_{h}"].values
    cost = COST_BP * 1e-4 * c.price.values
    bull, bear = cd.values > 0, cd.values < 0
    ups, downs = int((x.out > 0).sum()), int((x.out < 0).sum())
    return {"points": len(x), "n": n, "hits": k, "hit": k / n if n else math.nan, "lo": lo, "hi": hi, "B": B,
            "p": binom_greater(k, n, B), "momentum": float(mom_hit.mean()) if n else math.nan,
            "boot": boot_share(c.day.values, hit, c.out.values) if n else math.nan,
            "pts": float(pts.mean()) if n else math.nan, "cost": float(cost.mean()) if n else math.nan,
            "call_share": n / len(x) if len(x) else math.nan,
            "prec_bull": float(np.mean(c.out.values[bull] > 0)) if bull.any() else math.nan,
            "prec_bear": float(np.mean(c.out.values[bear] < 0)) if bear.any() else math.nan,
            "recall_up": float(np.sum(bull & (c.out.values > 0)) / ups) if ups else math.nan,
            "recall_down": float(np.sum(bear & (c.out.values < 0)) / downs) if downs else math.nan,
            "false_bull": float(np.sum(bull & (c.out.values < 0)) / downs) if downs else math.nan,
            "false_bear": float(np.sum(bear & (c.out.values > 0)) / ups) if ups else math.nan}


def score_dir(x: pd.DataFrame) -> pd.Series:
    return pd.Series(np.where(x.score.abs() >= BAND, np.sign(x.score), 0), index=x.index)


def tests(rp: pd.DataFrame) -> pd.DataFrame:
    r = rp[rp["T"].notna()].copy()
    out = []
    sets = {"TEST": r[r.set == "TEST"], "DESIGN": r[r.set == "DESIGN"], "FORWARD": r[r.set == "FORWARD"], "ALL": r}

    def add(family, subject, which, u, h, res, **kw):
        out.append({"family": family, "subject": subject, "set": which, "index": u, "h": h, **res, **kw})

    rv_test = pd.to_numeric(sets["TEST"].rv_15m, errors="coerce").dropna()
    cuts = np.percentile(rv_test, [100 / 3, 200 / 3]) if len(rv_test) >= 3 else [math.nan, math.nan]
    for which, s in sets.items():
        for u in live.INDEX_OF:
            su = s[s["index"] == u]
            for h in H:
                x = calls_at(su, h)
                if not len(x):
                    continue
                add("primary", "score", which, u, h, evaluate(x, score_dir(x), h), sessions=int(x.day.nunique()))
                for col in [c for c in x.columns if c.startswith("part_")]:
                    v = pd.to_numeric(x[col], errors="coerce")
                    add("E1", col[5:], which, u, h, evaluate(x, pd.Series(np.where(v.abs() >= BAND, np.sign(v), 0), index=x.index), h))
                for tf in TFS:
                    if f"tf_{tf}" in x:
                        add("E2", tf, which, u, h, evaluate(x, x[f"tf_{tf}"].fillna(0), h))
                sd = score_dir(x)
                rv = pd.to_numeric(x.rv_15m, errors="coerce")
                regimes = {"low vol": rv <= cuts[0], "mid vol": (rv > cuts[0]) & (rv <= cuts[1]), "high vol": rv > cuts[1],
                           "trend day": x.trend_day.astype(bool), "range day": ~x.trend_day.astype(bool),
                           "morning": x["T"] < "12:30", "afternoon": x["T"] >= "12:30",
                           "near expiry": x.near_expiry.astype(bool), "not near expiry": ~x.near_expiry.astype(bool)}
                for name, mask in regimes.items():
                    xm = x[mask.fillna(False)]
                    if len(xm):
                        add("E3", name, which, u, h, evaluate(xm, sd, h))
            # E4 conflicts, next 60 minutes, every 15-minute reading (overlapping: descriptive)
            y = su[su.move_60.notna() & (su.move_60 != 0)].copy()
            if len(y):
                call = y.trend_call.astype(float)
                hdir = np.where(pd.to_numeric(y.structure_score, errors="coerce").abs() >= call,
                                np.sign(pd.to_numeric(y.structure_score, errors="coerce")), 0)
                out60 = np.sign(y.move_60.values)
                for state, want in (("pullback", hdir), ("structure break", -hdir)):
                    mk = (y.trend_state == state).values & (want != 0)
                    n = int(mk.sum())
                    k = int((want[mk] == out60[mk]).sum())
                    lo, hi = wilson(k, n)
                    add("E4", state, which, u, 60, {"n": n, "hits": k, "hit": k / n if n else math.nan, "lo": lo, "hi": hi,
                                                     "B": baseline(out60[mk]) if n else math.nan,
                                                     "p": binom_greater(k, n, baseline(out60[mk])) if n else math.nan})
            # E5 turns
            sw = rp[(rp["T"].isna()) & (rp["index"] == u) & rp.set.isin(s.set.unique() if which == "ALL" else [which])]
            delays, caught, legs = [], 0, 0
            for dday, g in sw.groupby("day"):
                g = g.sort_values("swing_t")
                rd = s[(s["index"] == u) & (s.day == dday)].sort_values("T")
                ext = list(g.itertuples())
                for i, e in enumerate(ext):
                    leg = -int(e.swing_kind)            # after a high the leg is down, after a low up
                    end_t = ext[i + 1].swing_t if i + 1 < len(ext) else None
                    if end_t is None:
                        continue
                    legs += 1
                    later = rd[(rd["T"] > e.swing_t) & (np.sign(rd.score) == leg) & (rd.score.abs() >= BAND)]
                    if len(later):
                        t0 = pd.to_datetime(e.swing_t, format="%H:%M")
                        t1 = pd.to_datetime(later.iloc[0]["T"], format="%H:%M")
                        delays.append((t1 - t0) / MIN)
                        caught += int(later.iloc[0]["T"] < end_t)
            add("E5", "turns", which, u, 15, {"n": legs, "hits": caught, "hit": caught / legs if legs else math.nan,
                                               "median_delay_min": float(np.median(delays)) if delays else math.nan})
    t = pd.DataFrame(out)
    t["holm_p"] = math.nan
    for (fam, which), g in t.groupby(["family", "set"]):
        if fam in ("primary", "E1", "E2", "E3", "E4"):
            t.loc[g.index, "holm_p"] = holm(g.p.values)
    verdicts(t, (t.family == "primary") & (t.set == "TEST"))
    return t


def verdicts(t: pd.DataFrame, prim: pd.Series) -> None:
    """The pre-registered PASS rule on the primary rows (Holm-adjusted p in `holm_p`)."""
    t["passes"] = False
    t.loc[prim, "passes"] = ((t.holm_p < 0.05) & (t.n >= 200) & (t.hit > t.momentum) & (t.boot >= 0.95)
                             & (t.pts > t.cost))[prim]
    t["verdict"] = ""
    few = t.n < 200
    t.loc[prim, "verdict"] = np.where(t.passes, "PASS",
                                      np.where(few & (t.hit > t.B), "not enough calls yet",
                                               np.where(few, "fails (and under 200 calls)", "fails")))[prim]


def flow_tests(rp: pd.DataFrame) -> pd.DataFrame:
    """One look (HYPOTHESES_ENGINE.md, addendum): the order-flow part alone, and the whole score as the
    live tab computes it with order flow (trades also name the actor in the OI classes): 2 x 6 tests on
    every usable session (set FLOW); the days from 12-22 on and the backfilled ones again on their own."""
    r = rp[rp["T"].notna()].copy()
    out = []
    for which, s in (("FLOW", r), ("FORWARD", r[r.set == "FORWARD"]), ("BACKFILL", r[r.set != "FORWARD"])):
        for u in live.INDEX_OF:
            for h in H:
                x = calls_at(s[s["index"] == u], h)
                if not len(x):
                    continue
                for name, col in (("flow part", "part_flow"), ("score with flow", "score")):
                    v = pd.to_numeric(x[col], errors="coerce")
                    d = pd.Series(np.where(v.abs() >= BAND, np.sign(v), 0), index=x.index)
                    out.append({"family": "flow", "subject": name, "set": which, "index": u, "h": h,
                                **evaluate(x, d, h), "sessions": int(x.day.nunique())})
    t = pd.DataFrame(out)
    t["holm_p"] = math.nan
    for _, g in t.groupby("set"):
        t.loc[g.index, "holm_p"] = holm(g.p.values)
    verdicts(t, t.set == "FLOW")
    return t


# ---- the report ------------------------------------------------------------------------------------

def _pct(x) -> str:
    return "-" if not np.isfinite(x) else f"{100 * x:.1f}%"


def _num(x, nd=1) -> str:
    return "-" if x is None or not np.isfinite(x) else f"{x:,.{nd}f}"


def report(rp: pd.DataFrame, t: pd.DataFrame, data: Path) -> str:
    r = rp[rp["T"].notna()]
    days = r.groupby("set").day.nunique().to_dict()
    L = ["# Unified engine replay test: results", "",
         f"Pre-registration: HYPOTHESES_ENGINE.md (pushed before this run). Engine frozen at 2a0fc9c. "
         "Data: altair-data bars/, chain_iv/, vol/, candles/. Code: study_engine.py.", "",
         f"Sessions: TEST {days.get('TEST', 0)}, DESIGN {days.get('DESIGN', 0)}, FORWARD {days.get('FORWARD', 0)}. "
         f"Readings: {len(r)} (every 15 minutes from 09:45, both indices). Pre-registered and run without order-flow "
         "files (decoded later; order flow has its own test, study_engine.py --flow), so the flow part is absent and "
         "the score renormalizes over the other parts.", ""]
    p = t[(t.family == "primary")]
    pt = p[p.set == "TEST"]
    npass = int(pt.passes.sum())
    L += ["## Verdict", "",
          (f"{npass} of {len(pt)} primary tests pass." if npass else
           f"None of the {len(pt)} primary tests passes: the score stays a description, shown with "
           "\"no edge in replay\".") + " The engine is not traded either way.", "",
          "## Primary: the score's direction vs the future's move (TEST)", "",
          "| Index | h | Calls | Hit (95% CI) | Always up/down | Momentum | Holm p | Bootstrap | Points/call | Cost | Verdict |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in pt.iterrows():
        L.append(f"| {x['index']} | {x.h}m | {x.n} | {_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | {_pct(x.B)} | "
                 f"{_pct(x.momentum)} | {_num(x.holm_p, 3)} | {_pct(x.boot)} | {_num(x.pts)} | {_num(x.cost)} | {x.verdict} |")
    L += ["", "Hit = share of calls (|score| >= 0.15) the future then moved with. Always up/down = the better of the "
          "two over the same calls, in hindsight. Momentum = the sign of the move over the h minutes before. "
          "Bootstrap = share of 10,000 day resamples where hit beats always up/down. Points/call = call x move; "
          "cost = 5 bp of price (STT alone).", "",
          "## The same on the design days, forward days and all days", "",
          "| Set | Index | h | Calls | Hit (95% CI) | Always up/down | Momentum | Points/call |", "|---|---|---|---|---|---|---|---|"]
    for _, x in p[p.set != "TEST"].iterrows():
        L.append(f"| {x.set} | {x['index']} | {x.h}m | {x.n} | {_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | {_pct(x.B)} | "
                 f"{_pct(x.momentum)} | {_num(x.pts)} |")
    L += ["", "## Precision, recall and false calls (TEST)", "",
          "| Index | h | Share called | Bull precision | Bear precision | Up recall | Down recall | False bull | False bear |",
          "|---|---|---|---|---|---|---|---|---|"]
    for _, x in pt.iterrows():
        L.append(f"| {x['index']} | {x.h}m | {_pct(x.call_share)} | {_pct(x.prec_bull)} | {_pct(x.prec_bear)} | "
                 f"{_pct(x.recall_up)} | {_pct(x.recall_down)} | {_pct(x.false_bull)} | {_pct(x.false_bear)} |")
    L += ["", "False bull = bull calls on down moves / all down moves (false bear likewise); recall = calls in the right "
          "direction / all moves that way, no-call points included.", ""]

    def table(fam, title, note):
        e = t[(t.family == fam) & (t.set == "TEST")]
        if not len(e):
            return []
        out = [f"## {title} (TEST, exploratory)", "", note, "",
               "| Index | h | Rule | Calls | Hit (95% CI) | Always up/down | Holm p |", "|---|---|---|---|---|---|---|"]
        for _, x in e.sort_values(["index", "h", "subject"]).iterrows():
            if x.n:
                out.append(f"| {x['index']} | {x.h}m | {x.subject} | {x.n} | {_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | "
                           f"{_pct(x.B)} | {_num(x.holm_p, 3)} |")
        return out + [""]

    L += table("E1", "E1: each part alone", "A part calls when |its score| >= 0.15.")
    L += table("E2", "E2: each timeframe's trend", "A timeframe calls when its label is bull or bear.")
    L += table("E3", "E3: the score by regime", "Volatility terciles of rv_15m over TEST; trend day = |close - open| >= "
               "half the session's range (known only after the day).")
    e4 = t[(t.family == "E4") & (t.set == "TEST")]
    if len(e4):
        L += ["## E4: conflicting timeframes (TEST, exploratory)", "",
              "Every 15-minute reading, next 60 minutes (overlapping, so descriptive).", "",
              "| Index | Reading | n | Holds (95% CI) | Always up/down |", "|---|---|---|---|---|"]
        for _, x in e4.iterrows():
            what = "higher timeframe resumes" if x.subject == "pullback" else "break direction holds"
            L.append(f"| {x['index']} | {x.subject}: {what} | {x.n} | {_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | {_pct(x.B)} |")
        L.append("")
    e5 = t[(t.family == "E5") & (t.set == "TEST")]
    if len(e5):
        L += ["## E5: turns (TEST, exploratory)", "",
              f"Hindsight swings of the future (reversal >= {100 * ZIGZAG['NIFTY']:.2f}% NIFTY, "
              f"{100 * ZIGZAG['BANKNIFTY']:.2f}% BANKNIFTY).", "",
              "| Index | Legs | Caught before the leg ended | Median delay from the turn |", "|---|---|---|---|"]
        for _, x in e5.iterrows():
            L.append(f"| {x['index']} | {x.n} | {_pct(x.hit)} | {_num(x.median_delay_min, 0)} min |")
        L.append("")
    L += ["## E6: baselines already on file", "",
          "- Multi-timeframe trend study (research/mtf/RESULTS.md): 0 of 80 configurations beat always-up/down out of "
          "sample; best about 55% vs 53.7%.",
          "- Live OI rule D (RESULTS_LIVE.md): 52% NIFTY / 56% BANKNIFTY vs always-up 54% / 56%.", "",
          "## Per session (TEST, score, 15 minutes)", "", "| Day | NIFTY calls | NIFTY hits | BANKNIFTY calls | BANKNIFTY hits |",
          "|---|---|---|---|---|"]
    rt = r[r.set == "TEST"]
    for dday in sorted(rt.day.unique()):
        cells = []
        for u in live.INDEX_OF:
            x = calls_at(rt[(rt.day == dday) & (rt["index"] == u)], 15)
            sd = score_dir(x)
            c = x[sd != 0]
            cells += [str(len(c)), str(int((sd[sd != 0].values == c.out.values).sum()))]
        L.append(f"| {dday} | " + " | ".join(cells) + " |")
    return "\n".join(L) + "\n"


def flow_report(t: pd.DataFrame, used: pd.DataFrame) -> str:
    f = t[t.set == "FLOW"]
    npass = int(f.passes.sum())
    L = ["# Order-flow part: replay test results", "",
         f"Pre-registration: HYPOTHESES_ENGINE.md, addendum of 2026-12-22 (written before any order-flow outcome "
         f"was computed). The first {FLOW_SESSIONS} sessions with order flow and book data: {used.day.iloc[0]} to "
         f"{used.day.iloc[-1]}; {int((used.set != 'FORWARD').sum())} backfilled from the tapes, "
         f"{int((used.set == 'FORWARD').sum())} recorded from 2026-12-22 on.", "",
         (f"{npass} of {len(f)} tests pass." if npass else f"None of the {len(f)} tests passes: order flow stays a "
          "description."), "",
         "Flow part = the score's order-flow part alone; score with flow = the whole score as the live tab computes "
         "it.", "",
         "| Rule | Index | h | Calls | Hit (95% CI) | Always up/down | Momentum | Holm p | Bootstrap | Points/call | Cost | Verdict |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for _, x in f.iterrows():
        L.append(f"| {x.subject} | {x['index']} | {x.h}m | {x.n} | {_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | {_pct(x.B)} | "
                 f"{_pct(x.momentum)} | {_num(x.holm_p, 3)} | {_pct(x.boot)} | {_num(x.pts)} | {_num(x.cost)} | {x.verdict} |")
    L += ["", "The same on the two groups of sessions (not tests):", "",
          "| Sessions | Rule | Index | h | Calls | Hit (95% CI) | Always up/down | Points/call |",
          "|---|---|---|---|---|---|---|---|"]
    for _, x in t[t.set != "FLOW"].iterrows():
        L.append(f"| {'from 12-22' if x.set == 'FORWARD' else 'backfilled'} | {x.subject} | {x['index']} | {x.h}m | {x.n} | "
                 f"{_pct(x.hit)} ({_pct(x.lo)}-{_pct(x.hi)}) | {_pct(x.B)} | {_num(x.pts)} |")
    return "\n".join(L) + "\n"


def usable_sessions(data: Path, workers: int) -> pd.DataFrame:
    """day, set, ok for every session but the DESIGN days: ok = trades and book for both futures."""
    days = {d: w for d, w in sessions(data).items() if w != "DESIGN"}
    with ProcessPoolExecutor(max_workers=workers) as ex:
        mins = list(ex.map(flow_minutes, [(str(data), d) for d in days]))
    return pd.DataFrame([{"day": d, "set": w, "ok": all(a >= FLOW_MIN and b >= FLOW_MIN for a, b in m.values())}
                         for (d, w), m in zip(days.items(), mins)], columns=["day", "set", "ok"])


def flow_main(data: Path, workers: int) -> int:
    """Count the usable order-flow sessions; at the 40th, replay and test the first 40 once. Before
    that no outcome is computed or printed: a look now would spend the test."""
    s = usable_sessions(data, workers)
    ok = s[s.ok.astype(bool)].reset_index(drop=True)
    span = f" ({ok.day.iloc[0]} to {ok.day.iloc[-1]})" if len(ok) else ""
    print(f"order flow: {len(ok)} of {FLOW_SESSIONS} sessions with trades and book for both futures{span}")
    if len(ok) < FLOW_SESSIONS:
        print("the test runs once, at that count; no outcome was computed")
        return 0
    used = ok.head(FLOW_SESSIONS)
    rp = replay(data, dict(zip(used.day, used.set)), workers, side=True)
    rp.to_csv(RESULTS / "engine_flow_replay.csv", index=False)
    t = flow_tests(rp)
    t.to_csv(RESULTS / "engine_flow_tests.csv", index=False)
    (HERE / "RESULTS_ENGINE_FLOW.md").write_text(flow_report(t, used))
    for _, x in t[t.set == "FLOW"].iterrows():
        print(f"  {x.subject:15s} {x['index']:9s} {x.h:2d}m  n {x.n:4d}  hit {_pct(x.hit):>6s}  "
              f"base {_pct(x.B):>6s}  holm {_num(x.holm_p, 3):>6s}  {x.verdict}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", default=os.environ.get("ALTAIR_DATA", "/srv/altair-data"))
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--no-forward", action="store_true", help="TEST and DESIGN days only")
    ap.add_argument("--report-only", action="store_true", help="tests and report from results/engine_replay.csv")
    ap.add_argument("--flow", action="store_true", help="the order-flow test (one run, at the 40th session)")
    a = ap.parse_args(argv)
    data = Path(a.data)
    if a.flow:
        return flow_main(data, a.workers)
    RESULTS.mkdir(parents=True, exist_ok=True)
    rp_csv = RESULTS / "engine_replay.csv"
    if a.report_only:
        rp = pd.read_csv(rp_csv)
    else:
        days = sessions(data, forward=not a.no_forward)
        print(f"replaying {len(days)} sessions with {a.workers} workers")
        rp = replay(data, days, a.workers)
        rp.to_csv(rp_csv, index=False)
    t = tests(rp)
    t.to_csv(RESULTS / "engine_tests.csv", index=False)
    (HERE / "RESULTS_ENGINE.md").write_text(report(rp, t, data))
    pt = t[(t.family == "primary") & (t.set == "TEST")]
    for _, x in pt.iterrows():
        print(f"  {x['index']:9s} {x.h:2d}m  n {x.n:4d}  hit {_pct(x.hit):>6s}  base {_pct(x.B):>6s}  "
              f"mom {_pct(x.momentum):>6s}  holm {_num(x.holm_p, 3):>6s}  {x.verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
