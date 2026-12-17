# Inferred participants and abnormality flags: pre-registration

Asked 2026-12-17 by Smit: "can we even see participants like intraday traders and hedged
position and etc, so we can find out abnormality and do something fruitful". Written and
committed **before the first run**; changes go in a dated section at the bottom.

NSE labels only Client, DII, FII and Pro, end of day. Intraday traders, hedgers and spread
or straddle traders are **inferred**, never observed. Every view below says so on screen.

## Data

As research/oi/HYPOTHESES.md, plus NSE participant-wise **trading volume**
(`fao_participant_vol_<DDMMYYYY>.csv`, contracts long/short per type, same layout as the OI
file). Dev 2019-02-01 .. 2022-12-31, holdout 2023-01-01 .. 2026-12-16.

## Inferred views (all known after day t's close)

- **Intraday share** (per type, index options and index futures): 1 - (|dLong| + |dShort|) /
  (traded long + traded short), contracts. Volume that did not change OI was closed the same
  day or passed between traders: a lower bound on intraday trading.
- **Churn**: traded contracts / open contracts, per type, index options.
- **Hedged share** (per type): futures net (long - short) against options net (calls long -
  short - puts long + short). When they have opposite signs, hedged = min(|fut|, |opt|) /
  |fut| (e.g. FII long futures + long puts); else 0. Contracts, all indices together.
- **Straddle-pair share** (per index, near expiry): sum over strikes of min(new CE OI, new PE
  OI) / sum of new OI on both sides (new = positive OI change). OI added on both sides of
  one strike together looks like straddles; vertical spreads are not inferred.
- **Fresh OI**: near-expiry total OI change / previous OI (same expiry), per index.

## Abnormality flags

z = (x_t - mean of x over t-60..t-1) / sd over the same days (at least 40 days). Flag when
|z| > 2.

| Id | x |
|---|---|
| A1 | Pro + Client index-option churn |
| A2 | Intraday share of index options, all types |
| A3 | FII index-futures net change (contracts) |
| A4 | FII hedged share |
| A5 | Fresh OI of the index's near expiry |
| A6 | Straddle-pair share of the index's near expiry |
| A0 | Any of A1-A6 flagged |

## Test: do flags help option selling?

Base trade: sell the near-expiry ATM straddle (both legs) at the NSE open of t+1, buy back at
the close of t+1, cost as HYPOTHESES.md Family S (the same legs as research/oi/study.py).
Per index, per flag, two rules:

- **skip**: sell every day except after a flagged day. Daily improvement over selling every
  day = -(straddle P&L) on days after a flag, 0 otherwise.
- **only**: sell only after a flagged day (abnormal day = rich premium). Daily P&L = straddle
  P&L after a flag, 0 otherwise; compared with zero.

7 flags x 2 rules x 2 indices = **28 trials**. Pass rule as HYPOTHESES.md: dev mean > 0,
holdout mean > 0, one-sided Newey-West (5 lags) t, Holm over 28 < 0.05, Deflated Sharpe
(N = 28) > 0.95; PBO by CSCV reported. A pass is a paper candidate only.
