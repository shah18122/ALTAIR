#!/usr/bin/env python3
"""OBI option-sell fine-tune: the report fixed in docs/research/obi_tune_2026-12-07.md.

    python3 research/obi_stop/tune_analyse.py [TUNE_DIR] [--under nifty] [--out FILE.md] [--prefix obiwide]

Reads altair_tune's <prefix>_<under>_<T>.csv / _trades.csv (prefix obitune, or obiwide for the wide tune). Standard library only.
"""
import csv, math, statistics, sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyse import pbo_matrix, dsr_n, max_dd  # noqa: E402


def load(tune, under, prefix="obitune"):
    data = {}
    for t in "ABCD":
        f = tune / f"{prefix}_{under}_{t}.csv"
        if not f.exists():
            continue
        net, trips, params = defaultdict(dict), defaultdict(int), {}
        for r in csv.DictReader(f.open()):
            s = int(r["setting"])
            net[s][r["day"]] = float(r["net"])
            trips[s] += int(r["trips"])
            params[s] = r["params"]
        worst = defaultdict(lambda: 0.0)
        ft = tune / f"{prefix}_{under}_{t}_trades.csv"
        if ft.exists():
            for r in csv.DictReader(ft.open()):
                worst[int(r["setting"])] = min(worst[int(r["setting"])], float(r["net"]))
        data[t] = (net, trips, params, worst)
    return data


def main():
    a = sys.argv[1:]
    tune = Path(a[0]) if a and not a[0].startswith("--") else Path("data/live/tune")
    under = a[a.index("--under") + 1] if "--under" in a else "nifty"
    out = Path(a[a.index("--out") + 1]) if "--out" in a else None
    prefix = a[a.index("--prefix") + 1] if "--prefix" in a else "obitune"
    data = load(tune, under, prefix)
    if not data:
        print(f"no {prefix}_{under}_* tables in {tune}")
        return 1
    days = sorted({d for (net, *_ ) in data.values() for s in net for d in net[s]})
    L = [f"# OBI option-sell {'wide ' if prefix == 'obiwide' else ''}fine-tune: {under.upper()}", "",
         f"{len(days)} recorded tick-tape days ({days[0]} to {days[-1]}), one lot, net of expenses"
         + (" (stop Rs 1,000 a trade)." if prefix == "obitune" else "; stop, target, cost multiple and entry all tuned."), ""]
    trials, book, wf = [], [0.0] * len(days), [0.0] * len(days)
    for t, (net, trips, params, worst) in data.items():
        L += [f"## Type {t}", "", "| setting | trades | net Rs | worst trade |", "|---|---|---|---|"]
        tot = {s: sum(net[s].get(d, 0.0) for d in days) for s in net}
        for s in sorted(net):
            L.append(f"| {params[s]}{' (today)' if s == 0 else ''} | {trips[s]} | {tot[s]:,.0f} | {worst[s]:,.0f} |")
            trials.append([net[s].get(d, 0.0) for d in days])
        holds = defaultdict(list)   # hold_min -> every setting's net at that hold
        for s in net:
            h = next((kv.split("=")[1] for kv in params[s].split() if kv.startswith("hold_min=")), None)
            if h is not None:
                holds[h].append(tot[s])
        if len(holds) > 1:
            L += ["", "By hold (does the edge survive longer holds?):", "", "| hold min | settings | best net Rs | median net Rs |", "|---|---|---|---|"]
            for h in sorted(holds, key=float):
                L.append(f"| {h} | {len(holds[h])} | {max(holds[h]):,.0f} | {statistics.median(holds[h]):,.0f} |")
        best = max(net, key=lambda s: (tot[s], s == 0))
        keep = tot[best] > 0
        L += ["", f"Best: {params[best]}, net Rs {tot[best]:,.0f}" + (" -> kept" if keep else " -> dropped (loses even at its best)"), ""]
        if keep:
            for i, d in enumerate(days):
                book[i] += net[best].get(d, 0.0)
        # walk-forward: day i traded with the setting best on days before it (today's on day 0, flat if that loses)
        for i, d in enumerate(days):
            if i == 0:
                continue
            past = {s: sum(net[s].get(x, 0.0) for x in days[:i]) for s in net}
            b = max(past, key=lambda s: (past[s], s == 0))
            if past[b] > 0:
                wf[i] += net[b].get(d, 0.0)
    T = list(map(list, zip(*trials)))
    pb = pbo_matrix(T)
    d = dsr_n(book, [statistics.mean(c) / statistics.stdev(c) if len(c) > 1 and statistics.stdev(c) > 0 else float("nan") for c in trials], len(trials))
    ins, oos = sum(book), sum(wf)
    credible = oos > 0 and pb < 0.5 and d >= 0.95
    L += ["## The tuned book", "",
          f"* In sample ({len(days)} days, best setting per type, losing types dropped): **Rs {ins:,.0f}**, worst day Rs {min(book):,.0f}, max drawdown Rs {max_dd(book):,.0f}.",
          f"* Walk-forward (no peeking): Rs {oos:,.0f} over days 2-{len(days)}.",
          f"* PBO over {len(trials)} settings: {pb:.2f}. Deflated Sharpe (N = {len(trials)}): {d:.2f}.",
          "", "**Verdict:** " + ("made money in sample" if ins > 0 else "loses even in sample")
          + ("; credible on the checks." if credible else "; NOT credible yet (walk-forward / PBO / DSR): paper only, judge on forward days.")]
    text = "\n".join(L) + "\n"
    print(text)
    if out:
        out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
