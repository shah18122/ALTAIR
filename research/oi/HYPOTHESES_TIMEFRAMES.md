# Option selling across holding periods, with and without OI: pre-registration

Written 2026-12-19, committed and pushed BEFORE `study_timeframes.py` is run. Asked by Smit on
2026-12-19: "I mainly want option trading. How about we take multiple timeframes and see what is
profitable", then "show me both without expense and just trades". So every result is reported gross
(no costs) and net, with every trade. Pass or fail is judged on net.

Sell only: no option is ever bought to open (standing rule). No stop, no hedge.

## Data
- NSE daily F&O files (allowed "if needed" since 2026-12-10; FYERS has no expired options), NIFTY and
  BANKNIFTY index options and futures, 2019-01-01 .. 2026-12-18, the git-ignored cache of
  `fetch_nse.py`. Daily only: open, close, settle, contracts. No bid/ask, no intraday path.
- OI readings per evening t: `results/signals_daily.csv.gz` (P1-P5, F1, O1-O4, T1, T2, C1 and the
  futures build class) and `results/flows_daily.csv.gz` (abnormal flags A0-A6), as already published
  by the OI studies (HYPOTHESES.md, HYPOTHESES_FLOWS.md). Evenings 2019-02-01 .. 2026-12-16.

## The trade
- **Decided on the evening of t** (NSE publishes the OI files after the close, so nothing is traded at
  the close of t). **Entered at the open of t+1**, the next session.
- **Contract**: NIFTY weekly (nearest option expiry E > t); BANKNIFTY monthly (nearest index-future
  expiry E > t). Smit's standing rule: NIFTY weekly, BANKNIFTY monthly.
- **Strikes, fixed at the close of t**: ATM = the strike with the smallest |C - P| among strikes where
  both traded (as research/s1_straddle). F = K + C - P. Strangle = the traded strikes nearest
  F x exp(+/- s x sqrt(T)), s = the ATM straddle's Black-76 implied vol, T = sessions from t to E / 252
  (about one standard deviation to expiry).
- **Entry price**: the leg's open at t+1 (a leg with no trade at t+1 means no trade that day, listed).
- **Holds** (the "timeframes"), counting the entry session as session 1:
  - `1` intraday: open t+1 -> close t+1
  - `2`, `3`, `5`: open t+1 -> close of session 2, 3 or 5
  - `E`: open t+1 -> expiry
  If the expiry comes first, the position settles there. Close = the close if the leg traded, else the
  settle price. At expiry = intrinsic value at the final settlement price (as research/s1_straddle).
- **One position at a time per rule**: a rule enters again only on a session after its last exit.
- Lots: NIFTY 65, BANKNIFTY 30 (today's) in every year.

## Rules (29 for each index and hold; 290 trials)
- **straddle** (ATM call + put) and **strangle** (1-sd call + put), each under 7 conditions:
  always; skip abnormal (A0); only abnormal (A0); only after a futures long build-up, short build-up,
  short covering, long unwinding.
- **put** (ATM put) and **call** (ATM call): always.
- **signal leg**: sell the ATM put when the signal points up, the ATM call when it points down, nothing
  when it is flat, for each of the 13 OI signals.

## Costs (research/s1_straddle rates, 2026, per unit, per leg)
Slippage 0.25% of the price, at least 0.10 point, each side traded; STT 0.15% of the sell premium;
exchange 0.03503% each side; SEBI Rs 10/crore; stamp 0.003% on buys; brokerage Rs 20 an order;
GST 18% on brokerage, exchange and SEBI. A leg that settles at expiry has no exit charges. Stress:
2x slippage, reported.

## Tests
- Per trade: gross and net in rupees for one lot; the return r = net points / F.
- A daily series per rule, with each trade booked on its exit day and 0 on other days.
- **Dev** = evenings 2019-02-01 .. 2022-12-31. **Holdout** = evenings 2023-01-01 on, run once.
- **Profitable (PASS)** only if, net of costs:
  1. mean r > 0 in dev and in holdout;
  2. holdout Newey-West t gives a one-sided p, and that p is below 0.05 after Holm over all 290 trials;
  3. Deflated Sharpe >= 0.95 over the 290 trials (full period);
  4. PBO (CSCV, 16 blocks, all 290 series) < 0.5.
- **OI adds value** (report): for a conditional straddle or strangle, its holdout mean net per trade
  minus the "always" rule's (same structure and hold); for a signal leg, minus the mean of put-always
  and call-always. Welch t, Holm over those 260 comparisons.
- Also reported for every trial: gross, costs, net, by period, win rate, trades, worst trade, max
  drawdown, and every trade (day, legs, entry, exit, gross, costs, net, the reason).

## Clarifications (2026-12-19, pushed before the first run)
- The "OI adds value" count is 250, not 260: per index and hold, 12 conditional straddle/strangle
  rules + 13 signal legs = 25, x 2 indices x 5 holds.
- Newey-West t uses 5 lags for every trial (research/quant/common.py default). Positions never
  overlap within a rule, so the daily series needs no longer window for the longer holds.

## Variant B: strikes at the open (added 2026-12-19 after the first run; exploratory)
The first run (above, "A") fixes the strikes at the close of t. After an overnight gap that position starts
off-centre, so a straddle becomes a bet against the gap. The OI study (HYPOTHESES.md, legs_daily.csv.gz) and
research/s1_straddle pick the strike when they sell. Variant B changes only that:
- ATM = the listed strike nearest the index open of t+1 (FYERS open, as legs_daily.csv.gz);
- strangle = the listed strikes nearest open x exp(+/- s x sqrt(T)), with the evening's s and T.
Same contracts, entry, holds, conditions, costs and tests, as its own 290 trials (its own Holm, Deflated
Sharpe, PBO and 250 OI comparisons). It was added after seeing run A, so a pass in B is a lead for a paper
trial, not proof.

## What would not count
Picking the best hold or condition after seeing the results, or dropping years. The full table is
published whatever it shows.
