#!/usr/bin/env python3
"""research/oi/study_events.py -- event study: direction and size of the move after each OI
condition (research/oi/HYPOTHESES_EVENTS.md). Reads results/signals_daily.csv.gz and
results/flows_daily.csv.gz (study.py, study_flows.py) and FYERS daily bars; writes
results/events.csv and RESULTS_EVENTS.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "quant"))
import study as st  # noqa: E402
from common import holm  # noqa: E402

H = (1, 3, 5)
BUILD = {"long build-up": "Fut long build-up", "short build-up": "Fut short build-up",
         "short covering": "Fut short covering", "long unwinding": "Fut long unwinding"}
SIDES = {
    "P1": ("FII fut long ratio up", "FII fut long ratio down"),
    "P2": ("FII fut ratio above 60d median", "FII fut ratio below 60d median"),
    "P3": ("Client fut ratio down", "Client fut ratio up"),
    "P4": ("FII option net up", "FII option net down"),
    "P5": ("Pro fut net up", "Pro fut net down"),
    "O1": ("PCR up", "PCR down"),
    "O2": ("PCR above 60d median", "PCR below 60d median"),
    "O3": ("Max pain above spot", "Max pain below spot"),
    "O4": ("Spot below wall midpoint", "Spot above wall midpoint"),
    "T1": ("Trapped call writers dominate", "Trapped put writers dominate"),
    "T2": ("Trapped fut shorts dominate", "Trapped fut longs dominate"),
}
FLAGS = {"A1": "Abnormal option churn", "A2": "Abnormal intraday share", "A3": "Abnormal FII fut change",
         "A4": "Abnormal FII hedging", "A5": "Abnormal fresh OI", "A6": "Abnormal straddle pairs", "A0": "Any abnormal flag"}


def nw_ols(y: np.ndarray, X: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray]:
    """OLS coefficients and Newey-West t-stats."""
    n, k = X.shape
    XtX_inv = np.linalg.inv(X.T @ X)
    b = XtX_inv @ X.T @ y
    e = y - X @ b
    u = X * e[:, None]
    S = u.T @ u
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        G = u[L:].T @ u[:-L]
        S += w * (G + G.T)
    V = XtX_inv @ S @ XtX_inv
    return b, b / np.sqrt(np.diag(V))


def panel() -> pd.DataFrame:
    sig = pd.read_csv(st.OUT / "signals_daily.csv.gz", parse_dates=["day"])
    fl = pd.read_csv(st.OUT / "flows_daily.csv.gz", parse_dates=["day"])[["day", "symbol"] + list(FLAGS)]
    df = sig.merge(fl, on=["day", "symbol"], how="left")
    vix = st.fyers_daily("indiavix").close
    out = []
    for sym, g in df.groupby("symbol"):
        g = g.sort_values("day").set_index("day")
        sp = st.fyers_daily(st.SPOT[sym])
        idx = sp.index
        cc = np.log(sp.close).diff()
        rv20 = np.sqrt((cc ** 2).rolling(20).mean())
        pos = idx.searchsorted(g.index, side="right")          # t+1
        for h in H:
            ok = pos + h - 1 < len(idx)
            r = np.full(len(g), np.nan)
            r[ok] = np.log(sp.close.values[pos[ok] + h - 1] / sp.open.values[pos[ok]])
            g[f"r{h}"] = r
        sv = vix.reindex(g.index).ffill() / 100 / np.sqrt(252)
        g["sig_vix"] = sv
        g["lrv"] = np.log(rv20.reindex(g.index) / sv)
        for code, name in BUILD.items():
            g[name] = (g.fut_build == code).astype(float)
        for s, (up, dn) in SIDES.items():
            g[up] = (g[s] > 0).astype(float).where(g[s].notna())
            g[dn] = (g[s] < 0).astype(float).where(g[s].notna())
        for a, name in FLAGS.items():
            g[name] = g[a]
        g["symbol"] = sym
        out.append(g.reset_index())
    d = pd.concat(out)
    return d[d.day >= st.WARM_END]


def events() -> list[str]:
    return list(BUILD.values()) + [x for p in SIDES.values() for x in p] + list(FLAGS.values())


def run(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sym, g in d.groupby("symbol"):
        for ev in events():
            for h in H:
                x = g.dropna(subset=[ev, f"r{h}", "sig_vix", "lrv"])
                x = x[np.abs(x[f"r{h}"]) > 0]
                rec = {"event": ev, "symbol": sym, "h": h}
                on = x[ev] > 0
                r = x[f"r{h}"]
                m = np.log(np.abs(r) / (x.sig_vix * np.sqrt(h)))
                rec.update({"n": int(on.sum()), "share": on.mean(), "mean_bp": r[on].mean() * 1e4,
                            "base_bp": r[~on].mean() * 1e4, "up": (r[on] > 0).mean(), "abs_bp": r[on].abs().mean() * 1e4,
                            "base_abs_bp": r[~on].abs().mean() * 1e4,
                            "size_vs_vix": float(np.exp(m[on].mean()) / np.exp(m[~on].mean())) if on.any() else np.nan})
                for part, sel in (("dev", x.day <= st.DEV_END), ("hold", x.day > st.DEV_END)):
                    y = x[sel]
                    e = (y[ev] > 0).astype(float).values
                    if e.sum() < 10 or (1 - e).sum() < 10:
                        rec.update({f"{part}_dir_b": np.nan, f"{part}_dir_t": np.nan, f"{part}_size_b": np.nan, f"{part}_size_t": np.nan})
                        continue
                    one = np.ones(len(y))
                    b, t = nw_ols(y[f"r{h}"].values, np.column_stack([one, e]), h)
                    mm = np.log(np.abs(y[f"r{h}"].values) / (y.sig_vix.values * np.sqrt(h)))
                    b2, t2 = nw_ols(mm, np.column_stack([one, e, y.lrv.values]), h)
                    rec.update({f"{part}_dir_b": b[1] * 1e4, f"{part}_dir_t": t[1], f"{part}_size_b": b2[1], f"{part}_size_t": t2[1],
                                f"{part}_n": int(e.sum())})
                rows.append(rec)
    t = pd.DataFrame(rows)
    from scipy import stats
    for fam in ("dir", "size"):
        p = 2 * (1 - stats.norm.cdf(np.abs(t[f"hold_{fam}_t"].fillna(0))))
        t[f"{fam}_holm"] = holm(p)
        t[f"{fam}_real"] = (np.sign(t[f"dev_{fam}_b"]) == np.sign(t[f"hold_{fam}_b"])) & (t[f"{fam}_holm"] < 0.05)
    return t


def write(t: pd.DataFrame, d: pd.DataFrame) -> None:
    rd, rs = t[t.dir_real], t[t.size_real]
    lines = ["# Event study: the move after each OI condition", "",
             "Pre-registration: research/oi/HYPOTHESES_EVENTS.md (committed before this run). Code: research/oi/study_events.py.",
             f"Run {pd.Timestamp.now(tz='Asia/Kolkata'):%Y-%m-%d %H:%M} IST; events {d.day.min():%Y-%m-%d} .. {d.day.max():%Y-%m-%d}. "
             "Move = next open to close of day t+h (h = 1, 3, 5 sessions).", "",
             f"**Direction: {len(rd)} of {len(t)} event x horizon tests real** (same sign dev and holdout, Holm p < 0.05)"
             + (": " + "; ".join(f"{r.event} {r.symbol} {r.h}d ({r.hold_dir_b:+.0f} bp)" for r in rd.itertuples()) if len(rd) else "") + ".",
             "",
             f"**Size: {len(rs)} of {len(t)} real** (bigger or smaller moves than VIX and recent volatility say)"
             + (": " + "; ".join(f"{r.event} {r.symbol} {r.h}d (x{np.exp(r.hold_size_b):.2f})" for r in rs.itertuples()) if len(rs) else "") + ".",
             ""]
    for h in H:
        lines += [f"## {h} session{'s' if h > 1 else ''} after (next open to close of t+{h})", "",
                  "Mean move and |move| in bp on event days, all years; Up = share of event days the index rose; Size = |move| "
                  "relative to VIX vs other days (1.00 = same); b and t: holdout effect (direction bp / log size).", "",
                  "| Event | Index | Days | Mean | Other days | Up | Mean abs | Size | Dir b hold (t) | Size b hold (t) |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for r in t[t.h == h].itertuples():
            star_d = " **" if r.dir_real else ""
            star_s = " **" if r.size_real else ""
            lines.append(f"| {r.event} | {r.symbol} | {r.n} | {r.mean_bp:+.0f} | {r.base_bp:+.0f} | {r.up:.0%} | {r.abs_bp:.0f} | "
                         f"{r.size_vs_vix:.2f} | {r.hold_dir_b:+.0f} ({r.hold_dir_t:+.1f}){star_d} | {r.hold_size_b:+.2f} ({r.hold_size_t:+.1f}){star_s} |")
        lines.append("")
    (HERE / "RESULTS_EVENTS.md").write_text("\n".join(lines))


def main() -> int:
    d = panel()
    t = run(d)
    t.to_csv(st.OUT / "events.csv", index=False, float_format="%.6g")
    write(t, d)
    print(t[["event", "symbol", "h", "n", "mean_bp", "up", "size_vs_vix", "hold_dir_t", "hold_size_t", "dir_real", "size_real"]].to_string())
    return 0


if __name__ == "__main__":
    sys.exit(main())
