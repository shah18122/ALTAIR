#!/usr/bin/env python3
"""Pre-registered bank pairs upgrade (HYPOTHESES.md): old z-rule O vs Engle-Granger + OU +
Kalman rule N, on FYERS daily candles. Source FYERS (altair-data research/flows/fyers_daily).

    python research/pairs_stats/pairs_stats.py --daily ../altair-data/research/flows/fyers_daily

Writes results/trades.csv, results/summary.csv and prints the decision.
"""
from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
STOCKS = ["ICICIBANK", "KOTAKBANK", "AXISBANK", "SBIN", "INDUSINDBK"]
COST = 10e-4
LOOK_O, ENTRY_Z, EXIT_Z, MAX_HOLD = 20, 2.0, 0.5, 10
EG_WIN, OU_WIN, HL_MIN, HL_MAX = 250, 60, 1.0, 20.0
VE, DELTA = 1e-3, 1e-4


class LeakError(AssertionError):
    pass


# ---------------------------------------------------------------- statistics (match strategies/cointegration.hpp)

def ols(y, x):
    mx, my = x.mean(), y.mean()
    dx, dy = x - mx, y - my
    sxx = dx @ dx
    if not sxx > 0:
        return None
    b = (dx @ dy) / sxx
    a = my - b * mx
    e = y - a - b * x
    return a, b, math.sqrt((e @ e) / (len(y) - 2)), sxx


def adf_t(e, lags=1):
    """ADF t on the lagged level, `lags` lagged differences partialled out (as cointegration.hpp)."""
    n = len(e)
    t = np.arange(1 + lags, n)
    de = e[t] - e[t - 1]
    lev = e[t - 1].copy()
    for L in range(1, lags + 1):
        lag = e[t - L] - e[t - L - 1]
        rd, rl = ols(de, lag), ols(lev, lag)
        de = de - rd[0] - rd[1] * lag
        lev = lev - rl[0] - rl[1] * lag
    r = ols(de, lev)
    return r[1] / (r[2] / math.sqrt(r[3]))


def eg_crit10(n):
    return -3.0462 - 4.069 / n - 5.73 / (n * n)


def eg_t(y, x):
    a, b, _, _ = ols(y, x)
    return adf_t(y - a - b * x, 1)


def kalman_beta(y, x):
    """Filtered (alpha, beta) after each day; started from OLS on the first 60 days, P = I."""
    n = len(y)
    a0, b0, _, _ = ols(y[:60], x[:60])
    th = np.array([a0, b0])
    P = np.eye(2)
    Vw = DELTA / (1 - DELTA) * np.eye(2)
    out = np.full((n, 2), np.nan)
    for i in range(n):
        R = P + Vw
        F = np.array([1.0, x[i]])
        Q = F @ R @ F + VE
        K = R @ F / Q
        th = th + K * (y[i] - F @ th)
        P = R - np.outer(K, F) @ R
        out[i] = th
    return out


def ou_fit(s):
    """AR(1) on s: (mu, sigma_eq, half-life) or None when not mean-reverting in 1..20 days."""
    r = ols(s[1:], s[:-1])
    if r is None:
        return None
    a, b, sd, _ = r
    if not (0 < b < 1):
        return None
    hl = math.log(2) / -math.log(b)
    if not (HL_MIN <= hl <= HL_MAX):
        return None
    return a / (1 - b), sd / math.sqrt(1 - b * b), hl


def tstat(x):
    x = np.asarray(x, float)
    return x.mean() / (x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 2 else float("nan")


# ---------------------------------------------------------------- rules

def signal_old(i, la, lb, ctx):
    w = la[i - LOOK_O + 1:i + 1] - lb[i - LOOK_O + 1:i + 1]
    z = (w[-1] - w.mean()) / w.std(ddof=1)
    return z, (1.0, 0.5, 0.5, w.mean(), w.std(ddof=1)), "O"


def make_new(use_eg=True, use_kalman=True, use_ou=True):
    def sig(i, la, lb, ctx):
        if use_eg:
            if i + 1 < EG_WIN:
                return None
            if not eg_t(la[i - EG_WIN + 1:i + 1], lb[i - EG_WIN + 1:i + 1]) < eg_crit10(EG_WIN):
                return None
        beta = ctx["kb"][i, 1] if use_kalman else 1.0
        if not beta > 0:
            return None
        if use_ou:
            s = la[i - OU_WIN + 1:i + 1] - beta * lb[i - OU_WIN + 1:i + 1]
            f = ou_fit(s)
            if f is None:
                return None
            mu, sig_, _ = f
        else:
            s = la[i - LOOK_O + 1:i + 1] - beta * lb[i - LOOK_O + 1:i + 1]
            mu, sig_ = s.mean(), s.std(ddof=1)
        z = (la[i] - beta * lb[i] - mu) / sig_
        return z, (beta, 1 / (1 + beta), beta / (1 + beta), mu, sig_), ""
    return sig


def run(la, lb, oa, ob, days, signal, delay=0, leak=False):
    """Trades of one pair. la/lb log closes; oa/ob opens. Signal at close i, entry open i+1+delay."""
    n = len(days)
    ctx = {"kb": kalman_beta(la, lb)}
    out = []
    i = max(EG_WIN, 60)
    while i < n - 2 - delay:
        r = signal(i, la, lb, ctx)
        if r is None or not np.isfinite(r[0]) or abs(r[0]) <= ENTRY_Z:
            i += 1
            continue
        z, (beta, wa, wb, mu, sd), tag = r
        side = -1.0 if z > 0 else 1.0           # +1: buy A, sell B
        e = i + 1 + delay
        j = e
        while j < n - 1 and j - e < MAX_HOLD:
            if tag == "O":   # the live rule: z against the rolling 20 closes, as before
                w = la[j - LOOK_O + 1:j + 1] - lb[j - LOOK_O + 1:j + 1]
                zj = (w[-1] - w.mean()) / w.std(ddof=1)
            else:            # N: hedge, mean and sd frozen at entry
                zj = (la[j] - beta * lb[j] - mu) / sd
            if abs(zj) < EXIT_Z:
                break
            j += 1
        x = j + 1
        if x >= n:
            break
        sig_end, entry = ((x, 0) if leak else (i, 1)), (e, 0)
        if sig_end > entry:
            raise LeakError(f"signal ends {sig_end} after entry {entry}")
        g = side * (wa * (oa[x] / oa[e] - 1) - wb * (ob[x] / ob[e] - 1))
        out.append(dict(entry=days[e], exit=days[x], z=z, side=side, beta=beta, gross=g, held=x - e))
        i = x
    return out


def load(daily: Path):
    frames = []
    for s in STOCKS:
        d = pd.read_csv(daily / f"{s}.csv", parse_dates=["date"]).set_index("date")
        frames.append(d[["open", "close"]].add_prefix(s + "_"))
    df = pd.concat(frames, axis=1, join="inner").sort_index()
    return df[(df > 0).all(axis=1)]


def all_trades(df, signal, delay=0, leak=False):
    days = list(df.index.date)
    rows = []
    for a, b in itertools.combinations(STOCKS, 2):
        la, lb = np.log(df[a + "_close"].to_numpy()), np.log(df[b + "_close"].to_numpy())
        for t in run(la, lb, df[a + "_open"].to_numpy(), df[b + "_open"].to_numpy(), days, signal, delay, leak):
            rows.append(dict(pair=f"{a}/{b}", **t))
    t = pd.DataFrame(rows)
    t["net"] = t.gross - COST
    return t


SPLITS = {"dev": (2016, 2022), "holdout": (2023, 2023), "post": (2024, 2026)}


def summarise(t, rule):
    rows = []
    for sp, (y0, y1) in SPLITS.items():
        k = t[[y0 <= d.year <= y1 for d in t.entry]]
        m = k.groupby([d.strftime("%Y-%m") for d in k.entry]).net.mean() if len(k) else pd.Series(dtype=float)
        rows.append(dict(rule=rule, split=sp, trades=len(k), net_bp=k.net.mean() * 1e4 if len(k) else np.nan,
                         total_pct=k.net.sum() * 100 / 10, win=(k.net > 0).mean() if len(k) else np.nan,
                         t_monthly=tstat(m) if len(m) > 2 else np.nan, months=len(m),
                         hold_med=k.held.median() if len(k) else np.nan))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--daily", required=True, type=Path)
    a = ap.parse_args()
    df = load(a.daily)
    print(f"FYERS daily {df.index[0].date()} .. {df.index[-1].date()}, {len(df)} sessions")
    rules = {
        "O": signal_old,
        "N": make_new(),
        "O+EG": make_new(use_eg=True, use_kalman=False, use_ou=False),
        "O+Kalman": make_new(use_eg=False, use_kalman=True, use_ou=False),
        "O+OU": make_new(use_eg=False, use_kalman=False, use_ou=True),
    }
    res = HERE / "results"
    res.mkdir(exist_ok=True)
    summ, trades = [], []
    for name, sig in rules.items():
        t = all_trades(df, sig)
        t.insert(0, "rule", name)
        trades.append(t)
        summ += summarise(t, name)
    late = all_trades(df, rules["N"], delay=1)
    summ += [dict(r, rule="N late 1d") for r in summarise(late, "N late 1d")]
    try:
        all_trades(df, rules["N"], leak=True)
        caught = False
    except LeakError:
        caught = True
    S = pd.DataFrame(summ)
    pd.concat(trades).to_csv(res / "trades.csv", index=False, float_format="%.6f")
    S.to_csv(res / "summary.csv", index=False, float_format="%.4f")
    print(S.to_string(index=False, float_format=lambda v: f"{v:.2f}"))
    g = lambda r, sp, c: S[(S.rule == r) & (S.split == sp)][c].iloc[0]
    checks = {
        "holdout net N >= O": g("N", "holdout", "net_bp") >= g("O", "holdout", "net_bp"),
        "holdout monthly t N >= O": g("N", "holdout", "t_monthly") >= g("O", "holdout", "t_monthly"),
        "dev net N >= O": g("N", "dev", "net_bp") >= g("O", "dev", "net_bp"),
        "N late 1d dev > 0": g("N late 1d", "dev", "net_bp") > 0,
        "leak check caught": caught,
    }
    for k, v in checks.items():
        print(f"{k:28s} {'PASS' if v else 'FAIL'}")
    verdict = "SWITCH to N" if all(checks.values()) else "KEEP O"
    print("DECISION:", verdict)
    (res / "decision.txt").write_text("\n".join(f"{k}: {v}" for k, v in checks.items()) + f"\nDECISION: {verdict}\n")


if __name__ == "__main__":
    main()
