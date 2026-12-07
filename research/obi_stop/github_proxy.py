#!/usr/bin/env python3
"""OBI option-sell stop study, PROXY run from GitHub data only (altair-data), while the
tape replay (ops/linux/obi_stop_study.sh) is not available.

    python3 -I research/obi_stop/github_proxy.py ALTAIR_DATA_DIR OUT_DIR

What it uses (all FYERS, all in altair-data):
  * the OBI BANKNIFTY option-sell signals the live engine logged in
    paper/ledger/decisions.csv.gz (time, trade type, direction; before 2026-12-04 the
    cost gate blocked them, so they are signals that were NOT traded);
  * FYERS 1-minute bars of the BANKNIFTY chain, future and index (fyers_chain/<day>/).
What it approximates (the tape replay does these exactly):
  * strike: 1 strike OTM from the index, nearest expiry; NO IV/RV pick (no bid IV here);
  * fills: sold at the next minute's open less half a spread, bought back at the
    stop/target level or the minute's close plus half a spread (spread 1.0 pt assumed);
  * inside a minute the stop is checked before the target (conservative);
  * A/B pressure reversal = an opposite A/B signal logged; continuation = a new same-way
    signal on the same strike restarts the time stop.
Writes OUT_DIR/obistop_banknifty_<T>.csv and _trades.csv in altair_tune's format, so
research/obi_stop/analyse.py gives the pre-registered verdict.
"""
import csv, gzip, math, re, sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

LOT, STEP, SPREAD, SAFETY = 30, 100.0, 1.0, 2.0
TARGET, HOLD_MIN, COOLDOWN_S, MAX_TRADES, DAY_LIMIT = 0.15, 5, 30, 40, 5000.0
STOPS = [  # (premium stop pct, rupee cap, vol k, hold min) -- the pre-registered S0..S6
    (0.25, 2000.0, 0, 5), (1e9, 1000.0, 0, 5), (1e9, 1e12, 0, 5), (0.5, 1e12, 0, 5),
    (1.0, 1e12, 0, 5), (1e9, 1e12, 2.0, 5), (1e9, 1e12, 0, 2)]


def leg_cost(px, qty, sell):
    t = px * qty
    brok, exch, sebi, ipft = 20.0, t * 0.0003503, t * 10 / 1e7, t * 0.000005
    return brok + exch + sebi + ipft + 0.18 * (brok + exch + sebi + ipft) + (t * 0.0015 if sell else t * 0.00003)


def direction(typ, text):
    if typ == "A": return 1
    if typ == "B": return -1
    if typ == "C": return -1 if "buying" in text.split("absorption:")[1][:20] else 1
    if typ == "D": return -1 if "bids pulled" in text else 1
    return 0


def load_signals(data):
    sig = defaultdict(list)  # (day, type) -> [(datetime, dir)]
    seen = set()
    with gzip.open(data / "paper/ledger/decisions.csv.gz", "rt") as f:
        for r in csv.DictReader(f):
            m = re.match(r"OBI ([ABCD]) option-sell BANKNIFTY$", r["model"])
            if not m or not r["time"] or "no entry:" not in r["decision"]: continue
            if (r["ns"], m.group(1)) in seen: continue
            seen.add((r["ns"], m.group(1)))
            d = direction(m.group(1), r["decision"])
            if d == 0 or "signal" in r["decision"][:20]: continue
            t = datetime.strptime(r["time"], "%Y-%m-%d %H:%M:%S")
            sig[(t.date().isoformat(), m.group(1))].append((t, d))
    for k in sig: sig[k].sort()
    return sig


def load_day(data, day):
    f = data / "fyers_chain" / day / "BANKNIFTY_1m.csv.gz"
    meta = data / "fyers_chain" / day / "BANKNIFTY.csv.gz"
    if not f.exists(): return None
    info = {}
    with gzip.open(meta, "rt") as m:
        for r in csv.DictReader(m): info[r["ticker"]] = r
    bars = defaultdict(dict)  # ticker -> minute -> (o,h,l,c)
    with gzip.open(f, "rt") as g:
        for r in csv.DictReader(g):
            t = datetime.fromisoformat(r["time"]).replace(tzinfo=None)
            bars[r["ticker"]][t] = tuple(float(r[k]) for k in ("open", "high", "low", "close"))
    spot = next(k for k, v in info.items() if v["kind"] == "SPOT")
    exps = sorted({v["expiry"] for v in info.values() if v["kind"] in ("CE", "PE") and v["expiry"] >= day})
    near = exps[0]
    fut = min((k for k, v in info.items() if v["kind"] == "FUT" and v["expiry"] >= day), key=lambda k: info[k]["expiry"])
    chain = {(v["kind"], float(v["strike"])): k for k, v in info.items() if v["kind"] in ("CE", "PE") and v["expiry"] == near}
    return bars, spot, fut, chain


def run(day_data, sigs, other, stop):
    bars, spot, fut, chain = day_data
    pct, cap, vk, hold = stop
    fb = bars[fut]
    mins = sorted(fb)
    sq = [(fb[mins[i]][3] - fb[mins[i - 1]][3]) ** 2 for i in range(1, len(mins))]
    trades, day_net, cool, halted, i = [], 0.0, None, False, 0
    sig_list = sigs
    while i < len(sig_list):
        t, d = sig_list[i]; i += 1
        mod = t.hour * 60 + t.minute
        if halted or len(trades) >= MAX_TRADES or mod < 9 * 60 + 16 or mod >= 15 * 60: continue
        if cool and t < cool: continue
        m0 = t.replace(second=0)
        sp = bars[spot].get(m0 - timedelta(minutes=1)) or bars[spot].get(m0)
        if not sp: continue
        kind = "PE" if d > 0 else "CE"
        want = sp[3] - STEP if d > 0 else sp[3] + STEP
        k = min((k for k in chain if k[0] == kind), key=lambda k: abs(k[1] - want), default=None)
        if k is None: continue
        ob = bars[chain[k]]
        em = m0 + timedelta(minutes=1)
        if em not in ob: continue
        entry = ob[em][0] - SPREAD / 2
        if entry <= 0: continue
        qty = LOT
        rt_cost = leg_cost(entry, qty, True) + leg_cost(entry, qty, False)
        if TARGET * entry - rt_cost / qty - SPREAD - SAFETY <= 0: continue  # the option cost gate
        f0 = fb.get(m0, (0, 0, 0, 0))[3]
        n_min = sum(1 for x in mins if x < em) - 1
        sigma5 = math.sqrt(sum(sq[:max(n_min, 0)]) / n_min * 5) if n_min >= 10 else None
        start, m, exitp, why = em, em, None, ""
        while exitp is None:
            if m not in ob:
                m += timedelta(minutes=1)
                if m.hour * 60 + m.minute > 15 * 60 + 30: break
                continue
            o, h, l, c = ob[m]
            # continuation: a same-way signal of this model on this strike restarts the time stop
            cont = False
            while i < len(sig_list) and sig_list[i][0] < m + timedelta(minutes=1):
                ts, ds = sig_list[i]
                if ds == d:
                    s2 = bars[spot].get(ts.replace(second=0) - timedelta(minutes=1))
                    if s2:
                        w2 = s2[3] - STEP if d > 0 else s2[3] + STEP
                        k2 = min((x for x in chain if x[0] == kind), key=lambda x: abs(x[1] - w2))
                        if k2 == k: start, cont = ts.replace(second=0), True
                i += 1
            hi, lo = h + SPREAD / 2, l + SPREAD / 2
            stop_px = min(entry * (1 + pct), entry + (cap - rt_cost) / qty if cap < 1e11 else 1e18)
            if hi >= stop_px:
                exitp, why = max(stop_px, o + SPREAD / 2), "stop"
                break
            if vk and sigma5:
                fbar = fb.get(m)
                if fbar and ((fbar[2] - f0) * (1 if d > 0 else -1) <= -vk * sigma5 or (fbar[1] - f0) * (1 if d > 0 else -1) <= -vk * sigma5):
                    exitp, why = c + SPREAD / 2, "vol stop"; break
            if lo <= entry * (1 - TARGET) and not cont:
                exitp, why = entry * (1 - TARGET), "target"; break
            if other and any(m <= x[0] < m + timedelta(minutes=1) for x in other):
                exitp, why = c + SPREAD / 2, "reversal"; break
            if (m + timedelta(minutes=1) - start) >= timedelta(minutes=hold) or m.hour * 60 + m.minute >= 15 * 60 + 19:
                exitp, why = c + SPREAD / 2, "time"; break
            m += timedelta(minutes=1)
        if exitp is None: continue
        net = (entry - exitp) * qty - leg_cost(entry, qty, True) - leg_cost(exitp, qty, False)
        trades.append((net, (m - em).total_seconds() + 60, why))
        day_net += net
        while i < len(sig_list) and sig_list[i][0] < m + timedelta(minutes=1): i += 1
        if net < 0: cool = m + timedelta(minutes=1, seconds=COOLDOWN_S)
        if -day_net >= DAY_LIMIT: halted = True
    return trades


def main():
    data, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    sig = load_signals(data)
    days = sorted({d for d, _ in sig})
    cache = {d: load_day(data, d) for d in days}
    days = [d for d in days if cache[d]]
    why_count = defaultdict(lambda: defaultdict(int))
    for T in "ABCD":
        opp = {"A": "B", "B": "A"}.get(T)
        with open(out / f"obistop_banknifty_{T}.csv", "w") as f, open(out / f"obistop_banknifty_{T}_trades.csv", "w") as g:
            f.write("day,setting,params,trips,gross,net,is_default\n")
            g.write("day,setting,net,hold_s\n")
            for d in days:
                other = sig.get((d, opp), []) if opp else []
                other = [(t, -dd) for t, dd in other]
                for s, st in enumerate(STOPS):
                    tr = run(cache[d], sig.get((d, T), []), other, st)
                    f.write(f'{d},{s},"stop={s}",{len(tr)},0,{sum(x[0] for x in tr):.2f},{int(s == 0)}\n')
                    for x in tr:
                        g.write(f"{d},{s},{x[0]:.2f},{x[1]:.0f}\n")
                        why_count[s][x[2]] += 1
    print("days:", ", ".join(days))
    for s in range(len(STOPS)):
        print(f"S{s} exits:", dict(why_count[s]))


if __name__ == "__main__":
    main()
