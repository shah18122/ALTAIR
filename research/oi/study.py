#!/usr/bin/env python3
"""research/oi/study.py -- the pre-registered OI positioning test (research/oi/HYPOTHESES.md).

    research/oi/fetch_nse.py --from 2019-01-01 --to 2026-12-16   # once: the NSE files
    research/oi/study.py                                          # writes research/oi/RESULTS.md

Reads the cache of fetch_nse.py and FYERS daily index bars (altair-data merged/spot + candles/).
Writes results/signals_daily.csv.gz (every signal, return and option leg per day), results/trials.csv
and RESULTS.md.
"""
from __future__ import annotations

import glob
import gzip
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "quant"))
import positioning as pz  # noqa: E402
from common import DATA, deflated_sharpe, holm, newey_west_t, pbo_cscv  # noqa: E402

CACHE = Path(os.environ.get("ALTAIR_OI_CACHE", HERE / "cache"))
OUT = HERE / "results"
DEV_END = pd.Timestamp("2022-12-31")
WARM_END = pd.Timestamp("2019-02-01")   # January 2019 fills the trapped book (HYPOTHESES.md, clarifications)
COST_DIR = 4e-4
COST_PTS = {"NIFTY": 1.0, "BANKNIFTY": 3.0}
SPOT = {"NIFTY": "nifty", "BANKNIFTY": "banknifty"}
SIGS = ["P1", "P2", "P3", "P4", "P5", "F1", "O1", "O2", "O3", "O4", "T1", "T2", "C1"]


def fyers_daily(name: str) -> pd.DataFrame:
    d = pd.read_csv(os.path.join(DATA, "merged", "spot", name, "1d", "clean.csv.gz"))
    d = d[d.source == "fyers"]
    d = d.assign(day=pd.to_datetime(d.time.str[:10]))[["day", "open", "close"]]
    extra = []
    for f in sorted(glob.glob(os.path.join(DATA, "candles", "spot", name, "1d", "*.csv"))):
        x = pd.read_csv(f)
        if len(x):
            extra.append(pd.DataFrame({"day": [pd.Timestamp(Path(f).stem)], "open": [x.open.iloc[-1]], "close": [x.close.iloc[-1]]}))
    if extra:
        d = pd.concat([d] + extra)
    return d.drop_duplicates("day", keep="last").set_index("day").sort_index()


def load_fo(day: str) -> pd.DataFrame:
    f = CACHE / "fo" / day[:4] / f"{day}.csv.gz"
    d = pd.read_csv(f)
    d["expiry"] = d.expiry.astype(str)
    return d


def build() -> pd.DataFrame:
    days = sorted(Path(p).name[:10] for p in glob.glob(str(CACHE / "fo" / "*" / "*.csv.gz")))
    part = {}
    for p in glob.glob(str(CACHE / "participant" / "*" / "*.csv")):
        s = Path(p).stem[-8:]
        try:
            part[f"{s[4:]}-{s[2:4]}-{s[:2]}"] = pz.participant_view(pz.participant(p))
        except (ValueError, KeyError):
            pass
    spot = {k: fyers_daily(v) for k, v in SPOT.items()}
    book = pz.TrappedBook()
    prev_rows, prev_snap, prev_part = None, {}, None
    rec = []
    for i, day in enumerate(days):
        rows = load_fo(day)
        book.update(rows)
        pv = part.get(day)
        ts = pd.Timestamp(day)
        for sym in SPOT:
            if ts not in spot[sym].index:
                continue
            s = pz.snapshot(day, sym, rows, prev_rows, book, float(spot[sym].loc[ts, "close"]))
            sg = pz.signals(s, prev_snap.get(sym))
            r = {"day": ts, "symbol": sym, "spot": s["spot"], "pcr": s.get("pcr", np.nan), "max_pain": s.get("max_pain"),
                 "put_wall": s.get("put_wall"), "call_wall": s.get("call_wall"), "expiry": s.get("expiry"), **sg}
            f = s.get("future")
            r.update({"fut_build": f["build"] if f else None, "fut_doi": f["doi"] if f else np.nan, "fut_dp": f["dp"] if f else np.nan})
            to, tf = s.get("trapped_options") or {}, s["trapped_futures"]
            r.update({"trap_ce_rs": to.get("ce_rs", np.nan), "trap_pe_rs": to.get("pe_rs", np.nan),
                      "trap_long_rs": tf["long_rs"], "trap_short_rs": tf["short_rs"]})
            if pv is not None and prev_part is not None:
                r["P1"] = np.sign(pv["FII"]["fut_ratio"] - prev_part["FII"]["fut_ratio"])
                r["P3"] = -np.sign(pv["Client"]["fut_ratio"] - prev_part["Client"]["fut_ratio"])
                r["P4"] = np.sign(pv["FII"]["opt_net"] - prev_part["FII"]["opt_net"])
                r["P5"] = np.sign(pv["Pro"]["fut_net"] - prev_part["Pro"]["fut_net"])
                r["raw_P1"] = pv["FII"]["fut_ratio"] - prev_part["FII"]["fut_ratio"]
                r["raw_P3"] = -(pv["Client"]["fut_ratio"] - prev_part["Client"]["fut_ratio"])
                r["raw_P4"] = pv["FII"]["opt_net"] - prev_part["FII"]["opt_net"]
                r["raw_P5"] = pv["Pro"]["fut_net"] - prev_part["Pro"]["fut_net"]
            if pv is not None:
                r["fii_ratio"] = pv["FII"]["fut_ratio"]
            rec.append(r)
            prev_snap[sym] = s
        prev_rows = rows
        if pv is not None:
            prev_part = pv
        if i % 200 == 0:
            print(day, flush=True)
    return pd.DataFrame(rec)


def add_targets(df: pd.DataFrame) -> pd.DataFrame:
    out = []
    for sym, g in df.groupby("symbol"):
        g = g.sort_values("day").copy()
        sp = fyers_daily(SPOT[sym])
        g["fii_med"] = g.fii_ratio.rolling(60, min_periods=40).median().shift(0)
        g["P2"] = np.sign(g.fii_ratio - g.fii_med)
        g["raw_P2"] = g.fii_ratio - g.fii_med
        g["pcr_med"] = g.pcr.rolling(60, min_periods=40).median()
        g["O2"] = np.sign(g.pcr - g.pcr_med)
        g["raw_O1"] = g.pcr.diff()
        g["raw_O2"] = g.pcr - g.pcr_med
        g["raw_O3"] = (g.max_pain - g.spot) / g.spot
        g["raw_O4"] = -(g.spot - (g.put_wall + g.call_wall) / 2) / g.spot
        g["raw_T1"] = np.log1p(g.trap_ce_rs.fillna(0)) - np.log1p(g.trap_pe_rs.fillna(0))
        g["raw_T2"] = np.log1p(g.trap_short_rs.fillna(0)) - np.log1p(g.trap_long_rs.fillna(0))
        g["raw_F1"] = g.F1
        base = [s for s in SIGS if s != "C1"]
        g["C1"] = np.sign(g[base].fillna(0).sum(axis=1))
        g["raw_C1"] = g[base].fillna(0).sum(axis=1)
        # next FYERS session after t
        idx = sp.index
        pos = idx.searchsorted(g.day, side="right")
        ok = pos < len(idx)
        nd = pd.Series(pd.NaT, index=g.index)
        nd[ok] = idx[pos[ok]]
        g["next_day"] = nd
        g["r_oc"] = np.log(sp.close.reindex(nd).values / sp.open.reindex(nd).values)
        g["next_open"] = sp.open.reindex(nd).values
        out.append(g)
    return pd.concat(out)


def option_legs(df: pd.DataFrame) -> pd.DataFrame:
    """ATM call and put of the near expiry on day t+1, NSE open -> close; short P&L net of cost."""
    pc, pp = [], []
    cache: dict[str, pd.DataFrame] = {}
    for r in df.itertuples():
        if pd.isna(r.next_day):
            pc.append(np.nan); pp.append(np.nan); continue
        d = r.next_day.date().isoformat()
        f = CACHE / "fo" / d[:4] / f"{d}.csv.gz"
        if d not in cache:
            cache[d] = load_fo(d) if f.is_file() else None
            if len(cache) > 8:
                cache.pop(next(iter(cache)))
        rows = cache[d]
        if rows is None:
            pc.append(np.nan); pp.append(np.nan); continue
        x = rows[(rows.symbol == r.symbol) & rows.right.isin(["CE", "PE"])]
        e = pz.near_expiry(x, d)
        x = x[x.expiry == e]
        if x.empty:
            pc.append(np.nan); pp.append(np.nan); continue
        k = x.strike.iloc[(x.strike - r.next_open).abs().argsort().iloc[0]]
        legs = {}
        for side in ("CE", "PE"):
            y = x[(x.strike == k) & (x.right == side)]
            if y.empty or not (y.open.iloc[0] > 0) or not (y.contracts.iloc[0] > 0):
                legs[side] = np.nan
                continue
            o, c = float(y.open.iloc[0]), float(y.close.iloc[0])
            legs[side] = o - c - (0.0125 * o + COST_PTS[r.symbol])
        pc.append(legs["CE"]); pp.append(legs["PE"])
    df = df.copy()
    df["short_ce"], df["short_pe"] = pc, pp
    return df


def evaluate(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for sym, g in df.groupby("symbol"):
        g = g[g.day >= WARM_END].dropna(subset=["r_oc"])
        both = g.dropna(subset=["short_ce", "short_pe"])
        for s in SIGS:
            sig = g[s].fillna(0)
            net = sig * g.r_oc - COST_DIR * sig.abs()
            sb = both[s].fillna(0)
            edge = sb * (both.short_pe - both.short_ce) / 2
            for fam, ser, days in (("direction", net, g.day), ("side", edge, both.day)):
                dv, ho = ser[days <= DEV_END], ser[days > DEV_END]
                dva = dv[g.loc[dv.index, s].fillna(0) != 0]
                hoa = ho[g.loc[ho.index, s].fillna(0) != 0]
                t, p2 = newey_west_t(hoa.values) if len(hoa) > 10 else (np.nan, np.nan)
                p1 = p2 / 2 if t > 0 else 1 - p2 / 2
                hit = np.nan
                ic = np.nan
                if fam == "direction":
                    hh = g[(g.day > DEV_END) & (g[s].fillna(0) != 0)]
                    hit = float((np.sign(hh[s]) == np.sign(hh.r_oc)).mean()) if len(hh) else np.nan
                    rc = f"raw_{s}"
                    hz = g[(g.day > DEV_END)].dropna(subset=[rc]) if rc in g else hh
                    ic = float(stats.spearmanr(hz[rc], hz.r_oc).correlation) if len(hz) > 30 else np.nan
                rows.append({"family": fam, "symbol": sym, "signal": s,
                             "dev_n": len(dva), "dev_mean": dva.mean(), "hold_n": len(hoa), "hold_mean": hoa.mean(),
                             "hold_t": t, "p_one": p1, "hold_sr_day": hoa.mean() / hoa.std(ddof=1) if len(hoa) > 2 else np.nan,
                             "hit": hit, "ic": ic, "_series": ho, "_all": ser})
    t = pd.DataFrame(rows)
    t["p_holm"] = holm(t.p_one.fillna(1).values)
    for fam in ("direction", "side"):
        m = t.family == fam
        srs = t.loc[m, "hold_sr_day"].dropna().values
        t.loc[m, "dsr"] = [deflated_sharpe(x[x != 0].values, srs) if (x != 0).sum() > 10 else np.nan for x in t.loc[m, "_series"]]
        M = pd.concat(list(t.loc[m, "_all"].values), axis=1).fillna(0).values
        t.loc[m, "pbo"] = pbo_cscv(M[: len(M) // 16 * 16], S=16)
    t["pass"] = (t.dev_mean > 0) & (t.hold_mean > 0) & (t.p_holm < 0.05) & (t.dsr > 0.95)
    return t


def main() -> int:
    OUT.mkdir(exist_ok=True)
    df = build()
    df = add_targets(df)
    df = option_legs(df)
    keep = ["day", "symbol", "spot", "expiry", "pcr", "max_pain", "put_wall", "call_wall", "fut_build", "fut_doi", "fut_dp",
            "trap_ce_rs", "trap_pe_rs", "trap_long_rs", "trap_short_rs", "fii_ratio"] + SIGS + ["next_day", "r_oc", "short_ce", "short_pe"]
    df[keep].to_csv(OUT / "signals_daily.csv.gz", index=False, float_format="%.6g")
    t = evaluate(df)
    t.drop(columns=["_series", "_all"]).to_csv(OUT / "trials.csv", index=False, float_format="%.6g")
    print(t.drop(columns=["_series", "_all"]).to_string())
    write_results(t, df)
    return 0


def write_results(t: pd.DataFrame, df: pd.DataFrame) -> None:
    passed = t[t["pass"]]
    if passed.empty:
        verdict = "No OI or participant signal passed (0 of 52): information only, never a trade trigger."
    else:
        verdict = ("Passed: " + ", ".join(f"{r.signal} {r.symbol} ({r.family})" for r in passed.itertuples())
                   + ". Candidates for PAPER only.")
    d = df.dropna(subset=["r_oc"])
    lines = [
        "# OI positioning study: results",
        "",
        "Pre-registration: research/oi/HYPOTHESES.md (committed before this run). Code: research/oi/study.py.",
        f"Run on {pd.Timestamp.now(tz='Asia/Kolkata'):%Y-%m-%d %H:%M} IST. Sessions with signals: "
        f"{d.day.min():%Y-%m-%d} .. {d.day.max():%Y-%m-%d}, NIFTY {int((d.symbol == 'NIFTY').sum())}, "
        f"BANKNIFTY {int((d.symbol == 'BANKNIFTY').sum())}. Dev to 2022-12-31, holdout from 2023-01-01.",
        "",
        f"**Verdict: {verdict}**",
        "",
        "Pass needs all of: dev mean > 0, holdout mean > 0, Holm p < 0.05 over 52 trials, Deflated Sharpe > 0.95.",
        "",
    ]
    for fam, unit in (("direction", "net log return per trade, after 4 bp"), ("side", "side edge in index points per day, chosen leg minus both-leg average")):
        x = t[t.family == fam]
        lines += [f"## {'Direction: next session open to close' if fam == 'direction' else 'Option selling: which side (real NSE ATM option prices, next session open to close)'}",
                  "", f"Unit: {unit}. PBO (CSCV, 16 blocks, full period, {len(x)} trials): {x.pbo.iloc[0]:.2f}.", "",
                  "| Signal | Index | Dev n | Dev mean | Holdout n | Holdout mean | t (NW) | Holm p | DSR |"
                  + (" Hit | IC |" if fam == "direction" else ""),
                  "|---|---|---|---|---|---|---|---|---|" + ("---|---|" if fam == "direction" else "")]
        scale = 1e4 if fam == "direction" else 1.0
        for r in x.itertuples():
            lines.append(f"| {r.signal} | {r.symbol} | {r.dev_n} | {r.dev_mean * scale:+.2f} | {r.hold_n} | {r.hold_mean * scale:+.2f} | "
                         f"{r.hold_t:+.2f} | {r.p_holm:.2f} | {r.dsr:.2f} |"
                         + (f" {r.hit:.3f} | {r.ic:+.3f} |" if fam == "direction" else ""))
        if fam == "direction":
            lines += ["", "Direction means are in basis points."]
        lines.append("")
    both = d.dropna(subset=["short_ce", "short_pe"])
    lines += ["## Context", ""]
    for sym, g in both.groupby("symbol"):
        lines.append(f"- {sym}: selling both ATM legs open to close averaged {((g.short_ce + g.short_pe) / 2).mean():+.2f} points per leg "
                     f"after costs over {len(g)} sessions (dev {((g.short_ce + g.short_pe) / 2)[g.day <= DEV_END].mean():+.2f}, "
                     f"holdout {((g.short_ce + g.short_pe) / 2)[g.day > DEV_END].mean():+.2f}).")
    lines += ["", "Per-day signals, returns and option legs: results/signals_daily.csv.gz; every trial: results/trials.csv.", ""]
    (HERE / "RESULTS.md").write_text("\n".join(lines))


if __name__ == "__main__":
    sys.exit(main())
