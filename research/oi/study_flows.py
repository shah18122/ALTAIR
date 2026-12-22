#!/usr/bin/env python3
"""research/oi/study_flows.py -- the pre-registered abnormality-flag test (HYPOTHESES_FLOWS.md).

Needs research/oi/fetch_nse.py's cache (with participant_vol/) and research/oi/study.py's
results/signals_daily.csv.gz (the ATM straddle legs). Writes results/flows_daily.csv.gz,
results/flows_trials.csv and RESULTS_FLOWS.md.
"""
from __future__ import annotations

import glob
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "quant"))
import positioning as pz  # noqa: E402
import study as st  # noqa: E402
from common import deflated_sharpe, holm, newey_west_t, pbo_cscv  # noqa: E402

FLAGS = ["A1", "A2", "A3", "A4", "A5", "A6", "A0"]


def part_files(kind: str) -> dict[str, dict]:
    out = {}
    for p in glob.glob(str(st.CACHE / kind / "*" / "*.csv")):
        s = Path(p).stem[-8:]
        try:
            out[f"{s[4:]}-{s[2:4]}-{s[:2]}"] = pz.participant(p)
        except (ValueError, KeyError):
            pass
    return out


def build() -> pd.DataFrame:
    oi, vol = part_files("participant"), part_files("participant_vol")
    days = sorted(Path(p).name[:10] for p in glob.glob(str(st.CACHE / "fo" / "*" / "*.csv.gz")))
    rec, prev_rows, prev_oi = [], None, None
    for i, day in enumerate(days):
        rows = st.load_fo(day)
        o, v = oi.get(day), vol.get(day)
        base = {"day": pd.Timestamp(day)}
        if o is not None and v is not None and prev_oi is not None:
            vw = pz.participant_view(o)
            base.update({
                "x1": pz.churn(o, v, ("Pro", "Client")),
                "x2": pz.intraday_share(o, prev_oi, v),
                "x3": vw["FII"]["fut_net"] - pz.participant_view(prev_oi)["FII"]["fut_net"],
                "x4": pz.hedged_share(vw["FII"]),
                **{f"intraday_{t}": pz.intraday_share(o, prev_oi, v, (t,)) for t in pz.TYPES},
                **{f"hedged_{t}": pz.hedged_share(vw[t]) for t in pz.TYPES},
            })
        for sym in st.SPOT:
            r = rows[rows.symbol == sym]
            ex = pz.near_expiry(r, day)
            x5 = x6 = np.nan
            if ex and prev_rows is not None:
                ch = pz.chain(r, ex)
                pch = pz.chain(prev_rows[prev_rows.symbol == sym], ex)
                x5 = pz.fresh_oi(ch, pch)
                x6 = pz.straddle_pair_share(pz.strike_changes(ch, pch, new_is_zero=True))
            rec.append({**base, "symbol": sym, "x5": x5, "x6": x6})
        prev_rows = rows
        if o is not None:
            prev_oi = o
        if i % 250 == 0:
            print(day, flush=True)
    df = pd.DataFrame(rec)
    out = []
    for sym, g in df.groupby("symbol"):
        g = g.sort_values("day").copy()
        for k in range(1, 7):
            x = g[f"x{k}"]
            m = x.shift(1).rolling(60, min_periods=40).mean()
            s = x.shift(1).rolling(60, min_periods=40).std()
            g[f"z{k}"] = (x - m) / s
            g[f"A{k}"] = (g[f"z{k}"].abs() > 2).astype(float).where(g[f"z{k}"].notna())
        g["A0"] = g[[f"A{k}" for k in range(1, 7)]].max(axis=1)
        out.append(g)
    return pd.concat(out)


def evaluate(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sym, g in df.groupby("symbol"):
        g = g[(g.day >= st.WARM_END)].dropna(subset=["short_ce", "short_pe"])
        strad = g.short_ce + g.short_pe
        for f in FLAGS:
            on = g[f].fillna(0) > 0
            for rule, ser in (("skip", -strad.where(on, 0.0)), ("only", strad.where(on, 0.0))):
                act = ser[on]
                dv, ho = act[g.day[on] <= st.DEV_END], act[g.day[on] > st.DEV_END]
                t, p2 = newey_west_t(ho.values) if len(ho) > 10 else (np.nan, np.nan)
                p1 = p2 / 2 if t > 0 else 1 - p2 / 2
                rows.append({"flag": f, "rule": rule, "symbol": sym, "dev_n": len(dv), "dev_mean": dv.mean(),
                             "hold_n": len(ho), "hold_mean": ho.mean(), "hold_t": t, "p_one": p1,
                             "hold_sr_day": ho.mean() / ho.std(ddof=1) if len(ho) > 2 else np.nan,
                             "_series": ho, "_all": ser})
    t = pd.DataFrame(rows)
    t["p_holm"] = holm(t.p_one.fillna(1).values)
    srs = t.hold_sr_day.dropna().values
    t["dsr"] = [deflated_sharpe(x.values, srs) if len(x) > 10 else np.nan for x in t["_series"]]
    M = pd.concat(list(t["_all"].values), axis=1).fillna(0).values
    t["pbo"] = pbo_cscv(M[: len(M) // 16 * 16], S=16)
    t["pass"] = (t.dev_mean > 0) & (t.hold_mean > 0) & (t.p_holm < 0.05) & (t.dsr > 0.95)
    return t


def write_results(t: pd.DataFrame, df: pd.DataFrame) -> None:
    passed = t[t["pass"]]
    verdict = ("No abnormality flag helped option selling (0 of 28): flags are information only."
               if passed.empty else "Passed: " + ", ".join(f"{r.flag} {r.rule} {r.symbol}" for r in passed.itertuples())
               + ". Paper candidates only.")
    d = df.dropna(subset=["short_ce", "short_pe"])
    d = d[d.day >= st.WARM_END]
    lines = ["# Inferred participants and abnormality flags: results", "",
             "Pre-registration: research/oi/HYPOTHESES_FLOWS.md (committed before this run). Code: research/oi/study_flows.py.",
             f"Run {pd.Timestamp.now(tz='Asia/Kolkata'):%Y-%m-%d %H:%M} IST; {d.day.min():%Y-%m-%d} .. {d.day.max():%Y-%m-%d}.", "",
             f"**Verdict: {verdict}**", "",
             "Unit: index points per day (both ATM legs, after costs), on the days the rule acts. "
             f"PBO (CSCV, 16 blocks, 28 trials): {t.pbo.iloc[0]:.2f}.", "",
             "| Flag | Rule | Index | Dev n | Dev mean | Holdout n | Holdout mean | t (NW) | Holm p | DSR |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for r in t.itertuples():
        lines.append(f"| {r.flag} | {r.rule} | {r.symbol} | {r.dev_n} | {r.dev_mean:+.2f} | {r.hold_n} | {r.hold_mean:+.2f} | "
                     f"{r.hold_t:+.2f} | {r.p_holm:.2f} | {r.dsr:.2f} |")
    lines += ["", "## How often each flag fires and the straddle on the next day", "",
              "| Flag | Index | Days flagged | Straddle after flag | Straddle other days |", "|---|---|---|---|---|"]
    for sym, g in d.groupby("symbol"):
        s = g.short_ce + g.short_pe
        for f in FLAGS:
            on = g[f].fillna(0) > 0
            lines.append(f"| {f} | {sym} | {int(on.sum())} ({on.mean():.0%}) | {s[on].mean():+.2f} | {s[~on].mean():+.2f} |")
    lines += ["", "## Inferred participants, averages", ""]
    one = d.drop_duplicates("day")
    for tp in pz.TYPES:
        lines.append(f"- {tp}: intraday share of index options {one[f'intraday_{tp}'].mean():.0%}, "
                     f"futures net offset by options {one[f"hedged_{tp}"].mean():.0%} on average.")
    lines.append("")
    (HERE / "RESULTS_FLOWS.md").write_text("\n".join(lines))


def main() -> int:
    if "--reuse" in sys.argv and (st.OUT / "flows_daily.csv.gz").is_file():
        df = pd.read_csv(st.OUT / "flows_daily.csv.gz", parse_dates=["day"])
    else:
        df = build()
        legs = pd.read_csv(st.OUT / "signals_daily.csv.gz", parse_dates=["day"])[["day", "symbol", "short_ce", "short_pe"]]
        df = df.merge(legs, on=["day", "symbol"], how="left")
        df.to_csv(st.OUT / "flows_daily.csv.gz", index=False, float_format="%.6g")
    t = evaluate(df)
    t.drop(columns=["_series", "_all"]).to_csv(st.OUT / "flows_trials.csv", index=False, float_format="%.6g")
    print(t.drop(columns=["_series", "_all"]).to_string())
    write_results(t, df)
    return 0


if __name__ == "__main__":
    sys.exit(main())
