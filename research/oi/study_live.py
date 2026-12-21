"""research/oi/study_live.py -- test the live direction forecast (research/oi/HYPOTHESES_LIVE.md).

Runs research/oi/live.py on every recorded FYERS session named in the pre-registration and scores
the forecast D = sign(F + W) made at 09:45, 10:15, ..., 14:45 against the index 30 minutes later.

    python3 research/oi/study_live.py --data /srv/altair-data      # bars/ and chain_iv/ inside

WRITES
    research/oi/results/live_forecasts_test.csv   every forecast: day, symbol, time, F, W, D, move
    research/oi/results/live_forecast_test.csv    hit rates, p values, Holm, the verdict
    research/oi/RESULTS_LIVE.md                   the same in words
"""
from __future__ import annotations

import argparse
import datetime as dt
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import live  # noqa: E402

DAYS = ["2026-11-04", "2026-11-05", "2026-11-06", "2026-11-09", "2026-11-11", "2026-11-12", "2026-11-13",
        "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14", "2026-12-15",
        "2026-12-16", "2026-12-17", "2026-12-18"]
RESULTS = HERE / "results"


def binom_p(hits: int, n: int) -> float:
    """One-sided P(X >= hits) for X ~ Binomial(n, 1/2)."""
    if n == 0:
        return math.nan
    return float(sum(math.comb(n, k) for k in range(hits, n + 1)) / 2 ** n)


def holm(ps: list[float]) -> list[float]:
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    out, run = [math.nan] * len(ps), 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - r) * ps[i]))
        out[i] = run
    return out


def forecasts(data: Path, days: list[str]) -> pd.DataFrame:
    rows = []
    for d in days:
        bf, cf = data / "bars" / f"{d}.csv.gz", data / "chain_iv" / f"{d}.csv.gz"
        if not bf.is_file():
            print(f"  {d}: no bars, skipped")
            continue
        day = dt.date.fromisoformat(d)
        m = live.load_minutes(pd.read_csv(bf, low_memory=False), pd.read_csv(cf, low_memory=False) if cf.is_file() else None, day)
        ld = live.LiveDay(day).run(m)
        for u in live.INDEX_OF:
            rows += live.day_forecasts(ld, u)
        print(f"  {d}: done")
    f = pd.DataFrame(rows)
    return f[["day", "symbol", "t", "F", "W", "D", "momentum", "spot", "spot_after", "move", "put_minus_call_oi"]]


def score(f: pd.DataFrame, rule: str, sym: str) -> dict:
    x = f[(f.symbol == sym) & f.move.notna() & (f.move != 0)]
    sig = pd.Series(1.0, index=x.index) if rule == "always up" else pd.to_numeric(x[rule], errors="coerce")
    x, sig = x[sig.notna() & (sig != 0)], sig[sig.notna() & (sig != 0)]
    hit = np.sign(x.move) == sig
    n, h = int(len(x)), int(hit.sum())
    nov, dec = hit[x.day < "2026-12-01"], hit[x.day >= "2026-12-01"]
    return {"symbol": sym, "rule": rule, "n": n, "hits": h, "hit_rate": h / n if n else math.nan, "p": binom_p(h, n),
            "nov_n": int(len(nov)), "nov_hit": float(nov.mean()) if len(nov) else math.nan,
            "dec_n": int(len(dec)), "dec_hit": float(dec.mean()) if len(dec) else math.nan,
            "days": int(x.day.nunique())}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=os.environ.get("ALTAIR_DATA_REPO", "/srv/altair-data"))
    a = ap.parse_args(argv)
    f = forecasts(Path(a.data), DAYS)
    RESULTS.mkdir(parents=True, exist_ok=True)
    f.to_csv(RESULTS / "live_forecasts_test.csv", index=False, float_format="%.6g")
    rows = [score(f, "D", s) for s in live.INDEX_OF]
    for r, hp in zip(rows, holm([r["p"] for r in rows])):
        r["holm_p"] = hp
        r["passes"] = bool(hp < 0.05 and r["nov_hit"] > 0.5 and r["dec_hit"] > 0.5)
    for rule in ("F", "W", "momentum", "always up"):
        for s in live.INDEX_OF:
            r = score(f, rule, s)
            r.update({"holm_p": math.nan, "passes": None})
            rows.append(r)
    t = pd.DataFrame(rows)
    t.to_csv(RESULTS / "live_forecast_test.csv", index=False, float_format="%.6g")
    write_md(t, f)
    print(t.to_string(index=False))
    return 0


def write_md(t: pd.DataFrame, f: pd.DataFrame) -> None:
    prim = t[t.rule == "D"]
    ok = bool(prim.passes.any())
    pct = lambda v: "-" if not np.isfinite(v) else f"{100 * v:.0f}%"  # noqa: E731
    lines = ["# Live OI direction forecast: result", "",
             "Pre-registration: research/oi/HYPOTHESES_LIVE.md (fixed before this run). Data: "
             f"{f.day.nunique()} recorded FYERS sessions ({f.day.min()} to {f.day.max()}), forecasts at 09:45, 10:15, ..., 14:45 "
             "for the next 30 minutes.", "",
             f"**Verdict: {'D passes for ' + ', '.join(prim[prim.passes].symbol) if ok else 'D does not pass: information only, not a signal.'}**",
             "", "| Index | Rule | Calls | Right | p (one-sided) | Holm p | Nov | Dec |", "|---|---|---|---|---|---|---|---|"]
    names = {"D": "D = sign(F + W)", "F": "F futures build-up", "W": "W put minus call OI", "momentum": "momentum (baseline)",
             "always up": "always up (baseline)"}
    for r in t.itertuples():
        hp = "-" if not np.isfinite(r.holm_p) else f"{r.holm_p:.3f}"
        lines.append(f"| {r.symbol} | {names[r.rule]} | {r.n} | {pct(r.hit_rate)} | {r.p:.3f} | {hp} | {pct(r.nov_hit)} | {pct(r.dec_hit)} |")
    lines += ["", "A coin is right 50% of the time. D passes only with Holm p < 0.05 and above 50% in November and in December.",
              "Every live forecast is also logged and scored (data/research/oi/live/forecasts.csv); the OI live tab shows both."]
    (HERE / "RESULTS_LIVE.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
