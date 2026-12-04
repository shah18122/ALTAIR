"""Family A: next-session variance forecasts, walk-forward, scored by QLIKE vs HAR.
Usage: python3 vol_study.py [nifty banknifty]"""
import sys, json, warnings
import numpy as np, pandas as pd
import common as c, models_vol as mv
warnings.filterwarnings("ignore")
STEP = 21; START = pd.Timestamp("2018-07-01"); CAL = 250


def features(sym):
    d = c.realised(sym)
    dr = c.daily(sym); r = np.log(dr.close).diff().dropna() * 100      # % returns 2005+
    v = c.vix().reindex(d.index).ffill()
    F = pd.DataFrame(index=d.index)
    F["lrv_d"] = np.log(d.rv); F["lrv_w"] = np.log(d.rv.rolling(5).mean()); F["lrv_m"] = np.log(d.rv.rolling(22).mean())
    F["lbv_d"] = np.log(d.bv); F["lbv_w"] = np.log(d.bv.rolling(5).mean()); F["lbv_m"] = np.log(d.bv.rolling(22).mean())
    F["jshare"] = np.maximum(d.rv_in - d.bv, 0) / d.rv_in
    F["jcount"] = (d.jz > 3.09).astype(float).rolling(66).sum()            # Poisson jump count, 3 months
    F["lvix"] = np.log(v)
    F["ret"] = d.ret; F["aret"] = d.ret.abs(); F["neg"] = (d.ret < 0).astype(float)
    F["wday"] = d.index.weekday.astype(float)
    rr = r.reindex(r.index[r.index <= d.index[-1]])
    hs = pd.Series([mv.hurst_dfa(rr.values[i - 250:i]) if i >= 250 else np.nan for i in range(1, len(rr) + 1)], index=rr.index)
    F["hurst"] = hs.reindex(F.index)
    y = d.rv.shift(-1).rename("y")
    return F, y, r, d


HAR = ["lrv_d", "lrv_w", "lrv_m"]
SETS = {"HAR": HAR, "A4 HAR+VIX": HAR + ["lvix"], "A5 HAR-J": ["lbv_d", "lbv_w", "lbv_m", "jshare", "jcount"],
        "A9 HAR+Hurst": HAR + ["hurst"]}
TREE = HAR + ["lbv_d", "jshare", "jcount", "lvix", "hurst", "ret", "aret", "neg", "wday"]


def ols_fit(X, y):
    X1 = np.c_[np.ones(len(X)), X]; b = np.linalg.lstsq(X1, y, rcond=None)[0]; return lambda Z: np.c_[np.ones(len(Z)), Z] @ b


def tree_fit(kind):
    def f(X, y):
        if kind == "xgb":
            import xgboost as xgb
            m = xgb.XGBRegressor(n_estimators=300, max_depth=3, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
                                 random_state=c.SEED, n_jobs=4, verbosity=0)
        elif kind == "cat":
            from catboost import CatBoostRegressor
            m = CatBoostRegressor(iterations=300, depth=4, learning_rate=0.05, random_seed=c.SEED, verbose=0, thread_count=4)
        else:
            from sklearn.ensemble import RandomForestRegressor
            m = RandomForestRegressor(n_estimators=200, min_samples_leaf=20, max_features=0.5, random_state=c.SEED, n_jobs=4)
        m.fit(X, y); return m.predict
    return f


def seq(F, idx_pos, mu, sd):
    cols = ["lrv_d", "lbv_d", "ret", "lvix"]
    A = ((F[cols].values - mu) / sd)
    return np.stack([A[i - 21:i + 1] for i in idx_pos])


def att_fit(F, tr_pos):
    cols = ["lrv_d", "lbv_d", "ret", "lvix"]
    mu = F[cols].values[tr_pos].mean(0); sd = F[cols].values[tr_pos].std(0) + 1e-9
    return mu, sd


def logmodel_forecast(fitter, Xtr, ytr, Xte):
    """Fit on log target; calibrate the level on an inner 250-day holdout (fair to every model)."""
    ly = np.log(ytr)
    p_in = fitter(Xtr[:-CAL], ly[:-CAL])(Xtr[-CAL:])
    k = np.mean(ytr[-CAL:]) / np.mean(np.exp(p_in))
    return np.exp(fitter(Xtr, ly)(Xte)) * k


def run(sym):
    F, y, r, d = features(sym)
    ok = F.notna().all(1) & y.notna()
    F = F[ok]; y = y[ok]
    dates = F.index; pos_all = np.arange(len(dates))
    # Pre-registered start was 2018-07; FYERS 5m starts 2018-01, so the first forecast
    # waits for 500 training sessions (deviation recorded in RESULTS.md).
    test_pos = pos_all[(dates >= START) & (pos_all >= 500)]
    out = {k: np.full(len(dates), np.nan) for k in
           ["RW", "MEAN22", "HAR", "A1 GARCH", "A2 GJR", "A3 GJR-t", "A4 HAR+VIX", "A5 HAR-J", "A6 Merton",
            "A7 Kalman", "A8 HMM", "A9 HAR+Hurst", "A10 XGBoost", "A11 CatBoost", "A12 RandomForest", "A13 Attention"]}
    conv = []
    gx = {}
    rv_ = d.rv.reindex(dates).values
    for b0 in range(0, len(test_pos), STEP):
        blk = test_pos[b0:b0 + STEP]; t0 = blk[0]
        tr = pos_all[:t0]; tr = tr[tr >= 21]
        Xd = F.values; ytr = y.values[tr]
        out["RW"][blk] = rv_[blk]
        out["MEAN22"][blk] = np.exp(F.lrv_m.values[blk])
        for name, cols in SETS.items():
            Xc = F[cols].values
            out[name][blk] = logmodel_forecast(ols_fit, Xc[tr], ytr, Xc[blk])
        for name, kind in [("A10 XGBoost", "xgb"), ("A11 CatBoost", "cat"), ("A12 RandomForest", "rf")]:
            Xc = F[TREE].values
            out[name][blk] = logmodel_forecast(tree_fit(kind), Xc[tr], ytr, Xc[blk])
        # attention over 22-day sequences
        mu, sd = att_fit(F, tr)
        tr_s = tr[tr >= 21]
        def att(Xp, ly, _mu=mu, _sd=sd):
            m = mv.Attention(4, 16, c.SEED).fit(Xp, ly - ly.mean(), epochs=25)
            mean = ly.mean(); return lambda Z: m.predict(Z) + mean
        S_tr = seq(F, tr_s, mu, sd); S_te = seq(F, blk, mu, sd)
        out["A13 Attention"][blk] = logmodel_forecast(att, S_tr, y.values[tr_s], S_te)
        # daily-return models: fit on % returns up to the last training day, filter through the block
        t_last = dates[t0 - 1]
        rr = r[r.index <= t_last].values
        rv_cal = y.values[tr][-500:]
        for name, gj, td in [("A1 GARCH", 0, 0), ("A2 GJR", 1, 0), ("A3 GJR-t", 1, 1)]:
            res = mv.garch_fit(rr, gjr=gj, t_dist=td, x0=gx.get(name))
            gx[name] = res.x; conv.append((sym, name, str(t_last.date()), bool(res.success), int(res.nit)))
            w, a, bb, g, nu = mv._unpack(res.x, gj, td)
            full = r[r.index <= dates[blk[-1]]].values
            h = mv._gjr_filter((w, a, bb, g), full, True)
            e = full; hn = w + (a + g * (e < 0)) * e * e + bb * h        # next-day variance after each day
            hs = pd.Series(hn, index=r.index[r.index <= dates[blk[-1]]])
            k = np.mean(rv_cal) / np.mean(hs.reindex(dates[tr][-500:]).values)
            out[name][blk] = hs.reindex(dates[blk]).values * k
        if b0 % (STEP * 3) == 0 or "A6" not in gx:
            mvar, mres = mv.merton_fit(rr[-500:]); gx["A6"] = mvar
        out["A6 Merton"][blk] = np.mean(rv_cal)    # constant: calibrated level (= 500-day mean RV)
        # Kalman on log RV
        lr = F.lrv_d.values
        (q, rr_), kres = mv.kalman_fit(lr[tr][-1000:])
        xs, P, _ = mv.kalman_local_level(lr[:blk[-1] + 1], q, rr_)
        kcal = np.mean(ytr[-500:]) / np.mean(np.exp(xs[tr][-500:]))
        out["A7 Kalman"][blk] = np.exp(xs[blk]) * kcal
        # HMM on daily returns
        if b0 % (STEP * 3) == 0 or "hmm" not in gx:
            gx["hmm"] = mv.hmm_fit(rr[-2500:])
        hm = gx["hmm"]; fullr = r[r.index <= dates[blk[-1]]]
        seg = fullr.values[-(len(fullr[fullr.index > t_last]) + 1000):]
        segi = fullr.index[-len(seg):]
        B = __import__("scipy").stats.norm.pdf(seg[:, None], hm["mu"], hm["sd"]) + 1e-300
        a_ = hm["pi"].copy(); vs = []
        for t in range(len(seg)):
            a_ = (a_ @ hm["A"]) * B[t] if t else a_ * B[0]; a_ /= a_.sum()
            p1 = a_ @ hm["A"]; m1 = p1 @ hm["mu"]
            vs.append(p1 @ (hm["sd"] ** 2 + hm["mu"] ** 2) - m1 ** 2)
        vs = pd.Series(vs, index=segi)
        k = np.mean(rv_cal) / np.mean(vs.reindex(dates[tr][-500:]).dropna().values)
        out["A8 HMM"][blk] = vs.reindex(dates[blk]).values * k
        print(sym, dates[t0].date(), flush=True) if b0 % (STEP * 10) == 0 else None
    res = pd.DataFrame(out, index=dates).iloc[test_pos]
    res["y"] = y.values[test_pos]
    res.to_csv(f"{c.OUT}/vol_forecasts_{sym}.csv.gz")
    pd.DataFrame(conv, columns=["sym", "model", "fit_to", "converged", "iterations"]).to_csv(f"{c.OUT}/vol_fit_convergence_{sym}.csv", index=False)
    return res


if __name__ == "__main__":
    for s in (sys.argv[1:] or ["nifty", "banknifty"]):
        run(s)
