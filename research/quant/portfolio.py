"""Family D: efficient frontier, min variance, max Sharpe, Black-Litterman, PCA on 33 FYERS stocks;
Carhart-style factor regression. Monthly rebalance, long only, 20 bp per unit turnover."""
import glob, os, json, warnings
import numpy as np, pandas as pd
from scipy import optimize
import common as c
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
warnings.filterwarnings("ignore")
COST = 0.002; CAP = 0.20; FAILS = []

px = {}; vol = {}
for f in sorted(glob.glob(f"{c.DATA}/research/flows/fyers_daily/*.csv")):
    s = os.path.basename(f)[:-4]
    if s == "TMCV": continue                                 # listed 2025 (demerger), too short
    d = pd.read_csv(f, parse_dates=["date"]).set_index("date")
    px[s] = d.close; vol[s] = d.close * d.volume
P = pd.DataFrame(px).sort_index(); TV = pd.DataFrame(vol).reindex(P.index)
R = np.log(P).diff()
ca = (R.abs() > 0.2) & (R.sub(R.median(1), axis=0).abs() > 0.2)     # splits/bonus/demerger: not adjusted by FYERS
R = R.mask(ca, 0.0).fillna(0.0)
mkt = np.log(c.daily("nifty").close).diff().reindex(R.index).fillna(0.0)


def lw_cov(X):
    """Ledoit-Wolf shrinkage to constant correlation is overkill here; shrink to scaled identity (LW 2004)."""
    X = X - X.mean(0); n, p = X.shape; S = X.T @ X / n
    mu = np.trace(S) / p; d2 = np.sum((S - mu * np.eye(p)) ** 2)
    b2 = min(d2, sum(np.sum((np.outer(x, x) - S) ** 2) for x in X) / n ** 2)
    return (b2 / d2) * mu * np.eye(p) + (1 - b2 / d2) * S


def solve(fun, n):
    cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}]
    r = optimize.minimize(fun, np.ones(n) / n, method="SLSQP", bounds=[(0, CAP)] * n, constraints=cons, options={"maxiter": 500})
    FAILS.append(not r.success)
    return r.x if r.success else np.ones(n) / n


def max_sharpe(mu, S):
    return solve(lambda w: -(w @ mu) / np.sqrt(w @ S @ w), len(mu))


def frontier(mu, S, pts=30):
    """mu in % a year, S in %^2 a year. Upper branch: from the minimum-variance portfolio up."""
    n = len(mu); w0 = solve(lambda w: w @ S @ w, n); out = [(float(np.sqrt(w0 @ S @ w0)), float(w0 @ mu))]
    hi = np.sort(mu)[-int(1 / CAP):].mean()                 # best return reachable with the 20 % cap
    for tgt in np.linspace(w0 @ mu, hi, pts)[1:]:
        cons = [{"type": "eq", "fun": lambda w: w.sum() - 1}, {"type": "eq", "fun": lambda w, t=tgt: w @ mu - t}]
        r = optimize.minimize(lambda w: w @ S @ w, w0, method="SLSQP", bounds=[(0, CAP)] * n, constraints=cons, options={"maxiter": 500})
        if r.success: out.append((float(np.sqrt(r.x @ S @ r.x)), float(r.x @ mu)))
    return out


ends = R.groupby(R.index.to_period("M")).apply(lambda x: x.index[-1]).values
names = ["EW", "D1 MinVariance", "D2 MaxSharpe (frontier)", "D3 BlackLitterman", "D4 PCA-3 risk"]
W = {k: [] for k in names}; rets = {k: [] for k in names}; mdates = []
prev = {k: np.zeros(R.shape[1]) for k in names}
for i, e in enumerate(ends[:-1]):
    hist = R[R.index <= e].iloc[-252:]
    if len(hist) < 252: continue
    X = hist.values; S = lw_cov(X) * 252 * 100; mu = X.mean(0) * 252 * 10; n = X.shape[1]   # scaled so SLSQP converges
    w = {"EW": np.ones(n) / n, "D1 MinVariance": solve(lambda w: w @ S @ w, n), "D2 MaxSharpe (frontier)": max_sharpe(mu, S)}
    # Black-Litterman: equal-weight prior, momentum (12-1) views
    lp = np.log(P[P.index <= e].ffill())
    mom = (lp.iloc[-21] - lp.iloc[-252]).values if len(lp) > 252 else np.zeros(n)
    zm = (mom - mom.mean()) / (mom.std() + 1e-12)
    pi = 2.5 * S @ (np.ones(n) / n); tau = 0.05
    Q = pi + 5.0 * zm; Om = np.diag(np.diag(tau * S))   # S in annual %^2 after scaling: 5 % a year per z of momentum
    A = np.linalg.inv(np.linalg.inv(tau * S) + np.linalg.inv(Om))
    mubl = A @ (np.linalg.inv(tau * S) @ pi + np.linalg.inv(Om) @ Q)
    w["D3 BlackLitterman"] = max_sharpe(mubl, S)
    lam, V = np.linalg.eigh(np.corrcoef(X.T)); V = V[:, ::-1][:, :3]; lam = lam[::-1][:3]
    wp = (np.abs(V) / np.sqrt(lam)).sum(1); w["D4 PCA-3 risk"] = wp / wp.sum()
    nxt = R[(R.index > e) & (R.index <= ends[i + 1])]
    for k in names:
        gross = float(np.log1p((np.expm1(nxt.values).sum(0) if False else (np.exp(nxt.values.sum(0)) - 1)) @ w[k]))
        to = np.abs(w[k] - prev[k]).sum(); prev[k] = w[k]
        rets[k].append(gross - COST * to); W[k].append(w[k])
    mdates.append(pd.Timestamp(ends[i + 1]))
M = pd.DataFrame(rets, index=mdates)
# Carhart-style factors (monthly, from the same 33 stocks)
fac = []
for i, e in enumerate(ends[:-1]):
    lp = np.log(P[P.index <= e].ffill())
    if len(lp) < 260: continue
    mom = lp.iloc[-21] - lp.iloc[-252]; tv = TV[TV.index <= e].iloc[-63:].mean()
    nxt = R[(R.index > e) & (R.index <= ends[i + 1])].sum()
    hi, lo = mom.quantile(2 / 3), mom.quantile(1 / 3); small, big = tv.quantile(1 / 3), tv.quantile(2 / 3)
    fac.append(dict(date=pd.Timestamp(ends[i + 1]), MKT=mkt[(mkt.index > e) & (mkt.index <= ends[i + 1])].sum(),
                    SIZE_proxy=nxt[tv <= small].mean() - nxt[tv >= big].mean(), MOM=nxt[mom >= hi].mean() - nxt[mom <= lo].mean()))
Fm = pd.DataFrame(fac).set_index("date").reindex(M.index).dropna()


def boot_p(a, b, B=5000, blk=6):
    g = np.random.default_rng(c.SEED); d0 = c.sharpe(a, 12) - c.sharpe(b, 12); n = len(a); ds = []
    for _ in range(B):
        idx = np.concatenate([(np.arange(s, s + blk) % n) for s in g.integers(0, n, n // blk + 1)])[:n]
        ds.append(c.sharpe(a[idx], 12) - c.sharpe(b[idx], 12))
    ds = np.array(ds); return float(np.mean(np.abs(ds - ds.mean()) >= abs(d0)))


rows = []
for k in names:
    for per, m in [("dev", M.index <= c.DEV_END), ("holdout", M.index > c.DEV_END)]:
        x = M[k][m].values; y = M["EW"][m].values
        rows.append(dict(portfolio=k, period=per, months=int(m.sum()), ret_pct_yr=1200 * x.mean(), vol_pct_yr=100 * x.std() * np.sqrt(12),
                         sharpe=c.sharpe(x, 12), sharpe_minus_ew=c.sharpe(x, 12) - c.sharpe(y, 12),
                         p_vs_ew=boot_p(x, y) if k != "EW" else np.nan))
D = pd.DataFrame(rows)
ho = D[(D.period == "holdout") & (D.portfolio != "EW")].copy(); ho["p_holm"] = c.holm(ho.p_vs_ew.values)
ho["PASS"] = (ho.sharpe_minus_ew > 0) & (ho.p_holm < 0.05)
car = []
for k in names:
    yv = M[k].reindex(Fm.index).values; X1 = np.c_[np.ones(len(Fm)), Fm.values]
    b, *_ = np.linalg.lstsq(X1, yv, rcond=None); e = yv - X1 @ b
    se = np.sqrt(np.diag(np.linalg.inv(X1.T @ X1)) * e.var(ddof=4))
    car.append(dict(portfolio=k, alpha_pct_yr=1200 * b[0], alpha_t=b[0] / se[0], beta_mkt=b[1], size_proxy=b[2], mom=b[3],
                    r2=1 - e.var() / yv.var()))
CA = pd.DataFrame(car)
X = R.iloc[-252:].values; S = lw_cov(X) * 252 * 1e4; mu = X.mean(0) * 252 * 100      # %^2 and % a year
fr = frontier(mu, S)
pts = {k: (float(np.sqrt(W[k][-1] @ S @ W[k][-1])), float(W[k][-1] @ mu)) for k in names}
json.dump(dict(frontier=fr, portfolios=pts, as_of=str(R.index[-1].date())), open(f"{c.OUT}/frontier_latest.json", "w"), indent=1)
D.to_csv(f"{c.OUT}/portfolio_scores.csv", index=False); ho.to_csv(f"{c.OUT}/portfolio_verdict.csv", index=False)
CA.to_csv(f"{c.OUT}/carhart_style.csv", index=False)
pd.set_option("display.width", 220)
print(D.round(3).to_string(index=False)); print(ho.round(3).to_string(index=False)); print(CA.round(3).to_string(index=False))
print("corporate-action days zeroed:", int(ca.values.sum()), "optimiser fails:", sum(FAILS), "of", len(FAILS))

fig, ax = plt.subplots(figsize=(7, 4.5), dpi=150)
ax.plot([a for a, b in fr], [b for a, b in fr], color="#2a6fdb", lw=2, label="Efficient frontier (long only, max 20 % a stock)")
for k, (sd, rt) in pts.items(): ax.scatter(sd, rt, s=45, zorder=3, label=f"{k} (this month's weights)")
ax.set_xlabel("Risk, % a year"); ax.set_ylabel("Return, % a year")
ax.set_title(f"33 FYERS stocks, last 252 days to {R.index[-1].date()} (in-sample: hindsight frontier)", fontsize=9)
ax.grid(alpha=.3); ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(f"{c.OUT}/efficient_frontier.png")
