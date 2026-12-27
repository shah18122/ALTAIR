#!/usr/bin/env python3
"""research/costs/fills.py -- what an option fill really costs, measured from the recorded book.

No orders are placed. Every number comes from data ALTAIR already records:

    altair-data/chain_iv/<yyyy>/<day>.csv.gz   mid of every recorded option, each minute (end of minute)
    altair-data/depth/<yyyy>/<day>.csv.gz      quoted spread of every recorded option, minute average
    altair-data/vol/<yyyy>/<day>.csv.gz        forward, ATM IV, days to expiry, each minute
    altair-data/paper/2026/<day>_fills.csv     the paper engine's fills
    research/oi/cache/fo/<yyyy>/<day>.csv.gz   NSE end-of-day F&O file (fetch_nse.py), what the
                                               2019-26 backtests trade at (open and close prints)

Questions (one per output table):
  A  quoted half-spread of the ATM straddle and 1-sd strangle legs, by minute of the day
  B  the same-day lead (sell at the open, buy back at the close): NSE open/close prints the
     backtest uses vs the bid we could hit at 09:16 and the ask we must lift at 15:29
  C  the paper engine's own fills vs the mid at that minute (is paper charged the spread?)
  D  per index/structure/days-to-expiry: the measured costs (results/measured_costs.csv)
  E  the 2019-26 same-day leads re-scored with the measured slippage
  F  first print vs 09:16 / 09:20 on FYERS 1-minute history (trade prints only)

    python3 research/costs/fills.py --data ../altair-data
"""
from __future__ import annotations

import argparse
import glob
import math
import os
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
NSE = Path(os.environ.get("ALTAIR_OI_CACHE", HERE.parent / "oi" / "cache")) / "fo"
LOT = {"NIFTY": 65, "BANKNIFTY": 30}
STEP = {"NIFTY": 50, "BANKNIFTY": 100}

# Statutory + FYERS, 2026 (checked 2026-12-27): STT 0.15% of sell premium (from 2026-04-01),
# NSE options txn 0.03503% of premium a side, SEBI Rs 10/crore, stamp 0.003% on buys,
# FYERS Rs 20 an executed order, GST 18% on brokerage + txn + SEBI.
STT, EXCH, SEBI, STAMP, BROK, GST = 0.0015, 0.0003503, 1e-6, 0.00003, 20.0, 0.18


def statutory(sell_px: float, buy_px: float | None, lot: int) -> float:
    """Rupees for one lot of one leg: sold at sell_px, bought back at buy_px (None = settles)."""
    s = sell_px * lot
    b = 0.0 if buy_px is None else buy_px * lot
    orders = 1 if buy_px is None else 2
    txn, sebi, brok = EXCH * (s + b), SEBI * (s + b), BROK * orders
    return STT * s + STAMP * b + txn + sebi + brok + GST * (brok + txn + sebi)


def model_slip(px: float, mult: float = 1.0) -> float:
    """Backtest slippage a side per unit (research/oi/timeframes.py, research/s1_straddle)."""
    return max(0.0025 * px, 0.10) * mult


# ---------------------------------------------------------------- recorded book
def day_book(data: Path, day: str) -> pd.DataFrame | None:
    y = day[:4]
    fc, fd, fv = (data / k / y / f"{day}.csv.gz" for k in ("chain_iv", "depth", "vol"))
    if not (fc.is_file() and fd.is_file() and fv.is_file()):
        return None
    c = pd.read_csv(fc, usecols=["time", "fyers", "underlying", "expiry", "strike", "right",
                                 "price", "price_from"])
    c = c[c.price_from == "mid"]
    d = pd.read_csv(fd, usecols=["time_end", "fyers", "books", "spread_bps_sum"])
    d = d[d.books > 0].rename(columns={"time_end": "time"})
    d["spread_bps"] = d.spread_bps_sum / d.books
    v = pd.read_csv(fv, usecols=["time", "underlying", "expiry", "forward", "atm_iv", "days_to_expiry"])
    m = c.merge(d[["time", "fyers", "spread_bps", "books"]], on=["time", "fyers"])
    m = m.merge(v, on=["time", "underlying", "expiry"])
    if m.empty:
        return None
    m["hm"] = m.time.str[11:16]
    m = m[(m.hm >= "09:16") & (m.hm <= "15:30")]
    m["day"] = day
    # nearest listed expiry of each index that day
    near = m.groupby("underlying").expiry.min()
    m = m[m.expiry == m.underlying.map(near)]
    m["half"] = m.spread_bps / 2e4 * m.price               # rupees a unit
    m["bid"] = m.price - m.half
    m["ask"] = m.price + m.half
    return m


def dte(day: str, expiry: str) -> int:
    """Sessions to expiry (weekdays; NSE holidays ignored)."""
    return int(np.busday_count(np.datetime64(day[:10], "D"), np.datetime64(str(expiry)[:10], "D")))


def bucket(d: int) -> str:
    return "0-1" if d <= 1 else "2+"


def pick(g: pd.DataFrame, k: float, right: str) -> pd.Series | None:
    h = g[(g.strike == k) & (g.right == right)]
    return None if h.empty else h.iloc[0]


def legs_at(g: pd.DataFrame, und: str) -> dict:
    """ATM straddle and 1-sd strangle legs in one minute g of one index."""
    F, iv, dte = g.forward.iloc[0], g.atm_iv.iloc[0], g.days_to_expiry.iloc[0]
    st = STEP[und]
    k0 = round(F / st) * st
    out = {"F": F, "K": k0, "ac": pick(g, k0, "CE"), "ap": pick(g, k0, "PE")}
    if np.isfinite(iv) and dte > 0:
        sd = iv * math.sqrt(max(dte, 1.0) / 365.0)
        kc, kp = round(F * math.exp(sd) / st) * st, round(F * math.exp(-sd) / st) * st
        out.update(kc=kc, kp=kp, oc=pick(g, kc, "CE"), op=pick(g, kp, "PE"))
    return out


# ---------------------------------------------------------------- A: spread by minute
def table_a(books: list[pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for m in books:
        for (und, t), g in m.groupby(["underlying", "time"]):
            L = legs_at(g, und)
            for name, legs in (("straddle", ("ac", "ap")), ("strangle", ("oc", "op"))):
                r = [L.get(x) for x in legs]
                if any(x is None for x in r):
                    continue
                mid = sum(x.price for x in r)
                half = sum(x.half for x in r)
                rows.append({"day": g.day.iloc[0], "hm": g.hm.iloc[0], "index": und, "structure": name,
                             "expiry": g.expiry.iloc[0],
                             "mid": mid, "half": half, "half_pct": 100 * half / mid})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- B: NSE prints vs book
def nse_day(day: str) -> pd.DataFrame | None:
    f = NSE / day[:4] / f"{day}.csv.gz"
    if not f.is_file():
        return None
    n = pd.read_csv(f)
    n = n[n.instrument == "OPTIDX"]
    n["expiry"] = n.expiry.astype(str)
    return n


def table_b(books: list[pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for m in books:
        day = m.day.iloc[0]
        n = nse_day(day)
        if n is None:
            continue
        for und in LOT:
            g0 = m[(m.underlying == und) & (m.hm == "09:16")]
            if g0.empty:
                continue
            L = legs_at(g0, und)
            last = m[(m.underlying == und) & (m.hm <= "15:30")].hm.max()
            gx = m[(m.underlying == und) & (m.hm == last)]
            for leg in ("ac", "ap", "oc", "op"):
                e = L.get(leg)
                if e is None:
                    continue
                x = pick(gx, e.strike, e.right)
                nn = n[(n.symbol == und) & (n.expiry == e.expiry) & (n.strike == e.strike) & (n.right == e.right)]
                if x is None or nn.empty:
                    continue
                nn = nn.iloc[0]
                rows.append({"day": day, "index": und, "leg": leg, "strike": e.strike, "right": e.right,
                             "expiry": e.expiry, "dte": dte(day, e.expiry),
                             "exit_hm": last, "nse_open": nn.open, "bid_0916": e.bid, "mid_0916": e.price,
                             "ask_0916": e.ask, "nse_close": nn.close, "bid_exit": x.bid, "mid_exit": x.price,
                             "ask_exit": x.ask,
                             # rupees a unit lost against the backtest's prints (+ = worse than backtest)
                             "entry_vs_open": nn.open - e.bid, "exit_vs_close": x.ask - nn.close,
                             "half_entry": e.half, "half_exit": x.half})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- C: paper fills vs mid
def table_c(data: Path) -> pd.DataFrame:
    rows = []
    for f in sorted(glob.glob(str(data / "paper" / "2026" / "*_fills.csv"))):
        day = Path(f).name[:10]
        p = pd.read_csv(f)
        p = p[p.symbol.str.contains(r"(?:CE|PE)$", regex=True)]
        if p.empty:
            continue
        fc = data / "chain_iv" / day[:4] / f"{day}.csv.gz"
        fd = data / "depth" / day[:4] / f"{day}.csv.gz"
        if not fc.is_file():
            continue
        c = pd.read_csv(fc, usecols=["time", "fyers", "price", "price_from"])
        c = c[c.price_from == "mid"]
        c["hm"] = c.time.str[11:16]
        c["sym"] = c.fyers.str.replace("NSE:", "", regex=False)
        mid = c.set_index(["sym", "hm"]).price
        sp = None
        if fd.is_file():
            d = pd.read_csv(fd, usecols=["time_end", "fyers", "books", "spread_bps_sum"])
            d = d[d.books > 0]
            d["hm"] = d.time_end.str[11:16]
            d["sym"] = d.fyers.str.replace("NSE:", "", regex=False)
            sp = (d.spread_bps_sum / d.books).groupby([d.sym, d.hm]).mean()
        for r in p.itertuples():
            t = pd.Timestamp(r.time)
            # the stamp at the END of the fill's minute (fills at :00 belong to the minute just ended)
            hm = (t.ceil("min") if t.second or t.microsecond else t).strftime("%H:%M")
            key = (r.symbol, hm)
            if key not in mid.index:
                continue
            mv = float(mid[key]) if np.ndim(mid[key]) == 0 else float(mid[key].iloc[0])
            sign = 1 if r.side == "sell" else -1
            rows.append({"day": day, "model": r.model, "symbol": r.symbol, "side": r.side, "qty": r.qty,
                         "price": r.price, "mid": mv, "edge_vs_mid": sign * (r.price - mv),
                         "half_quoted": (sp[key] / 2e4 * mv) if sp is not None and key in sp.index else np.nan,
                         "expenses": r.expenses})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- F: open drift on FYERS 1-minute history
def table_f(data: Path) -> pd.DataFrame:
    """ATM straddle first print (09:15 bar open, what the NSE open is) vs the 09:15 bar close (~09:16) and
    the 09:19 bar close (~09:20), every session 2026-08-03..12-22 of the contracts FYERS still listed on
    2026-12-22 (fyers_oi/chain: Dec-29 monthly, Dec-22 weekly late on). Trade prints only, no bid/ask."""
    rows = []
    for f in sorted(glob.glob(str(data / "fyers_oi" / "chain" / "*" / "*_1m.csv.gz"))):
        day = Path(f).parent.name
        und = Path(f).name.split("_")[0]
        if und not in LOT:
            continue
        b = pd.read_csv(f)
        b["hm"] = b.time.str[11:16]
        o = b[b.ticker.str.endswith(("CE", "PE"))].copy()
        if o.empty:
            continue
        o["right"] = o.ticker.str[-2:]
        o["strike"] = o.ticker.str.extract(r"(\d+)(?:CE|PE)$")[0].astype(float)
        o["exp"] = o.ticker.str.extract(r"NSE:[A-Z]+(\d\d[A-Z0-9]{3})")[0]
        for exp, g in o.groupby("exp"):
            w = g.pivot_table(index=["strike", "right"], columns="hm", values=["open", "close"], aggfunc="first")
            need = [("open", "09:15"), ("close", "09:15"), ("close", "09:19")]
            if any(c not in w.columns for c in need):
                continue
            w = w[need].dropna()
            w.columns = ["o915", "c915", "c919"]
            w = w.reset_index()
            ce = w[w.right == "CE"].set_index("strike")
            pe = w[w.right == "PE"].set_index("strike")
            k = ce.index.intersection(pe.index)
            if len(k) == 0:
                continue
            k0 = (ce.loc[k, "c915"] - pe.loc[k, "c915"]).abs().idxmin()
            s = ce.loc[k0] + pe.loc[k0]
            rows.append({"day": day, "index": und, "expiry": exp, "strike": k0, "open_print": s.o915,
                         "at_0916": s.c915, "at_0920": s.c919,
                         "drift_0916_pct": 100 * (s.o915 - s.c915) / s.o915,
                         "drift_0920_pct": 100 * (s.o915 - s.c919) / s.o915})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- D/E: per-lot costs and re-score
def measured(A: pd.DataFrame, B: pd.DataFrame) -> pd.DataFrame:
    """Per index, structure and days-to-expiry bucket (0-1, 2+, all): slippage a side in pct of premium.
    half_*  = quoted half-spread at 09:16 in, 15:21-15:30 out (as if the open print could be sold)
    open_gap / close_gap = sell at the 09:16 bid, buy back at the closing ask, against the NSE
              open/close prints the backtest trades at (median and mean over the recorded days)."""
    rows = []
    A = A.copy()
    A["bucket"] = [bucket(dte(d, e)) for d, e in zip(A.day, A.expiry)]
    B = B.copy()
    B["bucket"] = B.dte.map(bucket)
    for (und, st), a0 in A.groupby(["index", "structure"]):
        legs = ("ac", "ap") if st == "straddle" else ("oc", "op")
        b0 = B[(B["index"] == und) & B.leg.isin(legs)].groupby("day").filter(lambda g: len(g) == 2)
        b0 = b0.groupby("day").agg(nse_open=("nse_open", "sum"), bid_0916=("bid_0916", "sum"),
                                   nse_close=("nse_close", "sum"), ask_exit=("ask_exit", "sum"),
                                   bucket=("bucket", "first"))
        for bk in ("all", "0-1", "2+"):
            a = a0 if bk == "all" else a0[a0.bucket == bk]
            b = b0 if bk == "all" else b0[b0.bucket == bk]
            if a.empty:
                continue
            r = {"index": und, "structure": st, "dte": bk, "days_spread": a.day.nunique(), "days_nse": len(b),
                 "half_in_pct": a[a.hm == "09:16"].half_pct.median(),
                 "half_out_pct": a[a.hm >= "15:21"].half_pct.median(),
                 "half_mid_pct": a[(a.hm >= "10:00") & (a.hm < "15:00")].half_pct.median(),
                 "half_in_rs_lot": a[a.hm == "09:16"].half.median() * LOT[und],
                 "half_out_rs_lot": a[a.hm >= "15:21"].half.median() * LOT[und]}
            if len(b) >= 3:
                gin = 100 * (b.nse_open - b.bid_0916) / b.nse_open
                gout = 100 * (b.ask_exit - b.nse_close) / b.nse_close
                r.update(open_gap_med=gin.median(), open_gap_mean=gin.mean(),
                         open_gap_se=gin.std() / math.sqrt(len(gin)), open_gap_pos=(gin > 0).mean(),
                         close_gap_med=gout.median(), close_gap_mean=gout.mean(),
                         bt_gross_rs_lot=(b.nse_open - b.nse_close).mean() * LOT[und],
                         real_gross_rs_lot=(b.bid_0916 - b.ask_exit).mean() * LOT[und])
            rows.append(r)
    return pd.DataFrame(rows)


def rescore(M: pd.DataFrame, trades: Path) -> pd.DataFrame | None:
    """Re-score the 2019-26 same-day open->close leads (research/oi timeframes, strikes at the open,
    hold 1, always) with the measured slippage instead of the 0.25% model."""
    if not trades.is_file():
        return None
    t = pd.read_csv(trades, low_memory=False)
    t = t[(t.strikes == "open") & (t.hold.astype(str) == "1") & t.rule.isin(["straddle always", "strangle always"])].copy()
    num = lambda s: [float(x) for x in str(s).split(" + ")]  # noqa: E731
    t["e"] = t.entry.map(lambda s: sum(num(s)))
    t["x"] = t.exit.map(lambda s: sum(num(s)))
    t["lot"] = (t.gross / (t.e - t.x)).where((t.e - t.x).abs() > 1).round()
    t["lot"] = t.lot.fillna(t.groupby(["index", t.evening.str[:7]]).lot.transform("median"))
    t["lot"] = t.groupby("index").lot.transform(lambda s: s.ffill().bfill())
    t["structure"] = t.rule.str.split().str[0]
    t["stat"] = [sum(statutory(a, b, int(l)) for a, b in zip(num(e), num(x)))
                 for e, x, l in zip(t.entry, t.exit, t.lot)]
    t["exp"] = t.legs.str.extract(r"(\d{4}-\d\d-\d\d)")[0]
    t["bucket"] = [bucket(dte(d, e)) for d, e in zip(t.entry_day, t.exp)]
    rows = []
    for (und, st), g in t.groupby(["index", "structure"]):
        mm = M[(M["index"] == und) & (M.structure == st)].set_index("dte")

        def par(col: str) -> np.ndarray | None:
            if "all" not in mm.index or not np.isfinite(mm.loc["all"].get(col, np.nan)):
                return None
            v = [mm.loc[b, col] if b in mm.index and np.isfinite(mm.loc[b].get(col, np.nan)) else mm.loc["all", col]
                 for b in g.bucket]
            return np.asarray(v, float)

        sc = {"backtest (0.25% a side)": g.net.values, "backtest, 2x slip": g.net_2x_slip.values}
        hin, hout = par("half_in_pct"), par("half_out_pct")
        if hin is not None and hout is not None:
            sc["quoted spread only"] = (g.gross - g.stat - g.lot * (g.e * hin + g.x * hout) / 100).values
            for k in ("med", "mean"):
                gi, go = par(f"open_gap_{k}"), par(f"close_gap_{k}")
                if gi is not None and go is not None:
                    # a gap below the quoted half-spread (09:16 richer than the open print) is noise in
                    # so few days: never credit it
                    sc[f"real: 09:16 bid, close ask ({k})"] = (g.gross - g.stat - g.lot * (
                        g.e * np.maximum(gi, hin) + g.x * np.maximum(go, hout)) / 100).values
        two = (g.bucket == "2+").values
        for name, v in list(sc.items()):
            sc[name + ", 2+ DTE only"] = np.where(two, v, 0.0)
        late = (g.entry_day >= "2023-01-01").values
        for name, v in sc.items():
            v = np.asarray(v, float)
            on = two if name.endswith("2+ DTE only") else np.ones(len(v), bool)
            w = v[on]
            rows.append({"index": und, "structure": st, "scenario": name, "trades": int(on.sum()),
                         "gross_lakh": g.gross.values[on].sum() / 1e5, "net_lakh": w.sum() / 1e5,
                         "net_2023_lakh": v[late & on].sum() / 1e5, "per_trade": w.mean(),
                         "t": w.mean() / (w.std(ddof=1) / math.sqrt(len(w))), "win": (w > 0).mean()})
    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(HERE.parents[2] / "altair-data"))
    ap.add_argument("--trades", default="/mnt/project-files/oi-sim/timeframes_trades.csv.gz",
                    help="every trade of research/oi/study_timeframes.py (altair-data research/oi)")
    a = ap.parse_args()
    data = Path(a.data)
    OUT.mkdir(exist_ok=True)
    days = sorted(Path(f).name[:10] for f in glob.glob(str(data / "depth" / "2026" / "*.csv.gz")))
    books = [b for b in (day_book(data, d) for d in days) if b is not None]
    print(f"{len(books)} recorded days with book + mid: {books[0].day.iloc[0]} .. {books[-1].day.iloc[0]}")
    A = table_a(books)
    A.to_csv(OUT / "spread_by_minute.csv.gz", index=False)
    B = table_b(books)
    B.to_csv(OUT / "nse_prints_vs_book.csv", index=False)
    C = table_c(data)
    C.to_csv(OUT / "paper_fills_vs_mid.csv.gz", index=False)
    F = table_f(data)
    F.to_csv(OUT / "open_drift_fyers_1m.csv", index=False)
    M = measured(A, B)
    M.to_csv(OUT / "measured_costs.csv", index=False)
    R = rescore(M, Path(a.trades))
    if R is not None:
        R.to_csv(OUT / "leads_rescored.csv", index=False)
    pd.set_option("display.width", 200)
    print(M.round(3).to_string())
    if R is not None:
        print(R.round(3).to_string())


if __name__ == "__main__":
    main()
