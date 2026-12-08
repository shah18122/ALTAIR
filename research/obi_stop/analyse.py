#!/usr/bin/env python3
"""OBI option-sell stop-loss study: the verdict, by the rules fixed in
docs/research/obi_stop_study_2026-12-07.md before any result was seen.

    python3 research/obi_stop/analyse.py [TUNE_DIR] [--under banknifty] [--out FILE.md]

TUNE_DIR is altair_tune's output (data/live/tune) after
    altair_tune --strategy obistop --dry-run
Standard library only. Prints a short table and writes the markdown result.
"""
import csv, math, random, statistics, sys, itertools
from collections import defaultdict
from pathlib import Path

LABELS = ["S0 today: +25% or Rs 2,000", "S1 Rs 1,000 a trade", "S2 no price stop", "S3 premium 1.5x",
          "S4 premium 2x", "S5 future 2 sigma", "S6 time stop 2 min"]
N = len(LABELS)


def load(tune, under):
    daily = defaultdict(lambda: [0.0] * N)   # day -> net per setting, pooled over A-D
    trades = defaultdict(list)                 # setting -> [net]
    types = 0
    for t in "ABCD":
        f = tune / f"obistop_{under}_{t}.csv"
        if not f.exists():
            continue
        types += 1
        for r in csv.DictReader(f.open()):
            daily[r["day"]][int(r["setting"])] += float(r["net"])
        ft = tune / f"obistop_{under}_{t}_trades.csv"
        if ft.exists():
            for r in csv.DictReader(ft.open()):
                trades[int(r["setting"])].append(float(r["net"]))
    days = sorted(daily)
    return days, [[daily[d][s] for s in range(N)] for d in days], trades, types


def max_dd(xs):
    peak = cum = dd = 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        dd = max(dd, peak - cum)
    return dd


def sharpe(xs):
    if len(xs) < 2:
        return float("nan")
    sd = statistics.stdev(xs)
    return statistics.mean(xs) / sd if sd > 0 else float("nan")


def boot_diff(a, b, reps=20000, seed=7):
    """Paired bootstrap of the daily differences a - b: P(total > 0) and the SE of the total."""
    d = [x - y for x, y in zip(a, b)]
    rnd = random.Random(seed)
    tot = [sum(rnd.choice(d) for _ in d) for _ in range(reps)]
    return sum(t > 0 for t in tot) / reps, statistics.stdev(tot)


def boot_se(xs, reps=20000, seed=11):
    rnd = random.Random(seed)
    return statistics.stdev([sum(rnd.choice(xs) for _ in xs) for _ in range(reps)])


def pbo(mat):
    return pbo_matrix(mat)


def pbo_matrix(mat):
    """CSCV (Bailey et al.): days split into S blocks, every half in-sample; the share of
    splits where the in-sample best is below the median out of sample."""
    T = len(mat)
    S = min(8, T - T % 2)
    if S < 2:
        return float("nan")
    blocks = [list(range(T))[i::S] for i in range(S)]
    logits = []
    for ins in itertools.combinations(range(S), S // 2):
        i_rows = [r for b in ins for r in blocks[b]]
        o_rows = [r for b in range(S) if b not in ins for r in blocks[b]]
        n = len(mat[0])
        i_perf = [sum(mat[r][s] for r in i_rows) for s in range(n)]
        o_perf = [sum(mat[r][s] for r in o_rows) for s in range(n)]
        best = max(range(n), key=lambda s: i_perf[s])
        rank = sum(o_perf[s] <= o_perf[best] for s in range(n)) / (n + 1)
        logits.append(math.log(rank / (1 - rank)))
    return sum(l <= 0 for l in logits) / len(logits)


def dsr(xs, srs_all):
    return dsr_n(xs, srs_all, N)


def dsr_n(xs, srs_all, N):
    """Deflated Sharpe Ratio (Bailey & Lopez de Prado) of daily series xs, N trials."""
    T = len(xs)
    sr = sharpe(xs)
    if T < 3 or not math.isfinite(sr):
        return float("nan")
    var_sr = statistics.pvariance([s for s in srs_all if math.isfinite(s)]) if len(srs_all) > 1 else 0.0
    nd = statistics.NormalDist()
    e = 0.5772156649
    sr0 = math.sqrt(var_sr) * ((1 - e) * nd.inv_cdf(1 - 1 / N) + e * nd.inv_cdf(1 - 1 / (N * math.e))) if var_sr > 0 else 0.0
    m = statistics.mean(xs)
    sd = statistics.pstdev(xs)
    if sd == 0:
        return float("nan")
    sk = sum(((x - m) / sd) ** 3 for x in xs) / T
    ku = sum(((x - m) / sd) ** 4 for x in xs) / T
    den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    if den <= 0:
        return float("nan")
    return nd.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(den))


def main():
    args = sys.argv[1:]
    tune = Path(args[0]) if args and not args[0].startswith("--") else Path("data/live/tune")
    under = args[args.index("--under") + 1] if "--under" in args else "banknifty"
    out = Path(args[args.index("--out") + 1]) if "--out" in args else None
    days, mat, trades, types = load(tune, under)
    if not days:
        print(f"no obistop_{under}_* tables in {tune}: run altair_tune --strategy obistop --dry-run first")
        return 1
    cols = [[row[s] for row in mat] for s in range(N)]
    srs = [sharpe(c) for c in cols]
    L = [f"# OBI option-sell stop study: {under.upper()} result",
         "",
         f"{len(days)} FYERS tape day(s): {', '.join(days)}; trade types pooled: {types} of 4. Net of expenses, one lot.",
         "",
         "| stop | trades | net Rs | Rs/trade | hit | worst trade | worst day | max DD | days better than S0 | P(better than S0) |",
         "|---|---|---|---|---|---|---|---|---|---|"]
    stat = []
    for s in range(N):
        tr = trades.get(s, [])
        tot = sum(cols[s])
        better = sum(a > b for a, b in zip(cols[s], cols[0]))
        p, _ = boot_diff(cols[s], cols[0]) if s else (float("nan"), 0.0)
        stat.append((tot, better, p))
        L.append(f"| {LABELS[s]} | {len(tr)} | {tot:,.0f} | {tot / len(tr) if tr else float('nan'):,.0f} | "
                 f"{(sum(x > 0 for x in tr) / len(tr) * 100) if tr else float('nan'):.0f}% | {min(tr) if tr else float('nan'):,.0f} | "
                 f"{min(cols[s]):,.0f} | {max_dd(cols[s]):,.0f} | {better if s else '-'} of {len(days)} | "
                 f"{'-' if s == 0 else f'{p:.2f}'} |")
    pb = pbo(mat)
    # Rule 2: beats S0?
    winners = [s for s in range(1, N) if stat[s][0] > stat[0][0] and stat[s][1] > len(days) / 2 and stat[s][2] >= 0.90 and pb < 0.5]
    if winners:
        pick = max(winners, key=lambda s: stat[s][0])
        why = f"{LABELS[pick]} beats today's stop on every pre-registered test (net, days, bootstrap >= 0.90, PBO {pb:.2f} < 0.5)."
    else:
        best = max(range(N), key=lambda s: stat[s][0])
        se = boot_se(cols[best])
        near = [s for s in range(N) if stat[s][0] >= stat[best][0] - se and trades.get(s)]
        pick = max(near, key=lambda s: min(trades[s])) if near else best   # smallest loss: the least negative worst trade
        why = (f"No stop beats today's on the pre-registered tests (PBO {pb:.2f}). Rule 3: of the stops within one bootstrap SE "
               f"(Rs {se:,.0f}) of the best net ({LABELS[best]}), the one with the smallest worst trade is {LABELS[pick]}.")
    d = dsr(cols[pick], srs)
    L += ["", f"PBO across the 7 stops (CSCV over days): {pb:.2f}.",
          f"Deflated Sharpe of the pick ({N} trials): {d:.2f} -> " + ("profitable by the rule" if d >= 0.95 else "NOT shown profitable: paper only") + ".",
          "", f"**Recommended stop: {LABELS[pick]}.** {why}", "",
          f"Caveat: {len(days)} day(s) is far too few to prove a stop; these days were range-bound, and trend days, where stops matter, are missing."]
    text = "\n".join(L) + "\n"
    print(text)
    if out:
        out.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
