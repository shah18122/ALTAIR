# S1 short straddle (sell when IV >= RV forecast) on NSE daily F&O 2019-2026: results

Run 2026-12-19 by `study.py`, once, after HYPOTHESES.md was committed and pushed (00d773d).
Data: 1,980 sessions, 2019-01-01 .. 2026-12-18. Forecasts need 250 sessions, so trading starts
2020-01; dev = 2020-2022, holdout = 2023-01 .. 2026-12-18. Rupees are per lot (NIFTY 65,
BANKNIFTY 30) at 2026 charges, sell only, no stop, no hedge.

## Verdict: no rule passes. S1 stays paper-only.

| Primary rule (G1 = HAR gate) | Holdout trades | Holdout net Rs/lot | NW t | Beats always-sell? | Placebo pct | DSR | Fails on |
|---|---|---|---|---|---|---|---|
| NIFTY weekly, overnight (A) | 324 | +1,38,052 | 0.92 | no (t 0.15) | 86% | 0.31 | t, placebo, DSR |
| **NIFTY weekly, to expiry (B)** | 55 | **+3,51,435** | **2.31** (Holm p 0.04) | barely (t 0.91) | **99.9%** | 0.51 | **DSR only** (+ weak vs always-sell) |
| BANKNIFTY monthly, overnight (A) | 272 | -1,72,674 | -1.18 | no | 9% | 0.08 | everything |
| BANKNIFTY monthly, to expiry (B) | 9 | -1,07,527 | -0.54 | no | 34% | 0.21 | everything |

PBO over all 18 trials: 0.47 (just under the 0.5 limit, i.e. picking the best trial in-sample
is close to a coin flip out of sample).

- **The one lead: NIFTY weekly, sell the ATM straddle at the close of the first session of each
  weekly cycle when IV >= HAR RV, hold to expiry.** Holdout: 55 trades, 76% win, +Rs 3.5 lakh/lot,
  positive in each third, survives 2x slippage (+3.48 L). It fails the pre-registered DSR test
  (0.51 vs 0.95 needed) and the delay test drops it to +1.12 L, so it is not proven. Worst trade
  -Rs 50k/lot; holdout max drawdown Rs 99k/lot.
- Always selling NIFTY weekly to expiry also made money (+2.04 L holdout, t 1.04): the gate adds
  about +1.5 L but not significantly. The edge, if any, is mostly the plain weekly variance premium.
- **BANKNIFTY monthly loses** in the holdout in every gate and hold. 2026 alone: -3.97 L/lot always
  selling to expiry (March 2026 -18% fall, November +15% rally). The gate cut the loss but stayed negative.
- Costs are not the problem for hold-to-expiry (Rs 8.7k of Rs 3.6 L gross for NIFTY B) but eat a third
  of the overnight gross (NIFTY A: Rs 73k of Rs 2.1 L).
- GARCH gate (G2) is never better than HAR on the primaries; intraday open-to-close (C) is noisy.

## Year by year, net Rs/lot (G0 always / G1 HAR / G2 GARCH)

| Year | NIFTY wk to expiry | NIFTY wk overnight | BNF mo overnight | BNF mo to expiry |
|---|---|---|---|---|
| 2020 | 1.6k / 37.5k / -39.1k | -52.3k / -37.0k / -27.4k | -131.8k / -48.6k / -41.5k | -56.4k / 107.6k / 14.7k |
| 2021 | -7.9k / -31.2k / -9.3k | 24.7k / 23.6k / 33.9k | 8.1k / 94.8k / -8.0k | 78.4k / 6.0k / -22.5k |
| 2022 | 65.6k / 20.8k / 32.2k | 17.1k / 89.2k / -0.7k | -19.6k / 53.6k / 2.0k | 51.8k / - / -8.2k |
| 2023 | -17.2k / 22.6k / 5.7k | 46.6k / 7.7k / -5.5k | -10.9k / 5.0k / 12.8k | -51.1k / - / - |
| 2024 | 91.1k / 155.7k / 18.5k | -21.0k / 2.7k / -9.0k | -15.1k / -53.1k / -35.5k | 92.3k / 12.2k / 91.6k |
| 2025 | 111.9k / 64.2k / 38.7k | 111.9k / 95.2k / 96.8k | 79.4k / 70.1k / 87.6k | 66.1k / 42.8k / 62.1k |
| 2026 | 18.1k / 108.9k / 40.1k | -32.3k / 32.4k / 86.5k | -248.4k / -194.6k / -118.5k | -396.8k / -162.6k / -135.5k |

## Clarification made while coding (before the holdout was read)
On the expiry day the file's option "settle" column is 0 (old format) or the index level (new
format), not an option price. So "closed at settle" was implemented as intrinsic value at the final
settlement price: the expiring future's settle when a future expires that day, else the new-format
settle, else put-call parity on near-money closes. Newey-West lags: 5 for A/C, 22 for B.

## What would change the verdict
Only more data on NIFTY weekly hold-to-expiry. Suggested next step (not done, needs Smit's go):
run it as an ungated + gated paper shadow on the live engine and re-judge after 60 more weekly cycles.

## Files
- `results/trials.csv` every trial with every test; `results/by_year.csv`.
- `results/trades_<SYM>_<A|B|C>.csv.gz`: every session/cycle with strike, F, C, P, IV, HAR and GARCH
  forecasts, the decision with its reason ("IV 14.2% >= HAR 11.8% -> SELL"), exit prices, gross, costs, net.
