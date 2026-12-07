# Pre-registered: statistical upgrade of the bank pairs model

Smit, 2026-12-04, items 32-35: add an Engle-Granger test, an Ornstein-Uhlenbeck fit, a Kalman
hedge ratio and a z-score entry rule to pair trading. Written and committed **before any run**.
Nothing below is tuned on the results; any later change is a new, labelled study.

## Data (FYERS only)

FYERS daily candles (split/bonus adjusted) of ICICIBANK, KOTAKBANK, AXISBANK, SBIN, INDUSINDBK,
2015-01-01 .. 2026-11-12, from `altair-data/research/flows/fyers_daily/<SYM>.csv`. Same 10 pairs
as the live model. A signal uses closes up to day i; the trade is at day i+1's open (the live
model trades 09:20 on yesterday's closes). Costs 10 bp round trip per unit of gross, as before.

Splits: **dev 2016-2022** (2015 is warm-up), **holdout 2023** (run once with dev), and
**post 2024-01 .. 2026-11** reported, not used for the decision. A trade belongs to the year it
is entered.

## Old rule O (live today, unchanged)

s = log(A/B); z = (s_i - mean of last 20) / sd; flat and |z| > 2: sell the rich leg, buy the
cheap one, 0.5 each; exit at the next open after a close with |z| < 0.5 or after 10 sessions.

## New rule N (fixed now)

Every day i, using closes up to i only:

1. **Kalman hedge ratio.** y = log A, x = log B, state (alpha, beta) a random walk.
   Observation noise Ve = 1e-3, state noise delta/(1-delta) * I with delta = 1e-4, started
   from OLS on the first 60 days of the pair with P = I. beta_i = filtered beta after day i.
2. **Engle-Granger gate.** OLS of y on x over the last 250 days, ADF with 1 lag on the residual
   (as `strategies/cointegration.hpp`): enter only if t < the MacKinnon **10 %** critical
   value (two series, constant).
3. **Ornstein-Uhlenbeck fit.** Spread over the last 60 days at today's hedge ratio,
   s_k = y_k - beta_i x_k. AR(1) s_{k+1} = a + b s_k + e: need 0 < b < 1 and half-life
   ln2 / -ln b between 1 and 20 days. mu = a / (1-b), sigma = sd(e) / sqrt(1 - b^2).
4. **z-score entry.** z = (s_i - mu) / sigma. Flat, gates pass and |z| > 2: enter, rupee
   weights 1/(1+beta) on A and beta/(1+beta) on B (gross 1), sell the rich side. beta <= 0: skip.
5. **Exit.** beta, mu, sigma frozen at entry; exit at the next open after a close with
   |z| < 0.5, or after 10 sessions (same exit as O so the test is about the statistics).

One trade per pair at a time, no re-entry on the exit morning.

## Decision (one bar, set now)

The paper model switches from O to N only if **all** hold:

1. Holdout 2023: N's mean net per trade >= O's, and N's monthly t (entry-month averages)
   >= O's.
2. Dev 2016-2022: N's mean net per trade >= O's.
3. N entering one day late keeps a positive dev mean (a leaked signal is refused by a check).

Otherwise O stays the paper model. Either way, the other rule is logged next to it every
morning (decisions.csv, column `rule`), so the forward test compares both.

Exploratory only, not part of the decision: O with each piece added alone (EG gate, Kalman
beta, OU z), and the 2024-26 period.
