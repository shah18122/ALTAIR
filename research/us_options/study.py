"""US index options short-premium study. Rules are in HYPOTHESES.md (locked
2026-12-24 IST before any option data was read).

  python study.py collect SPY      # downloads (resumable), builds trades
  python study.py report           # RESULTS.md + trade CSVs from built trades

Data: London Strategic Edge (source "lse"): 1-minute trade bars per option
contract (no quotes) and 1-minute underlying bars. Because there are no quotes,
fills use the pre-registered fallback: every leg pays 1 tick + 0.5% of premium
on each side, on top of commissions.
"""
import csv
import json
import math
import os
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "quant"))
from common import deflated_sharpe  # noqa: E402

import fetch  # noqa: E402

ET = ZoneInfo("America/New_York")
HERE = Path(__file__).resolve().parent
OUT = Path(os.environ.get("USOPT_OUT", HERE / "results"))
YEARS = range(2016, 2027)
FIRST_DAY = "2016-12-27"  # free key: 120 months back from 2026-12-24
LAST_DAY = "2026-12-23"

# underlying: (market, data symbol, option root, strike step, extra fee per contract per side)
UND = {
    "SPY": ("us_stocks", "SPY", "SPY", 1.0, 0.0),
    "QQQ": ("us_stocks", "QQQ", "QQQ", 1.0, 0.0),
    "SPX": ("indices", "SPX", "SPXW", 5.0, 0.60),
}
COMMISSION = 0.75  # USD per contract per side (0.65 commission + 0.10 fees)
MULT = 100
STRADDLE_TO_SD = 0.8  # ATM straddle ~ 0.8 x 1-sd move


def tick(root, price):
    if root == "SPXW":
        return 0.05 if price < 3 else 0.10
    return 0.01


def penalty(root, price):
    return tick(root, price) + 0.005 * price


# ----------------------------------------------------------------- underlying

def load_underlying(name, tf="1m"):
    market, sym, *_ = UND[name]
    frames = []
    for y in YEARS:
        p = fetch.underlying(market, sym, y, tf)
        if p.stat().st_size > 0:
            frames.append(pd.read_csv(p))
    df = pd.concat(frames, ignore_index=True)
    t = pd.to_datetime(df["time"], utc=True).dt.tz_convert(ET)
    df = pd.DataFrame({"t": t, "open": df["open"].astype(float), "close": df["close"].astype(float)})
    df = df.drop_duplicates("t").sort_values("t")
    df["day"] = df["t"].dt.strftime("%Y-%m-%d")
    df["hm"] = df["t"].dt.hour * 60 + df["t"].dt.minute
    df = df[(df["hm"] >= 570) & (df["hm"] < 960)]  # regular session 09:30-16:00 ET
    return df[(df["day"] >= FIRST_DAY) & (df["day"] <= LAST_DAY)]


def day_table(bars, bar_min=1):
    """One row per session: spot at 10:00, exit minute, rest-of-session RV,
    daily total variance, close."""
    rows = []
    prev_close = None
    for day, g in bars.groupby("day", sort=True):
        if len(g) < 60 // bar_min:
            continue
        hm = g["hm"].to_numpy()
        last = int(hm.max()) + bar_min          # session close (16:00 or 13:00 on half days)
        exit_hm = last - 5
        at10 = g[g["hm"] >= 600]
        if at10.empty or at10["hm"].iloc[0] > 605:
            prev_close = float(g["close"].iloc[-1])
            continue
        spot = float(at10["open"].iloc[0])
        c = g["close"].to_numpy()
        lr = np.diff(np.log(c))
        rest = g[(g["hm"] >= 600) & (g["hm"] <= exit_hm)]["close"].to_numpy()
        rv_rest = float(np.sum(np.diff(np.log(rest)) ** 2)) if len(rest) > 2 else np.nan
        on = math.log(float(g["open"].iloc[0]) / prev_close) ** 2 if prev_close else 0.0
        rows.append(dict(day=day, spot=spot, exit_hm=exit_hm,
                         spot_exit=float(g[g["hm"] <= exit_hm]["close"].iloc[-1]),
                         close=float(c[-1]), rv_rest=rv_rest, var_day=on + float(np.sum(lr ** 2))))
        prev_close = float(c[-1])
    return pd.DataFrame(rows).set_index("day")


# ----------------------------------------------------------------- option bars

def leg_bars(ticker, day):
    p = fetch.option_day(ticker, day)
    if p is None:
        return None
    df = pd.read_csv(p)
    if df.empty:
        return None
    tcol = "time" if "time" in df.columns else "minute"
    t = pd.to_datetime(df[tcol], utc=True).dt.tz_convert(ET)
    hm = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    keep = (hm >= 570) & (hm < 960)
    return pd.DataFrame({"hm": hm[keep], "open": df["open"].to_numpy(float)[keep],
                         "close": df["close"].to_numpy(float)[keep]})


def price_at(b, hm):
    """Trade price at minute hm: the bar opening at hm, else the last close in
    the 10 minutes before, else the next open within 5 minutes."""
    if b is None or b.empty:
        return None
    exact = b[b["hm"] == hm]
    if len(exact):
        return float(exact["open"].iloc[0])
    before = b[(b["hm"] < hm) & (b["hm"] >= hm - 10)]
    if len(before):
        return float(before["close"].iloc[-1])
    after = b[(b["hm"] > hm) & (b["hm"] <= hm + 5)]
    if len(after):
        return float(after["open"].iloc[0])
    return None


def path(b, start, end, first):
    """Per-minute last trade price from start+1 to end (forward filled from the
    entry price `first`)."""
    idx = np.arange(start + 1, end + 1)
    s = pd.Series(np.nan, index=idx)
    if b is not None and not b.empty:
        g = b[(b["hm"] > start) & (b["hm"] <= end)].drop_duplicates("hm", keep="last")
        s.loc[g["hm"].to_numpy()] = g["close"].to_numpy()
    s.iloc[0] = first if np.isnan(s.iloc[0]) else s.iloc[0]
    return s.ffill()


# ----------------------------------------------------------------- strategies

def costs_per_leg(root, extra):
    return (COMMISSION + extra) * 2  # open + close, per contract


def zero_dte(name, days, expiries):
    """Strategies A and C (no stop / 2x stop) on same-day expiries.
    Returns one row per trade-day with everything needed for A, B, C."""
    market, sym, root, step, extra = UND[name]
    out = []
    for day, r in days.iterrows():
        if day not in expiries:
            continue
        S, ex = r.spot, int(r.exit_hm)
        K = round(S / step) * step
        cb = leg_bars(fetch.occ(root, day, "C", K), day)
        pb = leg_bars(fetch.occ(root, day, "P", K), day)
        c0, p0 = price_at(cb, 600), price_at(pb, 600)
        if c0 is None or p0 is None:
            continue
        straddle = c0 + p0
        sd = straddle / STRADDLE_TO_SD
        Kc = math.ceil((S + sd) / step) * step
        Kp = math.floor((S - sd) / step) * step
        scb = leg_bars(fetch.occ(root, day, "C", Kc), day)
        spb = leg_bars(fetch.occ(root, day, "P", Kp), day)
        sc0, sp0 = price_at(scb, 600), price_at(spb, 600)
        Sx = r.spot_exit
        rec = dict(underlying=name, day=day, spot=S, K=K, call0=c0, put0=p0, straddle=straddle,
                   implied_var=(sd / S) ** 2, rv_rest=r.rv_rest, Kc=Kc, Kp=Kp, scall0=sc0, sput0=sp0)
        for tag, legs in (("A", [(cb, c0, "C", K), (pb, p0, "P", K)]),
                          ("C", [(scb, sc0, "C", Kc), (spb, sp0, "P", Kp)])):
            if any(p0_ is None for _, p0_, _, _ in legs):
                continue
            entry = sum(p for _, p, _, _ in legs)
            recv = sum(p - penalty(root, p) for _, p, _, _ in legs)
            paths = [path(b, 600, ex, p) for b, p, cp, k in legs]
            val = sum(paths)
            # exit values at the planned exit
            exit_px = []
            for (b, p, cp, k), pt in zip(legs, paths):
                last = b[b["hm"] <= ex - 1] if b is not None else None
                if last is not None and len(last) and last["hm"].iloc[-1] >= ex - 15:
                    exit_px.append(float(last["close"].iloc[-1]))
                else:
                    exit_px.append(max(0.0, Sx - k) if cp == "C" else max(0.0, k - Sx))
            cost = sum(costs_per_leg(root, extra) for _ in legs)
            pay_nostop = sum(x + penalty(root, x) for x in exit_px)
            rec[f"{tag}_entry"] = entry
            rec[f"{tag}_gross"] = (entry - sum(exit_px)) * MULT
            rec[f"{tag}_net"] = (recv - pay_nostop) * MULT - cost
            hit = val[val >= 2 * entry]
            if len(hit):
                m = int(hit.index[0])
                xs = [float(pt.loc[m]) for pt in paths]
                rec[f"{tag}s_stop_min"] = m
                rec[f"{tag}s_gross"] = (entry - sum(xs)) * MULT
                rec[f"{tag}s_net"] = (recv - sum(x + penalty(root, x) for x in xs)) * MULT - cost
            else:
                rec[f"{tag}s_stop_min"] = None
                rec[f"{tag}s_gross"] = rec[f"{tag}_gross"]
                rec[f"{tag}s_net"] = rec[f"{tag}_net"]
            rec[f"{tag}_costs"] = cost + sum(penalty(root, p) for _, p, _, _ in legs) * MULT \
                + sum(penalty(root, x) for x in exit_px) * MULT
        out.append(rec)
    return pd.DataFrame(out)


def har_fit(y, dev_mask):
    """HAR on log variance: log y_t ~ a + b1 log y_{t-1} + b5 log mean5 + b22 log mean22.
    Fitted on dev rows only. Returns forecasts for every row (NaN without history)."""
    ly = np.log(y.clip(lower=1e-12))
    X = pd.DataFrame({"d": ly.shift(1), "w": np.log(y.rolling(5).mean().shift(1)),
                      "m": np.log(y.rolling(22).mean().shift(1))})
    ok = X.notna().all(1) & ly.notna()
    tr = ok & dev_mask
    A = np.c_[np.ones(tr.sum()), X[tr].to_numpy()]
    beta, *_ = np.linalg.lstsq(A, ly[tr].to_numpy(), rcond=None)
    resid = ly[tr].to_numpy() - A @ beta
    f = pd.Series(np.nan, index=y.index)
    Af = np.c_[np.ones(ok.sum()), X[ok].to_numpy()]
    f[ok] = np.exp(Af @ beta + 0.5 * resid.var())
    return f, beta


def next_expiry_trades(name, days, expiries, split_day):
    """Strategy D: next-expiry ATM straddle, sold 10:00 when implied variance to
    expiry >= HAR forecast, held to expiry close, one position at a time."""
    market, sym, root, step, extra = UND[name]
    dev = pd.Series(days.index < split_day, index=days.index)
    f_rest, _ = har_fit(days["rv_rest"], dev)
    f_day, _ = har_fit(days["var_day"], dev)
    order = list(days.index)
    exp_sorted = sorted(expiries)
    out, i = [], 0
    while i < len(order):
        day = order[i]
        nxt = [e for e in exp_sorted if e > day]
        if not nxt or nxt[0] not in days.index or np.isnan(f_rest.get(day, np.nan)) \
                or np.isnan(f_day.get(day, np.nan)):
            i += 1
            continue
        E = nxt[0]
        n_full = order.index(E) - i  # whole sessions after today up to E
        r = days.loc[day]
        S = r.spot
        K = round(S / step) * step
        c0 = price_at(leg_bars(fetch.occ(root, E, "C", K), day), 600)
        p0 = price_at(leg_bars(fetch.occ(root, E, "P", K), day), 600)
        if c0 is None or p0 is None:
            i += 1
            continue
        straddle = c0 + p0
        implied = (straddle / STRADDLE_TO_SD / S) ** 2
        forecast = f_rest[day] + n_full * f_day[day]
        if implied < forecast:
            i += 1
            continue
        SE = days.loc[E, "close"]
        settle = max(0.0, SE - K) + max(0.0, K - SE)
        cost = 2 * costs_per_leg(root, extra)
        recv = sum(p - penalty(root, p) for p in (c0, p0))
        out.append(dict(underlying=name, day=day, expiry=E, spot=S, K=K, call0=c0, put0=p0,
                        straddle=straddle, implied_var=implied, forecast_var=forecast,
                        settle=settle, D_gross=(straddle - settle) * MULT,
                        D_net=(recv - settle) * MULT - cost))
        i = order.index(E) + 1
    return pd.DataFrame(out)


def gate_b(z, days, split_day):
    """B: A gated by implied rest-of-day variance >= HAR forecast (fit on dev)."""
    dev = pd.Series(days.index < split_day, index=days.index)
    f, beta = har_fit(days["rv_rest"], dev)
    z = z.copy()
    z["har_rest"] = z["day"].map(f)
    z["B_take"] = z["implied_var"] >= z["har_rest"]
    for k in ("", "s"):
        z[f"B{k}_net"] = np.where(z["B_take"], z[f"A{k}_net"], np.nan)
        z[f"B{k}_gross"] = np.where(z["B_take"], z[f"A{k}_gross"], np.nan)
    return z, beta


def split_day_from(days):
    d = sorted(days.index)
    return d[int(0.7 * len(d))]


def collect(name):
    OUT.mkdir(parents=True, exist_ok=True)
    days = day_table(load_underlying(name))
    days.to_csv(OUT / f"days_{name}.csv")
    split = split_day_from(day_table(load_underlying("SPY"))) if name != "SPY" else split_day_from(days)
    _, _, root, step, _ = UND[name]
    # same-day expiry exists? probe the ATM call (always trades on an expiry day; cached)
    ep = OUT / f"expiries_{name}.json"
    expiries = set(json.load(open(ep))) if ep.exists() else set()
    for day, r in ([] if ep.exists() else days.iterrows()):
        K = round(r.spot / step) * step
        if fetch.option_day(fetch.occ(root, day, "C", K), day) is not None:
            expiries.add(day)
    json.dump(sorted(expiries), open(OUT / f"expiries_{name}.json", "w"))
    zp = OUT / f"zero_dte_{name}.csv"
    if zp.exists():
        z = pd.read_csv(zp)
    else:
        z = zero_dte(name, days, expiries)
        z, beta = gate_b(z, days, split)
        z["holdout"] = z["day"] >= split
        z.to_csv(zp, index=False)
    d = next_expiry_trades(name, days, expiries, split)
    if len(d):
        d["holdout"] = d["day"] >= split
    d.to_csv(OUT / f"next_expiry_{name}.csv", index=False)
    print(name, "days", len(days), "expiries", len(expiries), "0dte trades", len(z), "D trades", len(d),
          "split", split, "api calls", fetch.calls)


# ----------------------------------------------------------------- report

STRATS = [("A", "0DTE ATM straddle"), ("As", "0DTE ATM straddle, 2x stop"),
          ("B", "0DTE straddle, IV>=HAR gate"), ("Bs", "0DTE straddle, IV>=HAR gate, 2x stop"),
          ("C", "0DTE 1-sd strangle"), ("Cs", "0DTE 1-sd strangle, 2x stop"),
          ("D", "next-expiry straddle, IV>=HAR gate, to expiry")]


def series(name, tag):
    if tag == "D":
        p = OUT / f"next_expiry_{name}.csv"
        if not p.exists() or p.stat().st_size < 5:
            return None
        d = pd.read_csv(p)
        if d.empty:
            return None
        return d.rename(columns={"D_net": "net", "D_gross": "gross"})[["day", "net", "gross", "holdout"]]
    p = OUT / f"zero_dte_{name}.csv"
    if not p.exists():
        return None
    z = pd.read_csv(p)
    col = f"{tag}_net"
    if col not in z:
        return None
    s = z[["day", col, f"{tag}_gross", "holdout"]].rename(columns={col: "net", f"{tag}_gross": "gross"})
    return s.dropna(subset=["net"])


def stats_of(s):
    x = s["net"].to_numpy(float)
    if len(x) < 2:
        return dict(n=len(x), net=float(x.sum()) if len(x) else 0.0, gross=float(s["gross"].sum()),
                    sr=np.nan, mdd=np.nan)
    eq = np.cumsum(x)
    mdd = float(np.max(np.maximum.accumulate(eq) - eq))
    return dict(n=len(x), net=float(x.sum()), gross=float(s["gross"].sum()),
                sr=float(x.mean() / x.std(ddof=1)) if x.std(ddof=1) > 0 else np.nan, mdd=mdd)


def report():
    names = [n for n in UND if (OUT / f"zero_dte_{n}.csv").exists()]
    rows, all_sr, hold = [], [], {}
    for n in names:
        for tag, label in STRATS:
            s = series(n, tag)
            if s is None or s.empty:
                continue
            dv, ho = stats_of(s[~s["holdout"]]), stats_of(s[s["holdout"]])
            hold[(n, tag)] = s[s["holdout"]]
            all_sr.append(ho["sr"])
            rows.append(dict(underlying=n, strategy=tag, label=label, dev=dv, hold=ho))
    sr_trials = [x for x in all_sr if np.isfinite(x)]
    N = len(rows)
    lines = []
    for r in rows:
        h = hold[(r["underlying"], r["strategy"])]
        x = h["net"].to_numpy(float)
        dsr = deflated_sharpe(x, sr_trials) if len(x) > 2 and len(sr_trials) > 1 else np.nan
        months = h.assign(m=h["day"].str[:7]).groupby("m")["net"].sum()
        worst = f"{months.idxmin()} {months.min():,.0f}" if len(months) else "-"
        ho = r["hold"]
        ok = (ho["net"] > 0 and np.isfinite(dsr) and dsr >= 0.95 and ho["n"] >= 100
              and ho["mdd"] < 0.5 * ho["net"])
        r.update(dsr=dsr, worst=worst, passed=ok)
    with open(OUT / "RESULTS.md", "w") as f:
        f.write("# US index options short premium: results\n\n")
        f.write(f"Trials N = {N}. Pass = holdout net > 0, DSR >= 0.95, >= 100 holdout trades, "
                "max drawdown < 50% of holdout net. USD per 1 contract, net of 0.75/contract/side "
                "(+0.60 SPX fee) and 1 tick + 0.5% of premium per leg per side (no quotes in the data).\n\n")
        f.write("| Underlying | Strategy | Dev trades | Dev net | Hold trades | Hold gross | Hold net "
                "| Hold Sharpe/trade | DSR | Hold max DD | Worst hold month | Pass |\n")
        f.write("|---|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            d, h = r["dev"], r["hold"]
            f.write(f"| {r['underlying']} | {r['strategy']} {r['label']} | {d['n']} | {d['net']:,.0f} | "
                    f"{h['n']} | {h['gross']:,.0f} | {h['net']:,.0f} | {h['sr']:.3f} | "
                    f"{r['dsr']:.2f} | {h['mdd']:,.0f} | {r['worst']} | {'PASS' if r['passed'] else 'fail'} |\n")
        f.write("\n## Net by year (USD)\n\n")
        yr = {}
        for n in names:
            for tag, _ in STRATS:
                s = series(n, tag)
                if s is None or s.empty:
                    continue
                yr[f"{n} {tag}"] = s.assign(y=s["day"].str[:4]).groupby("y")["net"].sum()
        if yr:
            t = pd.DataFrame(yr).fillna(0).round(0).astype(int)
            f.write(t.to_markdown() + "\n")
    print(open(OUT / "RESULTS.md").read())


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        for n in sys.argv[2:]:
            collect(n)
    elif sys.argv[1] == "report":
        report()


# ----------------------------------------------------------------- ETF set (HYPOTHESES_ETF.md)

ETFS = ["IWM", "DIA", "GLD", "SLV", "USO", "TLT", "EWJ", "EWG", "FXI", "EEM", "EWZ"]


def _grid(S):
    return [1.0, 0.5, 2.5, 5.0] if S >= 50 else [0.5, 1.0, 2.5]


def _listed(root, expiry, day, S, side, target):
    """Nearest listed strike to `target` (by trying the usual strike grids) and its bars on `day`."""
    for step in _grid(S):
        K = round(target / step) * step
        if side == "C" and target > S:
            K = math.ceil(target / step) * step
        if side == "P" and target < S:
            K = math.floor(target / step) * step
        b = leg_bars(fetch.occ(root, expiry, side, K), day)
        if b is not None:
            return K, b
    return None, None


def _next_expiry(root, day, S, trading_days, cache):
    """Nearest listed expiry after `day`: Fridays (Thursday if the Friday is not a
    session), weekly first, up to 6 weeks out. Found by probing the ATM call."""
    d0 = date.fromisoformat(day)
    for w in range(6):
        fri = d0 + timedelta(days=(4 - d0.weekday()) % 7 + 7 * w)
        if fri <= d0:
            fri += timedelta(days=7)
        e = str(fri) if str(fri) in trading_days else str(fri - timedelta(days=1))
        if e <= day or e not in trading_days:
            continue
        key = (day, e)
        if key not in cache:
            cache[key] = _listed(root, e, day, S, "C", S)
        if cache[key][0] is not None:
            return e, cache[key]
    return None, (None, None)


# The underlying feed is split-adjusted; listed option strikes are not. Divide the
# adjusted price by this factor before the split date to get the traded price.
SPLITS = {"USO": [("2020-04-29", 8.0)]}  # 1-for-8 reverse split


def _raw(name, day, px):
    for d, f in SPLITS.get(name, []):
        if day < d:
            px = px / f
    return px


def etf_trades(name, split_day):
    days = day_table(load_underlying_sym(name), 5)  # 5-minute bars: free daily row cap
    days.to_csv(OUT / f"days_{name}.csv")
    dev = pd.Series(days.index < split_day, index=days.index)
    f_rest, _ = har_fit(days["rv_rest"], dev)
    f_day, _ = har_fit(days["var_day"], dev)
    order = list(days.index)
    tds = set(order)
    root, cache, out = name, {}, []
    flat_gated, flat_base = 0, 0  # index of first day each book may trade again
    for i, day in enumerate(order):
        if i < min(flat_gated, flat_base):
            continue
        r = days.loc[day]
        S = _raw(name, day, r.spot)
        E, (K, cb) = _next_expiry(root, day, S, tds, cache)
        if E is None:
            continue
        pK, pb = _listed(root, E, day, S, "P", K)
        c0, p0 = price_at(cb, 600), price_at(pb, 600)
        if c0 is None or p0 is None or pK != K:
            continue
        straddle = c0 + p0
        implied = (straddle / STRADDLE_TO_SD / S) ** 2
        n_full = order.index(E) - i
        fc = f_rest.get(day, np.nan) + n_full * f_day.get(day, np.nan)
        gate = bool(np.isfinite(fc) and implied >= fc)
        SE = _raw(name, E, days.loc[E, "close"])
        j_after = order.index(E) + 1

        def book(tag, legs):
            recv = sum(p - penalty(root, p) for _, p in legs)
            settle = sum(max(0.0, SE - k) if cp == "C" else max(0.0, k - SE) for (cp, k), _ in legs)
            entry = sum(p for _, p in legs)
            out.append(dict(underlying=name, strategy=tag, day=day, expiry=E, spot=S,
                            strikes="/".join(f"{cp}{k:g}" for (cp, k), _ in legs),
                            entry=entry, implied_var=implied, forecast_var=fc, settle=settle,
                            gross=(entry - settle) * MULT,
                            net=(recv - settle) * MULT - COMMISSION * 2 * len(legs),
                            holdout=day >= split_day))

        if i >= flat_base:
            book("G", [(("C", K), c0), (("P", K), p0)])
            flat_base = j_after
        if i >= flat_gated and gate:
            book("E", [(("C", K), c0), (("P", K), p0)])
            sd = straddle / STRADDLE_TO_SD
            kc, scb = _listed(root, E, day, S, "C", S + sd)
            kp, spb = _listed(root, E, day, S, "P", S - sd)
            sc0, sp0 = price_at(scb, 600), price_at(spb, 600)
            if sc0 is not None and sp0 is not None:
                book("F", [(("C", kc), sc0), (("P", kp), sp0)])
            flat_gated = j_after
    t = pd.DataFrame(out)
    t.to_csv(OUT / f"etf_{name}.csv", index=False)
    print(name, "days", len(days), "trades", t.groupby("strategy").size().to_dict() if len(t) else 0,
          "api calls", fetch.calls)
    return t


def load_underlying_sym(name):
    UND.setdefault(name, ("us_stocks", name, name, 1.0, 0.0))
    return load_underlying(name, "5m")


def report_etf():
    frames = [pd.read_csv(p) for p in sorted(OUT.glob("etf_*.csv")) if p.stat().st_size > 5]
    if not frames:
        return
    t = pd.concat(frames)
    groups = list(t.groupby(["underlying", "strategy"]))
    srs = []
    for _, g in groups:
        h = g[g["holdout"]]["net"].to_numpy(float)
        if len(h) > 2 and h.std(ddof=1) > 0:
            srs.append(h.mean() / h.std(ddof=1))
    with open(OUT / "RESULTS_ETF.md", "w") as f:
        f.write("# US-listed ETF options short premium: results\n\n")
        f.write(f"Trials N = {len(groups)} (pre-registered 33). USD per 1 contract, net of costs and fill penalty. "
                "E = gated straddle to expiry, F = gated 1-sd strangle, G = ungated straddle (baseline).\n\n")
        f.write("| Underlying | Strategy | Dev trades | Dev net | Hold trades | Hold gross | Hold net | "
                "Hold Sharpe/trade | DSR | Hold max DD | Pass |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
        for (u, s), g in groups:
            dv, ho = stats_of(g[~g["holdout"]]), stats_of(g[g["holdout"]])
            x = g[g["holdout"]]["net"].to_numpy(float)
            dsr = deflated_sharpe(x, srs) if len(x) > 2 and len(srs) > 1 else np.nan
            ok = ho["net"] > 0 and np.isfinite(dsr) and dsr >= 0.95 and ho["n"] >= 60 and ho["mdd"] < 0.5 * ho["net"]
            f.write(f"| {u} | {s} | {dv['n']} | {dv['net']:,.0f} | {ho['n']} | {ho['gross']:,.0f} | "
                    f"{ho['net']:,.0f} | {ho['sr']:.3f} | {dsr:.2f} | {ho['mdd']:,.0f} | "
                    f"{'PASS' if ok else 'fail'} |\n")
    print(open(OUT / "RESULTS_ETF.md").read())


if __name__ == "__main__" and sys.argv[1] == "etf":
    OUT.mkdir(parents=True, exist_ok=True)
    split = split_day_from(day_table(load_underlying("SPY")))
    for n in sys.argv[2:] or ETFS:
        if not (OUT / f"etf_{n}.csv").exists():
            etf_trades(n, split)
    report_etf()
