# OI positioning study: pre-registration

Asked 2026-12-17 by Smit: "OI and volume, monitor market participants and types of
participants, new positions built up and trapped people, so we know which direction
the market can move". Written and committed **before the first run**. Nothing here is
changed after a result is seen; any change goes in a dated section at the bottom and
applies only to new data.

Prior evidence this must respect: the 2026-11-11 signals study found futures OI
build-up had **zero** predictive value on Drive ticks (10 s - 5 min), and no daily
direction model in research/quant passed holdout. So the expected result is a fail.
Nothing here sends an order or joins paper trading.

## Data

- **Participant-wise OI** (NSE `fao_participant_oi_<DDMMYYYY>.csv`): contracts long and
  short by Client, DII, FII, Pro in index futures, index calls, index puts. All F&O
  indices together (NSE does not split NIFTY from BANKNIFTY). Published after ~18:00.
- **Per-strike daily OI and prices**: NSE F&O end-of-day file (index futures and options,
  NIFTY and BANKNIFTY), because FYERS serves no expired contracts. NSE is allowed "if
  needed" since 2026-12-10; this is the case. Tagged `nse`, never merged into FYERS.
- **Index levels and returns**: FYERS daily spot (altair-data `merged/spot`, source fyers).
- Fetched by `research/oi/fetch_nse.py`; 2019-01-01 to 2026-12-16.

**Dev** = 2019-01-01 .. 2022-12-31. **Holdout** = 2023-01-01 .. 2026-12-16, scored once.

## Definitions (all known after day t's close; nothing from t+1)

- Near expiry: nearest expiry with at least 1 calendar day left after t (NIFTY weekly
  where it exists, BANKNIFTY weekly until NSE stopped them, then monthly).
- Near future: nearest-expiry index future.
- Build-up of a contract on day t: price change dP (close vs previous close) and OI
  change dOI: dP>0,dOI>0 long build-up; dP<0,dOI>0 short build-up; dP>0,dOI<0 short
  covering; dP<0,dOI<0 long unwinding.
- PCR = put OI / call OI of the near expiry, all strikes.
- Max pain = strike of the near expiry minimising total option payout to holders.
- OI walls = put strike with most OI (support) and call strike with most OI (resistance).
- **Trapped positions** (per contract, running from its first day): OI added on a day is
  booked at that day's settle; OI removed comes out at the running average (no FIFO
  knowledge). For an option the new OI is taken as written (sellers), so the average is
  the writers' average sale price; writers are trapped when today's price is above it.
  For the future, OI added on an up day is booked as longs, on a down day as shorts.
  Trapped amount = contracts x lot x adverse distance (Rs).

## Family P: participant and positioning direction signals

Signal s_t in {-1, 0, +1}. Trade: index next session **open to close** (FYERS spot), so
no overnight and no look-ahead (the data come out after the close). Cost **4 bp** round
trip (as research/quant Family B). Each signal for NIFTY and BANKNIFTY.

| Id | Signal |
|---|---|
| P1 | FII index-futures long ratio L/(L+S): sign of its 1-day change |
| P2 | FII index-futures long ratio vs its 60-day median: sign of the difference |
| P3 | Client index-futures long ratio 1-day change, **contrarian** (minus the sign) |
| P4 | FII index-option net position (call long - call short - put long + put short): sign of 1-day change |
| P5 | Pro index-futures net (long - short): sign of 1-day change |
| F1 | Near future build-up: +1 long build-up, -1 short build-up, 0 covering/unwinding |
| O1 | Near-expiry PCR: sign of 1-day change (more puts written = bullish) |
| O2 | PCR vs its 60-day median: sign of difference |
| O3 | Max pain pull: sign(max pain - spot close) |
| O4 | OI walls: -sign(spot - midpoint of put wall and call wall) |
| T1 | Trapped option writers: +1 if trapped call writers (Rs) > trapped put writers, else -1 |
| T2 | Trapped futures: +1 if trapped shorts (Rs) > trapped longs, else -1 |
| C1 | Composite: sign of the sum of all 12 above |

13 signals x 2 indices = **26 direction trials**.

## Family S: side selection for option selling (real NSE option prices)

Each day t+1: sell the near-expiry ATM option (strike nearest FYERS spot open of t+1;
expiry at least 1 day after t+1) on the side the signal favours: s=+1 sell the put,
s=-1 sell the call, s=0 nothing. Entry at the NSE option open of t+1, exit at the close
of t+1 (intraday). Cost per round trip = 1.25 % of entry premium + 1 point (NIFTY) or
3 points (BANKNIFTY). Benchmark: selling both legs (the average of the two), so the
**side edge** = chosen leg P&L - average of both legs' P&L (costs cancel). A day is
skipped when either leg has no trade or zero open price.

Same 13 signals x 2 indices = **26 side trials**.

## Pass rule (all must hold, per trial)

1. Dev mean net > 0 (direction) or dev mean side edge > 0 (side).
2. Holdout mean net > 0 / side edge > 0.
3. Holdout one-sided t-test, Newey-West 5 lags, **Holm** corrected over all 52 trials, p < 0.05.
4. **Deflated Sharpe** of the holdout series > 0.95 (N = 26 trials of its family).
5. Also reported: **PBO** by CSCV (16 blocks) on the full-period matrix of each family;
   above 0.5 = the in-sample winner is more likely than not below median out of sample.
   Hit rate and information coefficient (Spearman of the continuous score vs next-day
   open-to-close return) reported for every signal.

A pass is only a candidate for **paper** on the scoreboard (research/scoreboard/RULES.md),
never live. A fail is reported as a fail; the monitor still runs as information.

## Intraday (descriptive only)

The recorder's FYERS 1-minute bars carry OI per strike from 2026-11-04 (gaps 11-16..12-04).
Too few sessions to test. The monitor logs each day's build-up, PCR, max pain, walls and
trapped estimate to `data/research/oi/findings.csv`; after **60 complete recorded
sessions** the intraday version of O1, O3, T1 (FYERS data, 15:15 snapshot, next-day
open-to-close and option side) is scored once by the same rules, N = 3 x 2.

## Clarifications before the first run (2026-12-17, no result seen)

Written after a mechanics smoke test on ten days of January 2019 (no returns computed):

1. The trapped book starts empty on 2019-01-01, so January 2019 only fills it; trades are
   scored from **2019-02-01**. A future seen for the first time has its OI split half long,
   half short at that day's settle (side unknown).
2. Participant changes (P1, P3-P5) are against the previous day NSE published a file.
3. P2/O2 medians include day t itself (known at t); at least 40 of the 60 days are needed.
