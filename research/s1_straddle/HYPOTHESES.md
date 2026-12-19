# S1 short straddle, IV >= RV, on NSE daily F&O files 2019-2026: pre-registration

Written 2026-12-19, committed BEFORE `study.py` is run on the holdout. Approved by Smit 2026-12-19
(profitability review 2026-12-17, plan item 1). NSE end-of-day F&O files are allowed "if needed"
since 2026-12-10 (docs/DATA_POLICY.md); they are needed here because FYERS serves no expired options.
Sell only: no option is ever bought to open. No stop, no hedge (the rule as it runs on paper).

## Data
- NSE F&O daily file, NIFTY + BANKNIFTY index futures and options, 2019-01-01 .. 2026-12-18
  (fetched by `research/oi/fetch_nse.py` into a git-ignored cache; same parser as ops/linux).
- Daily only: open, high, low, close, settle, contracts. No bid/ask, no intraday.

## Contracts
- **NIFTY weekly**: the nearest option expiry E with E > t (on an expiry day the next one).
- **BANKNIFTY monthly**: the nearest index-future expiry E with E > t (futures are monthly only).
- **ATM strike** on day t: among strikes where both CE and PE traded (contracts > 0), the one with the
  smallest |C - P| at the close. Forward F = K + C - P (put-call parity, r = 0).
- Price used: close; on the expiry day the settle price (the exchange's final value).

## Forecasts (all made from data up to the close of t, never later)
- **IV forecast** = today's ATM straddle implied vol (Black-76, F above, r = 0,
  T = sessions from t to E / 252, sessions counted from the files themselves). No-change is the
  forecast for IV because it is the price the trade sells at.
- **RV** per session from the near-month future of the same day: overnight ln(O/C_prev)^2 (same
  contract) + Garman-Klass of the session. Annualised x252.
- **G1 HAR (primary)**: direct HAR-RV for horizon h (mean RV over the next h sessions) on the daily,
  5-day and 22-day mean RV; OLS on the last 1000 sessions (at least 250), refit every 21 sessions.
  h = 1 for the overnight hold, h = sessions to expiry for hold-to-expiry.
- **G2 GARCH(1,1)** (robustness): Gaussian GARCH on close-to-close near-future log returns, last 1000
  sessions, refit every 21 sessions, h-step mean variance.
- **G0 always** (baseline): sell every day / every cycle.
- **Gate**: sell when IV forecast >= sqrt(RV forecast). No margin (Smit dropped the +2 margin 2025-10-25).

## Holds
- **A overnight (primary)**: sell at close t, buy back at close t+1 (settle if t+1 = E). One position at a time.
- **B to expiry (primary)**: one position per expiry, decided at the close of the first session of the
  cycle (the session after the previous expiry); held to E, closed at settle (no exit trade, no exit cost).
- **C intraday (secondary)**: sell at open t, buy back at close t; gate from the close of t-1 (IV of t-1,
  RV forecast for t). Option opens are first trades and can be stale: secondary only.

## Costs (2026 rates applied to every year, per unit, per leg)
- Slippage 0.25% of the leg price, at least 0.10 point, each side traded (entry; exit unless settled).
- STT 0.15% of sell premium; exchange 0.03503% of premium each side; SEBI Rs 10/crore; stamp 0.003% on
  buys; brokerage Rs 20 per order (per unit = 20 / lot); GST 18% on brokerage + exchange + SEBI.
- Lots: NIFTY 65, BANKNIFTY 30 (current) for every year; P&L is also reported in index points.
- Stress: 2x slippage.

## Trials and tests
- Trials: 2 symbols x 3 holds x 3 gates = 18. Primary hypotheses (4, Holm-corrected):
  G1 x {A, B} x {NIFTY weekly, BANKNIFTY monthly}.
- Return series for Sharpe/DSR/PBO: net points / F at entry, by session (0 when flat); B booked on its
  close day.
- **Dev 2019-01 .. 2022-12, holdout 2023-01 .. 2026-12** (run once). Forecasts are rolling in both,
  the rule has no tuned parameter.
- A primary rule PASSES only if, on the holdout and net of costs:
  1. mean > 0 with Newey-West t >= 2 (Holm over the 4);
  2. positive in each third of the holdout;
  3. beats G0 (same symbol and hold): mean of (gate - always) per session > 0;
  4. beats a placebo gate (random days, same open rate, 1000 draws) at the 95th percentile;
  5. DSR >= 0.95 over all 18 trials (full period) and PBO (CSCV, 16 blocks) < 0.5;
  6. still > 0 with 2x slippage.
- Also reported: win rate, worst trade, max drawdown, 5% CVaR, by year.
- Leak check: the code asserts every forecast uses only rows with day <= t; a delay test (every
  forecast one session older) is reported next to the main result.

## Per-trade reasoning
Every session or cycle is logged with the strike, F, C, P, IV, both RV forecasts, the decision and its
reason ("IV 14.2% >= HAR 11.8% -> SELL"), exit prices, gross, costs, net (results/trades_*.csv.gz).
