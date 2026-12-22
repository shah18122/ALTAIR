"""research/pricing/model_choice.py -- Black-Scholes (spot) vs Black-76 (futures / parity forward)
on the recorded NIFTY / BANKNIFTY option chains.

The two models differ ONLY in the forward they price on: Black-Scholes on spot with rate r and
dividend yield q is Black-76 on F = S e^{(r-q)T}. So the question "which model" is "which forward":

    spot0   Black-Scholes on the index, q = 0            F = S e^{rT}
    fut     Black-76 on the future of the SAME expiry when one trades (monthlies); for a weekly,
            the next future carried back at r: F = Fut e^{-r (T_fut - T)}
    parity  Black-76 on the put-call-parity forward (what ALTAIR uses today: app/training_store.hpp,
            live/straddle.hpp, desktop/live_market.hpp), F = K + (C - P) e^{rT} at the strike
            where C and P are closest

Tests (all on bid/ask MIDS only; rows priced from a last trade are dropped):

    A  parity residual on the OTHER strikes: (C - P) - e^{-rT}(F - K), rupees
    B  next-minute repricing: IV solved at t on each forward, option repriced at t+1 with that IV
       and the forward at t+1; error vs the t+1 mid. "no change" (price_t) is the floor to beat.
    C  implied carry r - q = ln(F_parity / S) / T, and the future's basis to the parity forward

Inputs: altair-data chain_iv/<year>/<day>.csv.gz (minute END stamps) and bars/<year>/<day>.csv.gz
(minute START stamps: a chain row at 10:01 is matched to the bar that opened 10:00).

    python3 -I research/pricing/model_choice.py --data /path/to/altair-data --out research/pricing/results
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import ndtr

RATE = 0.0557                      # analytics/inr_rate.hpp
YEAR_S = 365.0 * 86400.0
INDEX = {"NIFTY": "NSE:NIFTY50-INDEX", "BANKNIFTY": "NSE:NIFTYBANK-INDEX"}
UNDERLYINGS = ("NIFTY", "BANKNIFTY")
FORWARDS = ("spot0", "fut", "parity")


def b76(call: np.ndarray, F, K, T, s, r=RATE):
    v = s * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    d2 = d1 - v
    df = np.exp(-r * T)
    c = df * (F * ndtr(d1) - K * ndtr(d2))
    p = df * (K * ndtr(-d2) - F * ndtr(-d1))
    return np.where(call, c, p)


def b76_delta(call, F, K, T, s, r=RATE):
    v = s * np.sqrt(T)
    d1 = (np.log(F / K) + 0.5 * v * v) / v
    df = np.exp(-r * T)
    return np.where(call, df * ndtr(d1), -df * ndtr(-d1))


def implied(call, price, F, K, T, r=RATE, iters=64):
    """Vectorised bisection on [0.1%, 500%]; NaN outside the no-arbitrage bounds."""
    lo = np.full(price.shape, 1e-3)
    hi = np.full(price.shape, 5.0)
    df = np.exp(-r * T)
    intrinsic = np.where(call, df * np.maximum(F - K, 0), df * np.maximum(K - F, 0))
    ok = (price > intrinsic + 1e-6) & (price < np.where(call, df * F, df * K)) & (T > 0) & (F > 0)
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        up = b76(call, F, K, T, mid, r) > price
        hi = np.where(up, mid, hi)
        lo = np.where(up, lo, mid)
    out = 0.5 * (lo + hi)
    return np.where(ok, out, np.nan)


def load_day(data: Path, day: str) -> pd.DataFrame | None:
    y = day[:4]
    cf, bf = data / "chain_iv" / y / f"{day}.csv.gz", data / "bars" / y / f"{day}.csv.gz"
    if not cf.is_file() or not bf.is_file():
        return None
    c = pd.read_csv(cf, usecols=["time", "fyers", "underlying", "expiry", "strike", "right", "price",
                                 "price_from", "forward"])
    c = c[c.underlying.isin(UNDERLYINGS) & (c.price_from == "mid") & (c.price > 0)]
    c["t"] = pd.to_datetime(c.time)
    c = c[c.t.dt.strftime("%Y-%m-%d") == day]                    # drop the pre-open snapshot of yesterday
    c = c[(c.t.dt.hour * 60 + c.t.dt.minute >= 9 * 60 + 17) & (c.t.dt.hour * 60 + c.t.dt.minute <= 15 * 60 + 29)]
    if c.empty:
        return None
    b = pd.read_csv(bf, usecols=["time", "fyers", "kind", "underlying", "expiry", "close"])
    b = b[b.kind.isin(["future", "index"])]
    b["t"] = pd.to_datetime(b.time) + pd.Timedelta(minutes=1)    # bar START -> minute END, like the chain
    idx = b[b.kind == "index"].pivot_table(index="t", columns="fyers", values="close", aggfunc="last")
    c["S"] = np.nan
    for u, sym in INDEX.items():
        if sym in idx:
            m = c.underlying == u
            c.loc[m, "S"] = idx[sym].reindex(c.loc[m, "t"]).to_numpy()
    fut = b[b.kind == "future"].copy()
    fut["exp"] = pd.to_datetime(fut.expiry)
    c["exp"] = pd.to_datetime(c.expiry)
    c["T"] = ((c.exp + pd.Timedelta(hours=15, minutes=30)).dt.tz_localize(c.t.dt.tz) - c.t).dt.total_seconds() / YEAR_S
    c["Ffut"] = np.nan
    c["fut_matched"] = False
    for u in UNDERLYINGS:
        fu = fut[fut.underlying == u]
        if fu.empty:
            continue
        exps = sorted(fu.exp.unique())
        piv = fu.pivot_table(index="t", columns="exp", values="close", aggfunc="last")
        for e in c.loc[c.underlying == u, "exp"].unique():
            later = [x for x in exps if x >= e]
            if not later:
                continue
            fe = later[0]
            m = (c.underlying == u) & (c.exp == e)
            px = piv[fe].reindex(c.loc[m, "t"]).to_numpy()
            Tf = ((pd.Timestamp(fe) + pd.Timedelta(hours=15, minutes=30)).tz_localize(c.t.dt.tz) - c.loc[m, "t"]).dt.total_seconds().to_numpy() / YEAR_S
            c.loc[m, "Ffut"] = px * np.exp(-RATE * (Tf - c.loc[m, "T"].to_numpy()))
            c.loc[m, "fut_matched"] = fe == e
    c["call"] = c.right == "CE"
    c["F_spot0"] = c.S * np.exp(RATE * c["T"])
    c["F_fut"] = c.Ffut
    c["F_parity"] = c.forward
    c["day"] = day
    return c[(c["T"] > 0) & c.S.notna()]


def test_a(c: pd.DataFrame) -> pd.DataFrame:
    """Parity residual on strikes other than the one the parity forward was taken at."""
    key = ["t", "underlying", "expiry", "strike"]
    w = c.pivot_table(index=key, columns="right", values="price", aggfunc="last").dropna()
    meta = c.drop_duplicates(key).set_index(key)[["T", "F_spot0", "F_fut", "F_parity", "fut_matched", "day"]]
    w = w.join(meta, how="inner").reset_index()
    w["cp"] = w.CE - w.PE
    # the strike the parity forward came from: smallest |C - P| at that minute and expiry
    w["absd"] = w.cp.abs()
    atm = w.groupby(["t", "underlying", "expiry"]).absd.transform("min") == w.absd
    w = w[~atm & ((w.strike / w.F_parity - 1).abs() < 0.04)]
    rows = []
    for f in FORWARDS:
        w[f"res_{f}"] = w.cp - np.exp(-RATE * w["T"]) * (w[f"F_{f}"] - w.strike)
    for (u, matched), g in w.groupby(["underlying", "fut_matched"]):
        for f in FORWARDS:
            r = g[f"res_{f}"].dropna()
            rows.append({"underlying": u, "expiry_has_future": bool(matched), "forward": f, "pairs": len(r),
                         "median_abs_res_rs": r.abs().median(), "mean_res_rs": r.mean(),
                         "p90_abs_res_rs": r.abs().quantile(0.9)})
    return pd.DataFrame(rows)


def test_b(c: pd.DataFrame) -> pd.DataFrame:
    """Reprice each option one minute ahead with the IV it had a minute before."""
    c = c[(c.price >= 5) & ((c.strike / c.F_parity - 1).abs() < 0.04)].sort_values(["fyers", "t"])
    nxt = c.groupby("fyers").shift(-1)
    gap = (nxt.t - c.t).dt.total_seconds()
    m = gap == 60
    a, n = c[m], nxt[m]
    rows = []
    call, K = a.call.to_numpy(), a.strike.to_numpy().astype(float)
    base = (a.price.to_numpy() - n.price.to_numpy())
    out = {"no_change": base}
    for f in FORWARDS:
        F0, F1 = a[f"F_{f}"].to_numpy(), n[f"F_{f}"].to_numpy()
        iv = implied(call, a.price.to_numpy(), F0, K, a["T"].to_numpy())
        pred = b76(call, F1, K, n["T"].to_numpy(), iv)
        out[f] = pred - n.price.to_numpy()
        out[f"iv_{f}"] = iv
        out[f"delta_{f}"] = b76_delta(call, F0, K, a["T"].to_numpy(), iv)
    df = pd.DataFrame({k: v for k, v in out.items()})
    df["underlying"] = a.underlying.to_numpy()
    df["matched"] = a.fut_matched.to_numpy()
    df["day"] = a.day.to_numpy()
    df["move"] = np.abs(base)
    ok = df[[f for f in FORWARDS] + ["no_change"]].notna().all(axis=1)
    df = df[ok]
    for (u, matched), g in df.groupby(["underlying", "matched"]):
        for f in ("no_change",) + FORWARDS:
            e = g[f]
            rows.append({"underlying": u, "expiry_has_future": bool(matched), "model": f, "n": len(e),
                         "rmse_rs": float(np.sqrt((e ** 2).mean())), "mae_rs": float(e.abs().mean())})
        rows[-1]["iv_gap_spot0_vs_parity_volpts"] = float(((g.iv_spot0 - g.iv_parity) * 100).median())
    return pd.DataFrame(rows), df


def test_c(c: pd.DataFrame) -> pd.DataFrame:
    k = c.drop_duplicates(["t", "underlying", "expiry"])
    k = k.assign(carry=np.log(k.F_parity / k.S) / k["T"],
                 basis_pts=k.F_fut - k.F_parity,
                 spot_gap_pts=k.F_spot0 - k.F_parity)
    return k.groupby(["underlying", "fut_matched"]).agg(
        minutes=("t", "size"),
        implied_carry_median=("carry", "median"),
        implied_q_median=("carry", lambda x: RATE - x.median()),
        fut_minus_parity_pts_median=("basis_pts", "median"),
        fut_minus_parity_pts_mad=("basis_pts", lambda x: (x - x.median()).abs().median()),
        spot0_minus_parity_pts_median=("spot_gap_pts", "median")).reset_index()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    days = sorted(p.name[:10] for p in (a.data / "chain_iv").glob("*/*.csv.gz"))
    A, B, C, Bt = [], [], [], []
    for d in days:
        c = load_day(a.data, d)
        if c is None:
            continue
        A.append(test_a(c))
        b, bt = test_b(c)
        Bt.append(bt)
        C.append(test_c(c).assign(day=d))
        print(d, len(c), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    # Pool A by re-weighting medians is wrong; recompute from per-day rows by pairs-weighted mean of medians
    A = pd.concat(A)
    A = A[A.pairs > 0]
    Aw = A.groupby(["underlying", "expiry_has_future", "forward"]).apply(
        lambda g: pd.Series({"pairs": g.pairs.sum(),
                             "median_abs_res_rs": np.average(g.median_abs_res_rs, weights=g.pairs),
                             "mean_res_rs": np.average(g.mean_res_rs, weights=g.pairs),
                             "days": len(g)}), include_groups=False).reset_index()
    Aw.to_csv(a.out / "parity_residuals.csv", index=False)
    bt = pd.concat(Bt)
    rows = []
    for (u, matched), g in bt.groupby(["underlying", "matched"]):
        for f in ("no_change",) + FORWARDS:
            e = g[f]
            per_day = g.groupby("day")[f].apply(lambda x: np.sqrt((x ** 2).mean()))
            rows.append({"underlying": u, "expiry_has_future": bool(matched), "model": f, "n": len(e),
                         "days": per_day.size, "rmse_rs": float(np.sqrt((e ** 2).mean())),
                         "mae_rs": float(e.abs().mean())})
        # paired day-level comparison: fut vs spot0
        dd = g.groupby("day").apply(lambda x: pd.Series({k: np.sqrt((x[k] ** 2).mean()) for k in FORWARDS}),
                                    include_groups=False)
        rows.append({"underlying": u, "expiry_has_future": bool(matched), "model": "days fut<spot0 / parity<spot0",
                     "n": int((dd.fut < dd.spot0).sum()), "days": len(dd), "rmse_rs": float((dd.parity < dd.spot0).sum())})
        rows.append({"underlying": u, "expiry_has_future": bool(matched), "model": "iv spot0 - parity (vol pts, median)",
                     "rmse_rs": float(((g.iv_spot0 - g.iv_parity) * 100).median())})
        rows.append({"underlying": u, "expiry_has_future": bool(matched), "model": "delta spot0 - parity (median)",
                     "rmse_rs": float((g.delta_spot0 - g.delta_parity).median())})
    pd.DataFrame(rows).to_csv(a.out / "next_minute_repricing.csv", index=False)
    C = pd.concat(C)
    C.to_csv(a.out / "carry_by_day.csv", index=False)
    C.groupby(["underlying", "fut_matched"])[["implied_carry_median", "implied_q_median",
                                             "fut_minus_parity_pts_median", "spot0_minus_parity_pts_median"]].median() \
        .reset_index().to_csv(a.out / "carry_summary.csv", index=False)
    print(json.dumps({"days": len(days)}))


if __name__ == "__main__":
    main()
