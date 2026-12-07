"""Family E: tests of the maths behind the models (descriptive, no trading)."""
import json, time, warnings
import numpy as np, pandas as pd
from scipy import stats, optimize
import common as c, models_vol as mv
warnings.filterwarnings("ignore")
out = {}

# 1 bell curve by timeframe
bell = []
for tf in ["1m", "5m", "15m", "60m", "1d"]:
    for sym in ["nifty", "banknifty"]:
        b = c.daily(sym) if tf == "1d" else c.intraday(sym, tf)
        r = np.log(b.close).diff()
        if tf != "1d":
            r = r[b.index.normalize().to_series().diff().dt.days.fillna(1).values == 0]   # drop overnight gaps
        r = r.dropna().values
        jb = stats.jarque_bera(r)
        bell.append(dict(timeframe=tf, index=sym, n=len(r), skew=stats.skew(r), excess_kurtosis=stats.kurtosis(r),
                         jb_p=float(jb.pvalue), beyond_4sd=float(np.mean(np.abs(r - r.mean()) > 4 * r.std())),
                         normal_says_4sd=2 * stats.norm.sf(4)))
out["bell_curve"] = bell

# 2 Brownian motion / random walk: Lo-MacKinlay variance ratio, heteroskedasticity-robust z
def vr(r, q):
    r = np.asarray(r); n = len(r); mu = r.mean(); s1 = np.sum((r - mu) ** 2) / (n - 1)
    rq = np.convolve(r, np.ones(q), "valid"); m = q * (n - q + 1) * (1 - q / n)
    sq = np.sum((rq - q * mu) ** 2) / m; V = sq / s1
    e2 = (r - mu) ** 2; th = 0.0
    for j in range(1, q):
        dj = np.sum(e2[j:] * e2[:-j]) / np.sum(e2) ** 2 * n
        th += (2 * (q - j) / q) ** 2 * dj
    z = (V - 1) / np.sqrt(th / n) if th > 0 else np.nan
    return V, z, 2 * stats.norm.sf(abs(z))
vrr = []
for sym in ["nifty", "banknifty"]:
    r = np.log(c.daily(sym).close).diff().dropna()
    for per, x in [("2005-2022", r[r.index <= c.DEV_END]), ("2023+", r[r.index > c.DEV_END])]:
        for q in [2, 5, 10, 20]:
            V, z, p = vr(x.values, q); vrr.append(dict(index=sym, period=per, q=q, VR=V, z=z, p=p))
out["variance_ratio"] = vrr

# 3 Ito's lemma: volatility drag
ito = []
for sym in ["nifty", "banknifty"]:
    S = c.daily(sym).close; r = S.pct_change().dropna(); lr = np.log(S).diff().dropna()
    ito.append(dict(index=sym, mean_simple_pct_yr=252 * 100 * r.mean(), mean_log_pct_yr=252 * 100 * lr.mean(),
                    ito_prediction_pct_yr=252 * 100 * (r.mean() - r.var() / 2), drag_pct_yr=252 * 100 * r.var() / 2))
out["ito_drag"] = ito

# 4 Mandelbrot: Hurst (R/S, DFA) of returns and |returns|; MF-DFA width
def hurst_rs(x, scales=(16, 32, 64, 128, 256)):
    rs = []
    for s in scales:
        n = len(x) // s; seg = np.asarray(x[: n * s]).reshape(n, s)
        y = np.cumsum(seg - seg.mean(1, keepdims=True), 1); R = y.max(1) - y.min(1); Sd = seg.std(1)
        rs.append(np.mean(R[Sd > 0] / Sd[Sd > 0]))
    return float(np.polyfit(np.log(scales), np.log(rs), 1)[0])
def mfdfa_width(x, qs=(-4, -2, 2, 4), scales=(16, 32, 64, 128, 256)):
    y = np.cumsum(x - np.mean(x)); hq = []
    for q in qs:
        Fq = []
        for s in scales:
            n = len(y) // s; seg = y[: n * s].reshape(n, s); t = np.arange(s)
            f2 = np.array([np.mean((r - np.polyval(np.polyfit(t, r, 1), t)) ** 2) for r in seg])
            Fq.append(np.mean(f2 ** (q / 2)) ** (1 / q))
        hq.append(np.polyfit(np.log(scales), np.log(Fq), 1)[0])
    return float(hq[0] - hq[-1]), [float(h) for h in hq]
hu = []
g = np.random.default_rng(c.SEED)
for sym in ["nifty", "banknifty"]:
    r = np.log(c.daily(sym).close).diff().dropna().values
    sh = g.permutation(r)
    w, hq = mfdfa_width(r); ws, _ = mfdfa_width(sh)
    hu.append(dict(index=sym, hurst_rs_returns=hurst_rs(r), hurst_dfa_returns=mv.hurst_dfa(r, (16, 32, 64, 128, 256)),
                   hurst_dfa_abs_returns=mv.hurst_dfa(np.abs(r), (16, 32, 64, 128, 256)),
                   mf_width=w, mf_width_shuffled=ws, h_q=hq))
out["fractals"] = hu

# 5 Poisson: jump counts per month
po = []
for sym in ["nifty", "banknifty"]:
    d = c.realised(sym); j = (d.jz > 3.09).astype(int)
    m = j.groupby(d.index.to_period("M")).sum()
    disp = m.var() / m.mean(); chi = (len(m) - 1) * disp
    po.append(dict(index=sym, months=len(m), jumps_per_month=m.mean(), variance=m.var(), dispersion=disp,
                   p_poisson=float(stats.chi2.sf(chi, len(m) - 1)), jump_day_share=j.mean()))
out["poisson_jumps"] = po

# 6 Fourier: periodogram + Fisher g-test
fo = []
for sym in ["nifty", "banknifty"]:
    r = np.log(c.daily(sym).close).diff().dropna().values; r = r - r.mean()
    I = np.abs(np.fft.rfft(r)[1:]) ** 2; m = len(I); gmax = I.max() / I.sum()
    p = float(min(1.0, m * (1 - gmax) ** (m - 1)))      # first term of Fisher's exact series (accurate when small)
    per = len(r) / (1 + np.argmax(I))
    fo.append(dict(index=sym, top_cycle_days=per, fisher_g=gmax, p_value=min(max(p, 0.0), 1.0)))
out["fourier"] = fo

# 7 chaos: BDS on GJR-standardised residuals, largest Lyapunov exponent (Rosenstein)
from statsmodels.tsa.stattools import bds
def lyap(x, m=5, tau=1, steps=20):
    N = len(x) - (m - 1) * tau; Y = np.stack([x[i: i + N] for i in range(0, m * tau, tau)], 1)[:2000]
    D = np.sqrt(((Y[:, None] - Y[None]) ** 2).sum(-1)); n = len(Y)
    for i in range(n): D[i, max(0, i - 10): i + 11] = np.inf
    nn = D.argmin(1); div = []
    for k in range(1, steps):
        ok = (np.arange(n) + k < n) & (nn + k < n)
        dd = np.linalg.norm(Y[np.arange(n)[ok] + k] - Y[nn[ok] + k], axis=1); div.append(np.mean(np.log(dd[dd > 0])))
    return float(np.polyfit(np.arange(1, steps), div, 1)[0])
ch = []
for sym in ["nifty", "banknifty"]:
    r = np.log(c.daily(sym).close).diff().dropna().values * 100
    res = mv.garch_fit(r, gjr=True); w, a, b, gg, _ = mv._unpack(res.x, True, False)
    z = r / np.sqrt(mv._gjr_filter((w, a, b, gg), r, True))
    st, p = bds(r[-3000:], 3); st2, p2 = bds(z[-3000:], 3)
    sh = np.random.default_rng(c.SEED).permutation(z[-3000:])
    ch.append(dict(index=sym, bds_raw_p=[float(v) for v in p], bds_gjr_resid_p=[float(v) for v in p2],
                   lyapunov=lyap(z[-3000:]), lyapunov_shuffled=lyap(sh)))
out["chaos"] = ch

# 8 topology: persistent homology (Gidea-Katz) of NIFTY/BANKNIFTY/VIX returns
from ripser import ripser
x = pd.DataFrame({"n": np.log(c.daily("nifty").close).diff(), "b": np.log(c.daily("banknifty").close).diff(),
                  "v": np.log(c.vix()).diff()}).dropna()
x = (x - x.mean()) / x.std()
W = 50; norm = []
for i in range(W, len(x)):
    dg = ripser(x.values[i - W: i], maxdim=1)["dgms"][1]
    norm.append(float(np.sum(dg[:, 1] - dg[:, 0])) if len(dg) else 0.0)
tn = pd.Series(norm, index=x.index[W:])
rv20 = np.log(c.daily("nifty").close).diff().rolling(20).std().shift(-20).reindex(tn.index)
vx = c.vix().reindex(tn.index)
ok = rv20.notna()
crash = pd.Timestamp("2020-03-23")
out["topology"] = dict(window=W, corr_norm_next20d_rv=float(np.corrcoef(tn[ok], rv20[ok])[0, 1]),
                       corr_vix_next20d_rv=float(np.corrcoef(vx[ok], rv20[ok])[0, 1]),
                       partial_corr_norm_given_vix=float(np.corrcoef(
                           tn[ok] - np.polyval(np.polyfit(vx[ok], tn[ok], 1), vx[ok]),
                           rv20[ok] - np.polyval(np.polyfit(vx[ok], rv20[ok], 1), vx[ok]))[0, 1]),
                       norm_pctile_on_2020_02_21=float((tn[:"2020-02-21"] < tn[:"2020-02-21"].iloc[-1]).mean()),
                       vix_pctile_on_2020_02_21=float((vx[:"2020-02-21"] < vx[:"2020-02-21"].iloc[-1]).mean()))
tn.to_csv(f"{c.OUT}/tda_norm.csv")

# 9 optimisers on the GJR likelihood (items 40-42)
r = np.log(c.daily("nifty").close).diff().dropna().values * 100
f = lambda xx: mv.garch_nll(xx, r, True, False)
x0 = np.array([np.log(r.var() * 0.05), -1.5, 1.5, -1.5])
def num_grad(fun, xx, h=1e-5):
    return np.array([(fun(xx + h * e) - fun(xx - h * e)) / (2 * h) for e in np.eye(len(xx))])
opt = []
for meth in ["BFGS", "Nelder-Mead", "L-BFGS-B"]:
    t0 = time.time(); rr = optimize.minimize(f, x0, method=meth, options={"maxiter": 5000})
    opt.append(dict(method=meth, nll=float(rr.fun), iterations=int(rr.nit), evaluations=int(rr.nfev),
                    converged_flag=bool(rr.success), seconds=time.time() - t0, params=[float(v) for v in mv._unpack(rr.x, True, False)[:4]]))
for nm, stoch in [("gradient descent", False), ("SGD (random 1000-day chunks)", True)]:
    t0 = time.time(); xx = x0.copy(); gq = np.random.default_rng(c.SEED); lr0 = 0.05; it = 0
    for it in range(1, 3001):
        if stoch:
            s = gq.integers(0, len(r) - 1000); fun = lambda z: mv.garch_nll(z, r[s:s + 1000], True, False) * len(r) / 1000
        else:
            fun = f
        gr = num_grad(fun, xx); gr = gr / max(1.0, np.linalg.norm(gr) / 100)   # clipped
        xx = xx - lr0 / np.sqrt(it) * gr / len(r) * 100
        if not stoch and np.linalg.norm(gr) < 1e-2: break
    opt.append(dict(method=nm, nll=float(f(xx)), iterations=it, evaluations=it * 8, converged_flag=bool(np.linalg.norm(num_grad(f, xx)) < 1.0),
                    seconds=time.time() - t0, params=[float(v) for v in mv._unpack(xx, True, False)[:4]]))
out["optimisers"] = opt
json.dump(out, open(f"{c.OUT}/maths_tests.json", "w"), indent=1, default=float)
for k, v in out.items():
    print("==", k); print(pd.DataFrame(v if isinstance(v, list) else [v]).round(4).to_string(index=False))
