"""Hawkes process on big 5-minute moves (addendum 2026-12-07 in HYPOTHESES.md).
H1 self-excitation vs Poisson (holdout log-likelihood); H2 daily vol HAR+Hawkes; H3 next-hour vol."""
import json, warnings
import numpy as np, pandas as pd
from scipy import optimize
import common as c, vol_study as vs
warnings.filterwarnings("ignore")
SESSION = 375.0; STEP = 21


def events(sym):
    b = c.intraday(sym)
    b = b[(b.index.time >= pd.Timestamp("09:20").time()) & (b.index.time <= pd.Timestamp("15:25").time())]
    day = b.index.normalize()
    r = np.log(b.close).groupby(day).diff()            # within-day only
    df = pd.DataFrame({"r": r, "day": day, "slot": b.index.hour * 60 + b.index.minute - 555}).dropna()
    df = df[df.slot >= 0]
    W = df.pivot_table(index="day", columns="slot", values="r").abs()
    med = W.rolling(40, min_periods=30).median().shift(1)          # causal: previous 40 sessions
    big = (W > 4 * med)
    days = W.index; di = {d: i for i, d in enumerate(days)}
    df["dix"] = df.day.map(di)
    df["t"] = df.dix * SESSION + df.slot + 5.0                       # bar end, trading minutes
    df["big"] = [bool(big.at[d, s]) if not np.isnan(med.at[d, s]) else False for d, s in zip(df.day, df.slot)]
    df["valid"] = [not np.isnan(med.at[d, s]) for d, s in zip(df.day, df.slot)]
    return df[df.valid].reset_index(drop=True), days


from numba import njit


@njit(cache=True)
def _loglam(t, s, mu, a, b):
    A = 0.0; ll = 0.0
    for i in range(len(t)):
        if i > 0:
            A = np.exp(-b * (t[i] - t[i - 1])) * (1.0 + A)
        ll += np.log(mu * s[i] + a * b * A)
    return ll


def hawkes_ll(x, t, T0, T1, base=None, base_int=None):
    """Exponential Hawkes on [T0, T1]. lambda = mu*s(t) + a*b*sum exp(-b(t-ti)). x = log(mu), logit(a), log(b)."""
    mu = np.exp(x[0]); a = 1 / (1 + np.exp(-x[1])); b = np.exp(x[2])
    t = np.asarray(t, float)
    s = np.ones(len(t)) if base is None else np.asarray(base, float)
    ll = _loglam(t, s, mu, a, b)
    comp = mu * ((T1 - T0) if base_int is None else base_int) + a * np.sum(1 - np.exp(-b * (T1 - t)))
    return ll - comp


def hawkes_fit(t, T0, T1, base=None, base_int=None, x0=None):
    x0 = np.array([np.log(len(t) / (T1 - T0) * 0.5), 0.0, np.log(1 / 30)]) if x0 is None else x0
    res = optimize.minimize(lambda x: -hawkes_ll(x, t, T0, T1, base, base_int), x0, method="BFGS")
    return res


def intensity_at(x, t_ev, when, base_now=1.0):
    mu = np.exp(x[0]); a = 1 / (1 + np.exp(-x[1])); b = np.exp(x[2])
    out = np.empty(len(when)); j = 0; A = 0.0; last = None
    for k, w in enumerate(when):                        # when sorted; events strictly before w count
        while j < len(t_ev) and t_ev[j] <= w:
            A = (np.exp(-b * (t_ev[j] - last)) * A if last is not None else 0.0) + 1.0; last = t_ev[j]; j += 1
        out[k] = mu * (base_now if np.isscalar(base_now) else base_now[k]) + (a * b * A * np.exp(-b * (w - last)) if last is not None else 0.0)
    return out


def run(sym):
    df, days = events(sym)
    dev = df[df.day <= c.DEV_END]; ho = df[df.day > c.DEV_END]
    res = {}
    # ---------- H1 ----------
    T0d, T1d = dev.t.min() - 5, dev.t.max(); T0h, T1h = ho.t.min() - 5, ho.t.max()
    td = dev.t[dev.big].values; th = ho.t[ho.big].values
    lam0 = len(td) / len(dev) / 5.0                                     # events per minute
    slot_rate = dev.groupby("slot").big.mean() / 5.0
    def pois_ll(t_ev, frame, rate_by_slot=None):
        if rate_by_slot is None:
            return len(t_ev) * np.log(lam0) - lam0 * 5.0 * len(frame)
        rs = frame.slot.map(rate_by_slot).values
        return float(np.sum(np.log(rs[frame.big.values]))) - float(np.sum(rs * 5.0))
    hx = hawkes_fit(td, T0d, T1d)
    s_dev = (dev.slot[dev.big].map(slot_rate) / lam0).values; s_ho = (ho.slot[ho.big].map(slot_rate) / lam0).values
    bint_dev = float((dev.slot.map(slot_rate) / lam0 * 5.0).sum()); bint_ho = float((ho.slot.map(slot_rate) / lam0 * 5.0).sum())
    hxs = hawkes_fit(td, T0d, T1d, s_dev, bint_dev)
    gap_ho = len(ho) * 5.0                                               # observed minutes (compensator over bars)
    H1 = dict(events_dev=len(td), events_holdout=len(th), event_rate_pct_bars=100 * dev.big.mean(),
              branching_ratio=float(1 / (1 + np.exp(-hx.x[1]))), decay_half_life_min=float(np.log(2) / np.exp(hx.x[2])),
              branching_ratio_tod=float(1 / (1 + np.exp(-hxs.x[1]))), half_life_tod_min=float(np.log(2) / np.exp(hxs.x[2])),
              converged=[bool(hx.success), bool(hxs.success)])
    ll = {"Poisson constant": pois_ll(th, ho), "Poisson time-of-day": pois_ll(th, ho, slot_rate),
          "Hawkes": hawkes_ll(hx.x, th, T0h, T1h),
          "Hawkes + time-of-day": hawkes_ll(hxs.x, th, T0h, T1h, s_ho, bint_ho)}
    # the clock includes no overnight minutes, so T1-T0 equals observed minutes up to removed bars
    H1["holdout_loglik_per_event"] = {k: v / len(th) for k, v in ll.items()}
    H1["observed_vs_clock_minutes"] = [gap_ho, float(T1h - T0h)]
    res["H1"] = H1
    # ---------- walk-forward Hawkes params, for H2 and H3 ----------
    dl = list(days); first = 500
    params = {}
    x0 = None
    for k in range(first, len(days), STEP):
        tr = df[df.dix < k]; te_ = tr.t[tr.big].values
        r_ = hawkes_fit(te_, tr.t.min() - 5, tr.t.max(), x0=x0); x0 = r_.x
        for j in range(k, min(k + STEP, len(days))): params[j] = r_.x
    ev_all = df.t[df.big].values
    # ---------- H2: daily ----------
    F, y, r, d = vs.features(sym)
    ok = F.notna().all(1) & y.notna(); F = F[ok]; y = y[ok]
    close_t = {i: i * SESSION + SESSION for i in range(len(days))}
    lam = pd.Series(np.nan, index=F.index)
    for dt in F.index:
        if dt not in set(dl): continue
    dmap = {dd: i for i, dd in enumerate(days)}
    keys = [(dt, dmap.get(dt)) for dt in F.index]
    for dt, i in keys:
        if i is None or i + 1 not in params: continue
        x = params[i + 1]                                               # params fitted before the forecast day
        lam[dt] = intensity_at(x, ev_all[ev_all <= close_t[i]], [close_t[i] + 1e-9])[0]
    F["lhawkes"] = np.log(lam)
    keep = F.lhawkes.notna(); F2 = F[keep]; y2 = y[keep]
    dates = F2.index; pos = np.arange(len(dates)); test = pos[pos >= 250]
    fh = np.full(len(dates), np.nan); fc = np.full(len(dates), np.nan)
    for b0 in range(0, len(test), STEP):
        blk = test[b0:b0 + STEP]; tr = pos[:blk[0]]
        for cols, out in [(vs.HAR, fh), (vs.HAR + ["lhawkes"], fc)]:
            X = F2[cols].values; out[blk] = vs.logmodel_forecast(vs.ols_fit, X[tr], y2.values[tr], X[blk])
    H2 = pd.DataFrame({"HAR": fh, "HAR+Hawkes": fc, "y": y2.values}, index=dates).iloc[test]
    # ---------- H3: next hour ----------
    rows = []
    g = df.groupby("dix")
    rvd = g.apply(lambda z: float((z.r ** 2).sum()))
    for i, z in g:
        if i < first + 1 or i not in params: continue
        rr = z.r.values; sl = z.slot.values; tt = z.t.values
        if len(rr) < 70: continue
        r2 = rr ** 2; cs = np.cumsum(r2)
        idx = np.where((sl >= 55) & (sl <= 305))[0]                     # bar starting 10:10..14:20 -> forecast made at its end 10:15..14:25
        idx = idx[idx + 12 < len(rr)]
        lamv = intensity_at(params[i], ev_all, tt[idx] + 1e-9)
        for k, j in enumerate(idx):
            rows.append((i, j, np.log(cs[j] - (cs[j - 12] if j >= 12 else 0) + 1e-10), np.log(cs[j] / (j + 1) + 1e-12),
                         np.log(rvd.get(i - 1, np.nan) + 1e-12), np.log(lamv[k]), cs[j + 12] - cs[j]))
    R = pd.DataFrame(rows, columns=["dix", "j", "l12", "ltoday", "lyest", "lhawkes", "y"]).dropna()
    R = R[R.y > 0]
    R["day"] = [days[i] for i in R.dix]
    out_b = np.full(len(R), np.nan); out_c = np.full(len(R), np.nan)
    ud = np.sort(R.dix.unique()); start = ud[250]
    for b0 in range(start, ud[-1] + 1, STEP):
        trm = (R.dix < b0).values; tem = ((R.dix >= b0) & (R.dix < b0 + STEP)).values
        if tem.sum() == 0: continue
        for cols, out in [(["l12", "ltoday", "lyest"], out_b), (["l12", "ltoday", "lyest", "lhawkes"], out_c)]:
            X = R[cols].values; yv = R.y.values
            ly = np.log(yv[trm]); Xt = X[trm]
            fit_in = vs.ols_fit(Xt[:-2500], ly[:-2500]); kcal = np.mean(yv[trm][-2500:]) / np.mean(np.exp(fit_in(Xt[-2500:])))
            out[tem] = np.exp(vs.ols_fit(Xt, ly)(X[tem])) * kcal
    R["base"] = out_b; R["cand"] = out_c
    H3 = R.dropna(subset=["base", "cand"])
    return res, H2, H3


def score(f, y, lags):
    qb = c.qlike(y, f[0]); qc = c.qlike(y, f[1]); d = qc - qb
    t, p = c.newey_west_t(d, lags); half = np.array_split(d, 2)
    return dict(vs_base_pct=100 * (qc.mean() / qb.mean() - 1), dm_t=t, p=p, better_h1=bool(half[0].mean() < 0),
                better_h2=bool(half[1].mean() < 0)), d


if __name__ == "__main__":
    out = {}; tests = []
    for sym in ["nifty", "banknifty"]:
        res, H2, H3 = run(sym); out[sym] = res
        for name, frame, cb, cc, lags in [("H2 daily", H2, "HAR", "HAR+Hawkes", 5), ("H3 next hour", H3, "base", "cand", 12)]:
            ix = frame.index if name == "H2 daily" else pd.DatetimeIndex(frame.day)
            for per, m in [("dev", ix <= c.DEV_END), ("holdout", ix > c.DEV_END)]:
                s, d = score((frame[cb].values[m], frame[cc].values[m]), frame.y.values[m], lags)
                row = dict(index=sym, test=name, period=per, n=int(m.sum()), **s)
                if name == "H3 next hour":                       # robustness: one value per day
                    dd = pd.Series(d, index=ix[m]).groupby(level=0).mean()
                    row["p_daily_agg"] = c.newey_west_t(dd.values, 5)[1]
                tests.append(row)
    T = pd.DataFrame(tests)
    h = T[T.period == "holdout"].copy(); h["p_holm"] = c.holm(h.p.values)
    dv = T[T.period == "dev"].set_index(["index", "test"]).vs_base_pct
    h["dev_vs_base_pct"] = [dv[(i, t)] for i, t in zip(h["index"], h.test)]
    h["PASS"] = (h.dev_vs_base_pct < 0) & (h.vs_base_pct < 0) & (h.p_holm < 0.05) & h.better_h1 & h.better_h2
    T.to_csv(f"{c.OUT}/hawkes_scores_all.csv", index=False); h.to_csv(f"{c.OUT}/hawkes_verdict.csv", index=False)
    json.dump(out, open(f"{c.OUT}/hawkes_h1.json", "w"), indent=1, default=float)
    pd.set_option("display.width", 220)
    print(json.dumps(out, indent=1, default=float)); print(T.round(4).to_string(index=False)); print(h.round(4).to_string(index=False))
