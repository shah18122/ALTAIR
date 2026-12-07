"""Shared data loading and statistics for research/quant (FYERS rows only)."""
import os
import numpy as np
import pandas as pd
from scipy import stats

DATA = os.environ.get("ALTAIR_DATA", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../altair-data"))
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")
DEV_END = pd.Timestamp("2022-12-31")
SEED = 20261204


def _load(seg, sym, tf):
    d = pd.read_csv(os.path.join(DATA, "merged", seg, sym, tf, "clean.csv.gz"))
    d = d[d.source == "fyers"].copy()           # DATA_POLICY: FYERS only
    d["time"] = pd.to_datetime(d.time.str[:19])
    return d.set_index("time")[["open", "high", "low", "close", "volume"]]


def daily(sym):
    d = _load("spot", sym, "1d")
    d.index = d.index.normalize()
    return d


def intraday(sym, tf="5m"):
    return _load("spot", sym, tf)


def vix():
    v = daily("indiavix")
    return v.close.rename("vix")


def realised(sym):
    """Per session: intraday RV from 5m bars, bipower variation, overnight return."""
    b = intraday(sym)
    b = b[(b.index.time >= pd.Timestamp("09:15").time()) & (b.index.time <= pd.Timestamp("15:30").time())]
    day = b.index.normalize()
    r = np.log(b.close).groupby(day).diff().dropna()
    g = r.groupby(r.index.normalize())
    rv = g.apply(lambda x: float((x ** 2).sum()))
    bv = g.apply(lambda x: float(np.pi / 2 * (np.abs(x.values[1:]) * np.abs(x.values[:-1])).sum()) if len(x) > 2 else np.nan)
    mu43 = 2 ** (2 / 3) * np.exp(__import__("math").lgamma(7 / 6)) / np.exp(__import__("math").lgamma(0.5))
    tq = g.apply(lambda x: float(len(x) * mu43 ** -3 * (np.abs(x.values[2:]) ** (4 / 3) * np.abs(x.values[1:-1]) ** (4 / 3)
                                                     * np.abs(x.values[:-2]) ** (4 / 3)).sum()) if len(x) > 3 else np.nan)
    n = g.size()
    o = b.open.groupby(day).first(); c = b.close.groupby(day).last()
    on = np.log(o / c.shift(1))
    d = pd.DataFrame({"rv_in": rv, "bv": bv, "tq": tq, "n": n, "on": on, "close": c, "open": o}).dropna()
    d = d[d.n >= 60]                         # full-ish sessions only
    d["rv"] = d.rv_in + d.on ** 2
    d["ret"] = np.log(d.close / d.close.shift(1))
    # BNS ratio jump statistic (Huang-Tauchen form)
    jr = (d.rv_in - d.bv) / d.rv_in
    d["jz"] = jr / np.sqrt((np.pi ** 2 / 4 + np.pi - 5) / d.n * np.maximum(1, d.tq / d.bv ** 2))
    return d.dropna()


def qlike(y, f):
    f = np.maximum(f, 1e-12)
    return y / f - np.log(y / f) - 1


def newey_west_t(x, lags=5):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    n = len(x); m = x.mean(); e = x - m
    v = (e @ e) / n
    for L in range(1, lags + 1):
        w = 1 - L / (lags + 1)
        v += 2 * w * (e[L:] @ e[:-L]) / n
    se = np.sqrt(max(v, 1e-300) / n)
    t = m / se
    return t, 2 * (1 - stats.norm.cdf(abs(t)))


def holm(p):
    p = np.asarray(p, float); n = len(p); o = np.argsort(p)
    adj = np.empty(n); run = 0.0
    for k, i in enumerate(o):
        run = max(run, min(1.0, (n - k) * p[i])); adj[i] = run
    return adj


def sharpe(x, ann=252):
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    return np.nan if x.std() == 0 or len(x) < 2 else x.mean() / x.std(ddof=1) * np.sqrt(ann)


def deflated_sharpe(x, sr_trials, ann=252):
    """Bailey & Lopez de Prado (2014). x: daily returns of the chosen strategy;
    sr_trials: per-period Sharpe of every trial. Returns DSR probability."""
    x = np.asarray(x, float); x = x[np.isfinite(x)]
    n = len(x); sr = x.mean() / x.std(ddof=1)
    g3 = stats.skew(x); g4 = stats.kurtosis(x, fisher=False)
    N = len(sr_trials); v = np.var(sr_trials, ddof=1)
    em = 0.5772156649
    sr0 = np.sqrt(v) * ((1 - em) * stats.norm.ppf(1 - 1 / N) + em * stats.norm.ppf(1 - 1 / (N * np.e)))
    z = (sr - sr0) * np.sqrt(n - 1) / np.sqrt(1 - g3 * sr + (g4 - 1) / 4 * sr ** 2)
    return float(stats.norm.cdf(z))


def pbo_cscv(M, S=16):
    """Probability of backtest overfitting (Bailey et al. 2017). M: T x N returns."""
    from itertools import combinations
    M = np.asarray(M, float); T, N = M.shape
    blocks = np.array_split(np.arange(T), S)
    logits = []
    for c in combinations(range(S), S // 2):
        tr = np.concatenate([blocks[i] for i in c])
        te = np.concatenate([blocks[i] for i in range(S) if i not in c])
        def sr(r): return r.mean(0) / (r.std(0, ddof=1) + 1e-12)
        best = np.argmax(sr(M[tr]))
        rank = stats.rankdata(sr(M[te]))[best] / (N + 1)
        logits.append(np.log(rank / (1 - rank)))
    return float(np.mean(np.array(logits) <= 0))
