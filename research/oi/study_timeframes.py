#!/usr/bin/env python3
"""research/oi/study_timeframes.py -- the test pre-registered in HYPOTHESES_TIMEFRAMES.md.

Selling NIFTY weekly / BANKNIFTY monthly options, decided on the evening of t and sold at the open of
t+1, held 1, 2, 3 or 5 sessions or to expiry; straddle, strangle, put, call and the OI signal leg;
with and without OI conditions. Every trial reports gross (no costs) and net, with every trade.
Run A (pre-registered) fixes the strikes at the close of t; variant B picks them at the open of t+1.

    research/oi/option_paths.py            # results/paths_daily.csv.gz (NSE daily F&O cache)
    research/oi/study_timeframes.py        # -> results/timeframes_trials.csv, RESULTS_TIMEFRAMES.md,
                                           #    data/research/oi/timeframes_trades.csv.gz (every trade)
"""
from __future__ import annotations

import argparse
import csv
import gzip
import sys
from pathlib import Path

import numpy as np
from scipy import stats

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "research" / "quant"))
import timeframes as tf                                      # noqa: E402  one definition of the trade
from common import deflated_sharpe, holm, newey_west_t, pbo_cscv  # noqa: E402

FROM, SPLIT = "2019-02-01", "2022-12-31"
CONDS = (("always", "A0", "all"), ("skip A0", "A0", "skip"), ("only A0", "A0", "only"),
         ("long build-up", "long_build", "only"), ("short build-up", "short_build", "only"),
         ("short covering", "short_cover", "only"), ("long unwinding", "long_unwind", "only"))


def trials(strikes: str) -> list[dict]:
    """29 rules for each index and hold: 290 trials (HYPOTHESES_TIMEFRAMES.md)."""
    out = []
    for sym in ("NIFTY", "BANKNIFTY"):
        for hold in tf.HOLDS:
            base = {"strikes": strikes, "index": sym, "hold": hold}
            for st in ("straddle", "strangle"):
                out += [{**base, "structure": st, "rule": f"{st} {name}", "cond": c, "when": w, "signal": ""}
                        for name, c, w in CONDS]
            out += [{**base, "structure": st, "rule": f"{st} always", "cond": "", "when": "all", "signal": ""}
                    for st in ("put", "call")]
            out += [{**base, "structure": "signal", "rule": f"{s} leg", "cond": "", "when": "all", "signal": s}
                    for s in tf.SIGNALS]
    return out


def max_dd(nets: list[float]) -> float:
    eq = np.concatenate([[0.0], np.cumsum(nets)])
    return float((eq - np.maximum.accumulate(eq)).min())


def series(pos: list[dict], days: list[str]) -> np.ndarray:
    """Daily return: each trade's net points / F on its exit day, 0 on other days."""
    at = {p["exit_day"]: p["ret"] for p in pos}
    return np.array([at.get(d, 0.0) for d in days])


def one_sided(t: float, p2: float) -> float:
    return p2 / 2 if t > 0 else 1 - p2 / 2


def run(trades_out: Path) -> tuple[list[dict], dict, str]:
    paths, sigs, flows = tf.table("paths_daily"), tf.table("signals_daily"), tf.table("flows_daily")
    last = max(ev for ev, _ in sigs)
    trades_out.parent.mkdir(parents=True, exist_ok=True)
    rows, pbo = [], {}
    with gzip.open(trades_out, "wt", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["strikes", "index", "hold", "rule", "evening", "period", "entry_day", "exit_day", "legs", "entry",
                    "exit", "settled", "gross", "costs", "net", "net_2x_slip", "why"])
        for strikes in ("close", "open"):                      # run A (pre-registered), then variant B
            r, pbo[strikes] = family(strikes, paths, sigs, flows, last, w)
            rows += r
    return rows, pbo, last


def family(strikes: str, paths: dict, sigs: dict, flows: dict, last: str, w) -> tuple[list[dict], float]:
    """One set of 290 trials with its own Holm, Deflated Sharpe, PBO and OI comparisons."""
    cal = sorted({r[c] for r in paths.values() for c in ("day", "d1", "d2", "d3", "d4", "d5") if r[c]})
    full = [d for d in cal if d > FROM]
    hold_days = [d for d in cal if d > SPLIT]
    rows, M, by_key = [], [], {}
    for tr in trials(strikes):
        pos, skipped = tf.positions(paths, sigs, flows, tr["index"], tr["structure"], tr["hold"],
                                    tr["cond"] or "A0", tr["when"], tr["signal"] or "F1", d0=FROM, d1=last,
                                    strikes=strikes)
        dev = [p for p in pos if p["day"] <= SPLIT]
        hol = [p for p in pos if p["day"] > SPLIT]
        for p in pos:
            w.writerow([strikes, tr["index"], tr["hold"], tr["rule"], p["day"], "dev" if p["day"] <= SPLIT else "holdout",
                        p["entry_day"], p["exit_day"], " + ".join(x["label"] for x in p["legs"]),
                        " + ".join(f"{x['entry']:g}" for x in p["legs"]),
                        " + ".join(f"{x['exit']:.2f}" for x in p["legs"]), "yes" if p["settled"] else "no",
                        f"{p['gross']:.2f}", f"{p['costs']:.2f}", f"{p['net']:.2f}", f"{p['net_2x']:.2f}", p["why"]])
        x_full, x_hold = series(pos, full), series(hol, hold_days)
        t_h, p2 = newey_west_t(x_hold, lags=5) if len(hol) > 1 else (np.nan, 1.0)
        nets = [p["net"] for p in pos]
        row = {**tr, "trades": len(pos), "trades_dev": len(dev), "trades_holdout": len(hol),
               "win_pct": 100 * np.mean([n > 0 for n in nets]) if nets else np.nan,
               "gross": sum(p["gross"] for p in pos), "costs": sum(p["costs"] for p in pos), "net": sum(nets),
               "net_2x_slip": sum(p["net_2x"] for p in pos),
               "gross_dev": sum(p["gross"] for p in dev), "net_dev": sum(p["net"] for p in dev),
               "gross_holdout": sum(p["gross"] for p in hol), "net_holdout": sum(p["net"] for p in hol),
               "net_per_trade": np.mean(nets) if nets else np.nan, "worst": min(nets) if nets else np.nan,
               "max_dd": max_dd(nets), "r_dev": sum(p["ret"] for p in dev), "r_holdout": sum(p["ret"] for p in hol),
               "t_holdout": t_h, "p_one": one_sided(t_h, p2) if np.isfinite(t_h) else 1.0,
               "sharpe": x_full.mean() / x_full.std(ddof=1) if x_full.std() > 0 else np.nan,
               "no_trade_days": len(skipped)}
        rows.append(row)
        M.append(x_full)
        by_key[(tr["index"], tr["hold"], tr["rule"])] = (row, [p["net"] for p in hol])
    M = np.array(M).T
    srs = np.array([r["sharpe"] for r in rows])
    ok = srs[np.isfinite(srs)]
    for r, x in zip(rows, M.T):
        r["dsr"] = deflated_sharpe(x, ok) if np.isfinite(r["sharpe"]) else 0.0
    for r, ph in zip(rows, holm([r["p_one"] for r in rows])):
        r["p_holm"] = ph
    pbo = pbo_cscv(M, S=16)
    for r in rows:
        r["pass"] = bool(r["r_dev"] > 0 and r["r_holdout"] > 0 and r["p_holm"] < 0.05 and r["dsr"] >= 0.95
                         and pbo < 0.5)
    oi_adds_value(rows, by_key)
    return rows, pbo


def oi_adds_value(rows: list[dict], by_key: dict) -> None:
    """Holdout net per trade of each OI rule minus its baseline: the same structure 'always', or for a
    signal leg the mean of put-always and call-always (Welch t against the two pooled). Holm over 250."""
    tests = []
    for r in rows:
        k = (r["index"], r["hold"])
        if r["structure"] in ("straddle", "strangle") and r["when"] != "all":
            base = by_key[(*k, f"{r['structure']} always")][1]
            ref = float(np.mean(base)) if base else np.nan
        elif r["structure"] == "signal":
            put, call = by_key[(*k, "put always")][1], by_key[(*k, "call always")][1]
            base = put + call
            ref = (np.mean(put) + np.mean(call)) / 2 if put and call else np.nan
        else:
            continue
        mine = by_key[(*k, r["rule"])][1]
        if len(mine) > 1 and len(base) > 1:
            t, p = stats.ttest_ind(mine, base, equal_var=False)
        else:
            t, p = np.nan, 1.0
        r["vs_base"] = (np.mean(mine) - ref) if mine else np.nan
        r["t_vs_base"], r["p_vs_base"] = t, p
        tests.append(r)
    for r, ph in zip(tests, holm([r["p_vs_base"] for r in tests])):
        r["p_vs_base_holm"] = ph
        r["oi_adds_value"] = bool(r["vs_base"] > 0 and ph < 0.05)
    assert len(tests) == 250, len(tests)


COLS = ["strikes", "index", "hold", "rule", "structure", "cond", "when", "signal", "trades", "trades_dev", "trades_holdout",
        "win_pct", "gross", "costs", "net", "net_2x_slip", "gross_dev", "net_dev", "gross_holdout", "net_holdout",
        "net_per_trade", "worst", "max_dd", "r_dev", "r_holdout", "t_holdout", "p_one", "p_holm", "sharpe", "dsr",
        "pass", "vs_base", "t_vs_base", "p_vs_base", "p_vs_base_holm", "oi_adds_value", "no_trade_days"]


def lakh(x: float) -> str:
    return f"{x / 1e5:+.2f}"


NAMES = {"close": "Run A (pre-registered): strikes fixed at the close of t",
         "open": "Variant B (added after run A): strikes picked at the open of t+1"}


def report(rows: list[dict], pbo: dict, last: str) -> str:
    L = ["# Option selling across holding periods, with and without OI: results", "",
         "Pre-registered in HYPOTHESES_TIMEFRAMES.md (pushed before each run). NIFTY weekly and BANKNIFTY "
         "monthly, decided on the evening of t, sold at the open of t+1, one lot (NIFTY 65, BANKNIFTY 30), "
         f"evenings {FROM} .. {last}; dev to {SPLIT}, holdout after. Rupees per lot; gross = before costs, "
         "net = after costs (research/s1_straddle 2026 rates). Daily files: hold 1 is the open to the close of "
         "the same session, with nothing in between; a hold ends early at expiry (intrinsic value).", ""]
    for k in ("close", "open"):
        fam = [r for r in rows if r["strikes"] == k]
        L.append(f"- **{NAMES[k]}: {sum(r['pass'] for r in fam)} of {len(fam)} pass** (PBO {pbo[k]:.2f}); OI adds "
                 f"value in {sum(bool(r.get('oi_adds_value')) for r in fam)} of 250 comparisons.")
    L += ["", "Pass = net mean > 0 in dev and holdout, holdout Newey-West p < 0.05 after Holm over 290, Deflated "
          "Sharpe >= 0.95, PBO < 0.5. Variant B was added after seeing run A, so a pass there would be a lead for "
          "a paper trial, not proof.", ""]
    for k in ("close", "open"):
        fam = [r for r in rows if r["strikes"] == k]

        def get(sym, h, rule):
            return next(x for x in fam if x["index"] == sym and x["hold"] == h and x["rule"] == rule)

        L += [f"## {NAMES[k]}", "", "Sell every day: gross / net, Rs lakh per lot, 2019-02 .. 2026-12. Hold = sessions "
              "counted from the entry session; E = to expiry.", ""]
        for sym in ("NIFTY", "BANKNIFTY"):
            L += [f"| {sym} | " + " | ".join(f"hold {h}" for h in tf.HOLDS) + " | 2023 on, net (hold 1..E) |",
                  "|---|" + "---|" * (len(tf.HOLDS) + 1)]
            for rule in ("straddle always", "strangle always", "put always", "call always"):
                cells = [f"{lakh(get(sym, h, rule)['gross'])} / {lakh(get(sym, h, rule)['net'])}" for h in tf.HOLDS]
                hold_net = " ".join(lakh(get(sym, h, rule)["net_holdout"]) for h in tf.HOLDS)
                L.append(f"| {rule} | " + " | ".join(cells) + f" | {hold_net} |")
            L.append("")
        L += ["Best 10 by holdout net:", "",
              "| index | hold | rule | trades | gross | costs | net | 2023 on | worst | max DD | t | Holm p | DSR |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in sorted(fam, key=lambda r: -r["net_holdout"])[:10]:
            L.append(f"| {r['index']} | {r['hold']} | {r['rule']} | {r['trades']} | {lakh(r['gross'])} | "
                     f"{lakh(r['costs'])} | {lakh(r['net'])} | {lakh(r['net_holdout'])} | {r['worst']:,.0f} | "
                     f"{r['max_dd']:,.0f} | {r['t_holdout']:.2f} | {r['p_holm']:.2f} | {r['dsr']:.2f} |")
        L += ["", "Does OI help? Smallest p first (holdout net per trade minus the plain rule):", "",
              "| index | hold | rule | vs plain, Rs/trade | Welch t | p | Holm p |", "|---|---|---|---|---|---|---|"]
        for r in sorted((r for r in fam if "vs_base" in r), key=lambda r: r["p_vs_base"])[:8]:
            L.append(f"| {r['index']} | {r['hold']} | {r['rule']} | {r['vs_base']:+,.0f} | {r['t_vs_base']:.2f} | "
                     f"{r['p_vs_base']:.3f} | {r['p_vs_base_holm']:.2f} |")
        L.append("")
    L += ["Notes: NSE re-dates listed expiries now and then (holidays; the 2023-25 weekday changes); "
          "option_paths.py follows the contract under its new date. NSE's archive has no F&O file for 2021-03-30 "
          "or the weekend special sessions, so those days are skipped. For NIFTY, hold 5 and E are nearly the "
          "same: the weekly expiry usually comes within 5 sessions. Costs at 2x slippage are in the trials file "
          "(net_2x_slip).", "",
          "Every trial: results/timeframes_trials.csv. Every trade: altair-data "
          "research/oi/study/timeframes_trades.csv.gz. Simulator > Backtest > oi_options runs any rule.", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trades", type=Path, default=ROOT / "data" / "research" / "oi" / "timeframes_trades.csv.gz")
    a = ap.parse_args()
    rows, pbo, last = run(a.trades)
    with open(HERE / "results" / "timeframes_trials.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        for r in rows:
            w.writerow({k: (f"{v:.6g}" if isinstance(v, float) else v) for k, v in r.items()})
    (HERE / "RESULTS_TIMEFRAMES.md").write_text(report(rows, pbo, last))
    for k in ("close", "open"):
        fam = [r for r in rows if r["strikes"] == k]
        print(f"strikes {k}: {sum(r['pass'] for r in fam)} of {len(fam)} pass; PBO {pbo[k]:.2f}")
    print(f"trades -> {a.trades}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
