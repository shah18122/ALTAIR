"""Score Family A forecasts: QLIKE vs HAR, Diebold-Mariano (Newey-West), Holm, pass rule."""
import numpy as np, pandas as pd, common as c

rows = []
for sym in ["nifty", "banknifty"]:
    f = pd.read_csv(f"{c.OUT}/vol_forecasts_{sym}.csv.gz", index_col=0, parse_dates=True)
    y = f.pop("y")
    for per, m in [("dev", f.index <= c.DEV_END), ("holdout", f.index > c.DEV_END)]:
        q = {k: c.qlike(y[m].values, f[k][m].values) for k in f.columns}
        for k in f.columns:
            d = q[k] - q["HAR"]
            t, p = c.newey_west_t(d) if k != "HAR" else (np.nan, np.nan)
            half = np.array_split(d, 2)
            rows.append(dict(index=sym, period=per, model=k, n=int(m.sum()), qlike=q[k].mean(),
                             vs_har_pct=100 * (q[k].mean() / q["HAR"].mean() - 1), dm_t=t, p=p,
                             better_h1=bool(half[0].mean() < 0), better_h2=bool(half[1].mean() < 0)))
R = pd.DataFrame(rows)
h = R[(R.period == "holdout") & ~R.model.str.match("HAR$|RW|MEAN22")].copy()
h["p_holm"] = c.holm(h.p.values)
dev = R[R.period == "dev"].set_index(["index", "model"]).vs_har_pct
h["dev_vs_har_pct"] = [dev[(i, m)] for i, m in zip(h["index"], h.model)]
h["PASS"] = (h.dev_vs_har_pct < 0) & (h.vs_har_pct < 0) & (h.p_holm < 0.05) & h.better_h1 & h.better_h2
R.to_csv(f"{c.OUT}/vol_scores_all.csv", index=False)
h.to_csv(f"{c.OUT}/vol_holdout_verdict.csv", index=False)
pd.set_option("display.width", 200)
print(R[R.model.str.match("HAR$|RW|MEAN22")][["index", "period", "model", "n", "qlike", "vs_har_pct"]].round(4).to_string(index=False))
print(h[["index", "model", "dev_vs_har_pct", "vs_har_pct", "dm_t", "p_holm", "better_h1", "better_h2", "PASS"]].round(3).to_string(index=False))
