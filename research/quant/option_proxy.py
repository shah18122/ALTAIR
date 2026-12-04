"""Family C: option-selling PROXY (FYERS has no expired options), Kelly sizing, stress tests,
bell-curve tails, risk-neutral vs real-world crash probability. Descriptive; never a validated backtest."""
import json, warnings
import numpy as np, pandas as pd
from scipy import stats, optimize
import common as c, models_vol as mv
warnings.filterwarnings("ignore")
LOT = {"NIFTY": 65, "BANKNIFTY": 30}          # NSE lot sizes (assumed current)
CAPITAL = 1e7                                # Rs 1 crore (roadmap)
out = {}

# ---------------- proxy daily straddle P&L ----------------
d = c.daily("nifty"); v = c.vix()
x = pd.DataFrame({"S": d.close, "vix": v}).dropna()
x["r_next"] = x.S.shift(-1) / x.S - 1
x["prem"] = 0.8 * x.vix / 100 * np.sqrt(1 / 252)
x["pnl"] = x.prem - x.r_next.abs() - 0.03 * x.prem             # per unit notional
x = x.dropna()
vf = pd.read_csv(f"{c.OUT}/vol_forecasts_nifty.csv.gz", index_col=0, parse_dates=True)
ver = pd.read_csv(f"{c.OUT}/vol_holdout_verdict.csv")
passed = ver[(ver["index"] == "nifty") & ver.PASS].model.tolist()
z = x.join(vf, how="inner")
rules = {"C0 sell every day": np.ones(len(z), bool), "C1 S1 rule (VIX^2 >= HAR)": (z.vix / 100) ** 2 / 252 >= z.HAR}
for m in passed:
    rules[f"C S1 rule with {m}"] = (z.vix / 100) ** 2 / 252 >= z[m]
rows = []
for nm, on in rules.items():
    for per, msk in [("dev", z.index <= c.DEV_END), ("holdout", z.index > c.DEV_END)]:
        p = np.where(on, z.pnl, 0.0)[msk]
        t, pv = c.newey_west_t(p)
        rows.append(dict(rule=nm, period=per, days=int(msk.sum()), sold=float(np.mean(np.asarray(on)[msk])),
                         mean_bp=1e4 * p.mean(), sharpe=c.sharpe(p), t=t, p=pv, worst_bp=1e4 * p.min()))
C = pd.DataFrame(rows); C.to_csv(f"{c.OUT}/option_proxy_rules.csv", index=False)

# ---------------- sizing: fixed vs half Kelly vs vol target (C1, walk-forward) ----------------
on = rules["C1 S1 rule (VIX^2 >= HAR)"].values
p = pd.Series(np.where(on, z.pnl, 0.0), index=z.index)
hist = x.pnl[x.index < z.index[0]]                  # C0 history before forecasts start (2010+)
size = {"fixed 1x": [], "half Kelly": [], "vol target 1%": []}
past = list(hist.values)
for i, (t, row) in enumerate(z.iterrows()):
    arr = np.array(past[-750:]); mu, var = arr.mean(), arr.var()
    size["fixed 1x"].append(1.0)
    size["half Kelly"].append(float(np.clip(0.5 * mu / var, 0, 5)) if mu > 0 else 0.0)
    size["vol target 1%"].append(float(np.clip(0.01 / (np.sqrt(row.HAR) * 0.8 + 1e-9), 0, 5)))
    past.append(row.pnl if on[i] else 0.0)
srows = []
for k, s in size.items():
    eq = (1 + np.asarray(s) * p.values)
    eq = np.cumprod(np.maximum(eq, 0))
    dd = 1 - eq / np.maximum.accumulate(eq)
    dr = np.asarray(s) * p.values
    cvar = -np.sort(dr)[: max(1, int(0.01 * len(dr)))].mean()
    for per, msk in [("dev", z.index <= c.DEV_END), ("holdout", z.index > c.DEV_END)]:
        e = np.cumprod(np.maximum(1 + dr[msk], 0)); ddp = 1 - e / np.maximum.accumulate(e)
        srows.append(dict(sizing=k, period=per, mean_leverage=float(np.mean(np.asarray(s)[msk])),
                          growth_pct_yr=100 * (e[-1] ** (252 / msk.sum()) - 1), max_dd_pct=100 * ddp.max(),
                          cvar99_pct_day=100 * (-np.sort(dr[msk])[: max(1, int(0.01 * msk.sum()))].mean())))
S = pd.DataFrame(srows); S.to_csv(f"{c.OUT}/option_proxy_sizing.csv", index=False)

# ---------------- stress test: real product, short ATM straddle, 1 lot ----------------
def bs(F, K, T, s, cp):
    d1 = (np.log(F / K) + 0.5 * s * s * T) / (s * np.sqrt(T)); d2 = d1 - s * np.sqrt(T)
    return F * stats.norm.cdf(d1) - K * stats.norm.cdf(d2) if cp == "C" else K * stats.norm.cdf(-d2) - F * stats.norm.cdf(-d1)
vol = pd.read_csv(f"{c.DATA}/vol/2026/2026-11-11.csv.gz"); vol = vol[vol.time.str[11:16] == "14:00"]
r_all = np.log(c.daily("nifty").close).diff().dropna()
worst = r_all.nsmallest(6)
scen = [("gap -10%, IV x2", -0.10, 2.0), ("gap -7%, IV x1.8", -0.07, 1.8), ("gap -5%, IV x1.5", -0.05, 1.5),
        ("gap +5%, IV x1.3", 0.05, 1.3), ("IV x1.5, no move", 0.0, 1.5)]
scen += [(f"NIFTY {t.date()} ({100 * (np.exp(r) - 1):.1f}%), IV x1.6", np.exp(r) - 1, 1.6) for t, r in worst.items()]
st = []
for und, exp_pick in [("NIFTY", 0), ("BANKNIFTY", 1)]:
    q = vol[vol.underlying == und].sort_values("days_to_expiry").iloc[[0, 1][exp_pick] if und == "BANKNIFTY" else 0]
    F, K, T, s = q.forward, q.atm_strike, max(q.days_to_expiry, 1) / 365, q.atm_iv
    prem = bs(F, K, T, s, "C") + bs(F, K, T, s, "P")
    for nm, g, ivm in scen:
        F2 = F * (1 + g); T2 = max(T - 1 / 365, 1 / 365)
        val = bs(F2, K, T2, s * ivm, "C") + bs(F2, K, T2, s * ivm, "P")
        loss = (val - prem) * LOT[und]
        st.append(dict(underlying=und, expiry=q.expiry, dte=round(q.days_to_expiry, 1), scenario=nm, premium_pts=round(prem, 1),
                       loss_rs_per_lot=round(loss), pct_of_1cr=round(100 * loss / CAPITAL, 2),
                       breaks_50k_daily_cap=bool(loss > 5e4)))
pd.DataFrame(st).to_csv(f"{c.OUT}/stress_short_straddle.csv", index=False)

# ---------------- bell curve vs fat tails, crash probabilities ----------------
r = r_all.values
nu, loc, sc = stats.t.fit(r)
tails = []
for thr in [0.02, 0.03, 0.05]:
    tails.append(dict(daily_drop_over=f"{int(thr * 100)}%", empirical=float(np.mean(r < np.log(1 - thr))),
                      normal=float(stats.norm.cdf(np.log(1 - thr), r.mean(), r.std())),
                      student_t=float(stats.t.cdf(np.log(1 - thr), nu, loc, sc))))
T5 = pd.DataFrame(tails)
# 5-day drop > 5 %
r5 = np.log(c.daily("nifty").close).diff(5).dropna()
emp5 = float(np.mean(r5.values < np.log(0.95)))
vx = float(c.vix().iloc[-1]) / 100; tau = 5 / 252
rn_lognormal = float(stats.norm.cdf((np.log(0.95) + 0.5 * vx * vx * tau) / (vx * np.sqrt(tau))))
res = mv.garch_fit(r * 100, gjr=True, t_dist=True)
w, a, b, g, nu2 = mv._unpack(res.x, True, True)
h = mv._gjr_filter((w, a, b, g), r * 100, True); hn = w + (a + g * (r[-1] < 0)) * (r[-1] * 100) ** 2 + b * h[-1]
rng = np.random.default_rng(c.SEED); N = 200000; cum = np.zeros(N); hh = np.full(N, hn)
for _ in range(5):
    e = rng.standard_t(nu2, N) * np.sqrt((nu2 - 2) / nu2) * np.sqrt(hh); cum += e / 100
    hh = w + (a + g * (e < 0)) * e * e + b * hh
rw_gjr = float(np.mean(cum < np.log(0.95)))
# risk-neutral from the recorded chain (Breeden-Litzenberger on a smoothed smile)
ch = pd.read_csv(f"{c.DATA}/chain_iv/2026/2026-11-11.csv.gz")
ch = ch[(ch.time.str[11:16] == "14:00") & (ch.underlying == "NIFTY") & ch.iv.notna()]
e0 = ch.expiry.min(); ch = ch[ch.expiry == e0]
q = vol[(vol.underlying == "NIFTY") & (vol.expiry == e0)].iloc[0]
F, T = q.forward, q.days_to_expiry / 365
otm = ch[((ch.right == "PE") & (ch.strike <= F)) | ((ch.right == "CE") & (ch.strike > F))]
kk = np.log(otm.strike.values / F); cf = np.polyfit(kk, otm.iv.values, 2)
Ks = np.linspace(F * 0.85, F * 1.05, 2001); ivs = np.polyval(cf, np.log(Ks / F))
put = bs(F, Ks, T, ivs, "P"); cdf = np.gradient(put, Ks)          # e^{rT} ~ 1 over 6 days
rn_chain = float(np.interp(0.95 * float(q.spot), Ks, cdf))
crash = dict(horizon="5 trading days (chain: to expiry %s, %.1f days)" % (e0, q.days_to_expiry), drop="> 5 %",
             historical_freq_2005_on=emp5, risk_neutral_lognormal_at_VIX=rn_lognormal,
             risk_neutral_chain_breeden_litzenberger=rn_chain, real_world_GJR_t_sim=rw_gjr,
             vix=vx * 100, as_of=str(c.vix().index[-1].date()))
# Bachelier vs Black-76 smile flatness
def bach(F, K, T, sn, cp):
    d = (F - K) / (sn * np.sqrt(T)); v = (F - K) * stats.norm.cdf(d) + sn * np.sqrt(T) * stats.norm.pdf(d)
    return v if cp == "CE" else v - (F - K)
bn = []
for _, o in otm.iterrows():
    if abs(np.log(o.strike / F)) > 0.05: continue
    try:
        bn.append((o.strike, o.iv, optimize.brentq(lambda s: bach(F, o.strike, T, s, o.right) - o.price, 1, F)))
    except ValueError:
        pass
bn = np.array(bn)
flat = dict(strikes=len(bn), black76_iv_cv=float(bn[:, 1].std() / bn[:, 1].mean()),
            bachelier_normal_vol_cv=float(bn[:, 2].std() / bn[:, 2].mean()))
# options-implied carry curve (item 16)
carry = [dict(underlying=u.underlying, expiry=u.expiry, days=round(u.days_to_expiry, 1),
              implied_carry_pct=round(100 * np.log(u.forward / u.spot) / (u.days_to_expiry / 365), 2))
         for _, u in vol.iterrows() if u.spot > 0]
json.dump(dict(crash=crash, bell_curve_nu=nu, smile_flatness=flat, carry=carry), open(f"{c.OUT}/option_tails.json", "w"), indent=1, default=float)
T5.to_csv(f"{c.OUT}/bell_curve_tails.csv", index=False)
pd.set_option("display.width", 220)
print(C.round(3).to_string(index=False)); print(S.round(2).to_string(index=False))
print(pd.DataFrame(st).to_string(index=False)); print(T5); print(json.dumps(crash, indent=1)); print(flat); print(carry)
