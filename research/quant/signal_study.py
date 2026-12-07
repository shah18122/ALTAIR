"""Family B: daily direction signals, next-session open->close, 4 bp round trip.
Walk-forward yearly refit; dev 2010-2022, holdout 2023+. Deflated Sharpe, PBO (CSCV), Holm."""
import warnings
import numpy as np, pandas as pd
from scipy import optimize
import common as c, models_vol as mv
warnings.filterwarnings("ignore")
COST = 0.0004


def frame(sym):
    d = c.daily(sym)
    d = d[d.open > 0]
    F = pd.DataFrame(index=d.index)
    lc = np.log(d.close); r = lc.diff()
    F["r1"] = r; F["r5"] = lc.diff(5); F["r20"] = lc.diff(20)
    F["rv20"] = r.rolling(20).std(); F["rng"] = np.log(d.high / d.low)
    v = c.vix().reindex(d.index)
    F["dvix"] = np.log(v).diff().fillna(0.0)       # VIX starts 2010: 0 before (stated)
    F["wday"] = d.index.weekday.astype(float)
    F["z20"] = (d.close - d.close.rolling(20).mean()) / d.close.rolling(20).std()
    F["brk"] = np.sign((d.close > d.high.shift(1).rolling(20).max()).astype(int) - (d.close < d.low.shift(1).rolling(20).min()).astype(int))
    F["oc_next"] = np.log(d.close / d.open).shift(-1)
    return F.dropna(subset=["r20", "rv20", "z20"]), lc, r.dropna()


X_COLS = ["r1", "r5", "r20", "rv20", "rng", "dvix", "wday"]


def logit_gd(X, y, iters=3000, lr=0.1, l2=1e-3):
    """Logistic regression by plain gradient descent (item 41)."""
    mu = X.mean(0); sd = X.std(0) + 1e-12; Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    w = np.zeros(Z.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z @ w)); g = Z.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]]
        w -= lr * g
    return lambda Q: 1 / (1 + np.exp(-np.c_[np.ones(len(Q)), (Q - mu) / sd] @ w))


def clf(kind):
    if kind == "rf":
        from sklearn.ensemble import RandomForestClassifier
        return RandomForestClassifier(300, min_samples_leaf=50, max_features=0.5, random_state=c.SEED, n_jobs=4)
    if kind == "xgb":
        import xgboost as xgb
        return xgb.XGBClassifier(n_estimators=300, max_depth=3, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                                 random_state=c.SEED, n_jobs=4, verbosity=0)
    from catboost import CatBoostClassifier
    return CatBoostClassifier(iterations=300, depth=4, learning_rate=0.05, random_seed=c.SEED, verbose=0, thread_count=4)


def kalman_trend(y, q1, q2, r):
    """Local linear trend; returns filtered slope after each observation."""
    x = np.array([y[0], 0.0]); P = np.eye(2); T = np.array([[1, 1], [0, 1]]); Q = np.diag([q1, q2])
    sl = np.empty(len(y)); ll = 0.0
    for t in range(len(y)):
        x = T @ x; P = T @ P @ T.T + Q
        S = P[0, 0] + r; K = P[:, 0] / S; v = y[t] - x[0]
        ll += -0.5 * (np.log(2 * np.pi * S) + v * v / S)
        x = x + K * v; P = P - np.outer(K, P[0]); sl[t] = x[1]
    return sl, ll


def run(sym):
    F, lc, r = frame(sym)
    years = range(2010, F.index[-1].year + 1)
    pos = {k: pd.Series(0.0, index=F.index) for k in
           ["B1 Logistic-GD", "B2 RandomForest", "B3 XGBoost", "B4 CatBoost", "B5 XGB+IsoForest", "B6 Kalman trend",
            "B7 HMM regime", "B8 Hurst switch", "B9 Convergence", "B10 Non-convergence", "B11 Fourier cycle", "B12 Attention"]}
    for Y in years:
        tr = F[(F.index < f"{Y}-01-01") & (F.index >= "2006-01-01")].dropna(subset=["oc_next"])
        te = F[(F.index >= f"{Y}-01-01") & (F.index < f"{Y + 1}-01-01")]
        if len(te) == 0: continue
        Xtr = tr[X_COLS].values; ytr = (tr.oc_next.values > 0).astype(int); Xte = te[X_COLS].values
        pos["B1 Logistic-GD"][te.index] = np.where(logit_gd(Xtr, ytr)(Xte) > 0.5, 1, -1)
        px = None
        for nm, k in [("B2 RandomForest", "rf"), ("B3 XGBoost", "xgb"), ("B4 CatBoost", "cat")]:
            m = clf(k).fit(Xtr, ytr); p = m.predict_proba(Xte)[:, 1]
            pos[nm][te.index] = np.where(p > 0.5, 1, -1)
            if k == "xgb": px = p
        from sklearn.ensemble import IsolationForest
        iso = IsolationForest(n_estimators=300, contamination=0.05, random_state=c.SEED).fit(Xtr)
        pos["B5 XGB+IsoForest"][te.index] = np.where(iso.predict(Xte) == -1, 0, np.where(px > 0.5, 1, -1))
        # Kalman local linear trend on log close (MLE on last 1000 days)
        ytr_l = lc[lc.index < f"{Y}-01-01"].values[-1000:]
        f = lambda z: -kalman_trend(ytr_l, *np.exp(z))[1]
        q = np.exp(optimize.minimize(f, np.log([1e-4, 1e-7, 1e-5]), method="Nelder-Mead", options={"maxiter": 600}).x)
        seg = lc[(lc.index < f"{Y + 1}-01-01")].values[-(len(te) + 1000):]
        sl, _ = kalman_trend(seg, *q)
        pos["B6 Kalman trend"][te.index] = np.sign(sl[-len(te):])
        # HMM
        rtr = r[r.index < f"{Y}-01-01"].values[-2500:]
        hm = mv.hmm_fit(rtr)
        rs = r[r.index < f"{Y + 1}-01-01"]
        seg = rs.values[-(len(te) + 500):]; segi = rs.index[-len(seg):]
        from scipy import stats
        B = stats.norm.pdf(seg[:, None], hm["mu"], hm["sd"]) + 1e-300
        a = hm["pi"].copy(); sig = []
        for t in range(len(seg)):
            a = (a @ hm["A"]) * B[t] if t else a * B[0]; a /= a.sum(); sig.append(np.sign((a @ hm["A"]) @ hm["mu"]))
        pos["B7 HMM regime"][te.index] = pd.Series(sig, index=segi).reindex(te.index).values
        # Hurst switch, Fourier and the rule signals
        for t in te.index:
            i = r.index.get_loc(t)
            H = mv.hurst_dfa(r.values[i - 249:i + 1]) if i >= 250 else 0.5
            pos["B8 Hurst switch"][t] = np.sign(F.r20[t]) if H > 0.55 else (-np.sign(F.r5[t]) if H < 0.45 else 0.0)
            j = lc.index.get_loc(t)
            w = lc.values[j - 127:j + 1]; tt = np.arange(128)
            w = w - np.polyval(np.polyfit(tt, w, 1), tt)
            sp = np.fft.rfft(w); k = 1 + np.argmax(np.abs(sp[1:]))
            comp = lambda s: (sp[k] * np.exp(2j * np.pi * k * s / 128)).real
            pos["B11 Fourier cycle"][t] = np.sign(comp(128) - comp(127))
        pos["B9 Convergence"][te.index] = np.where(te.z20 > 1, -1, np.where(te.z20 < -1, 1, 0))
        pos["B10 Non-convergence"][te.index] = te.brk.values
        # attention on 22-day sequences
        cols = ["r1", "rng", "dvix", "rv20"]; A = F[cols].values
        itr = np.where((F.index < f"{Y}-01-01") & (F.index >= "2006-01-01") & F.oc_next.notna().values)[0]; itr = itr[itr >= 21]
        ite = np.where((F.index >= f"{Y}-01-01") & (F.index < f"{Y + 1}-01-01"))[0]
        mu = A[itr].mean(0); sd = A[itr].std(0) + 1e-12; An = (A - mu) / sd
        S = lambda idx: np.stack([An[i - 21:i + 1] for i in idx])
        yv = F.oc_next.values[itr]; ys = yv.std()
        m = mv.Attention(4, 16, c.SEED).fit(S(itr), (yv - yv.mean()) / ys, epochs=15)
        pos["B12 Attention"][F.index[ite]] = np.sign(m.predict(S(ite)) * ys + yv.mean())
        print(sym, Y, flush=True)
    P = pd.DataFrame(pos)
    pnl = P.mul(F.oc_next, axis=0) - COST * P.abs()
    pnl = pnl[(pnl.index >= "2010-01-01") & F.oc_next.notna()]
    pnl.columns = [f"{sym}:{k}" for k in pnl.columns]
    return pnl, P


if __name__ == "__main__":
    allp = []; trades = []
    for s in ["nifty", "banknifty"]:
        p, P = run(s); allp.append(p)
        P.columns = [f"{s}:{k}" for k in P.columns]; trades.append(P)
    M = pd.concat(allp, axis=1).fillna(0.0)
    M.to_csv(f"{c.OUT}/signal_daily_pnl.csv.gz")
    dev = M[M.index <= c.DEV_END]; ho = M[M.index > c.DEV_END]
    sr_trials = (ho.mean() / ho.std(ddof=1)).values
    rows = []
    for k in M.columns:
        t, p = c.newey_west_t(ho[k].values, 5)
        rows.append(dict(trial=k, dev_sharpe=c.sharpe(dev[k]), holdout_sharpe=c.sharpe(ho[k]),
                         holdout_bp_day=1e4 * ho[k].mean(), days_in_market=float((ho[k] != 0).mean()),
                         t=t, p=p, dsr=c.deflated_sharpe(ho[k].values, sr_trials)))
    R = pd.DataFrame(rows); R["p_holm"] = c.holm(R.p.values)
    R["PASS"] = (R.dev_sharpe > 0) & (R.holdout_sharpe > 0) & (R.dsr > 0.95) & (R.p_holm < 0.05)
    pbo = c.pbo_cscv(dev.values, 16)
    R.to_csv(f"{c.OUT}/signal_verdict.csv", index=False)
    with open(f"{c.OUT}/signal_pbo.txt", "w") as fh:
        fh.write(f"PBO (CSCV, 16 blocks, dev 2010-2022, {M.shape[1]} trials) = {pbo:.3f}\n")
    pd.set_option("display.width", 200)
    print(R.round(3).to_string(index=False)); print("PBO", round(pbo, 3))
