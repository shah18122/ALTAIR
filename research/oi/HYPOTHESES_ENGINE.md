# Unified engine replay test: pre-registration (2026-12-22)

Smit, 2026-12-22: the unified engine (OI, order flow, delta, Black-76, parity, PCR, trend,
levels) must be backtested and validated, accuracy must never go below the production baseline,
and a configuration worse than the baseline is never promoted.

This file is written and pushed before any replay number exists. The engine is frozen as of the
commit that adds this file: `research/oi/engine.py` and `config/market_engine.json` as in
2a0fc9c. No threshold, weight or rule changes between this file and the run; a later change is
a new pre-registration and a new run on days it has not seen.

The engine is descriptive. Passing this test changes only what the tab says about it; it never
trades (sell-only rule; any trading use needs its own pre-registered forward test).

## Data

altair-data `bars/`, `chain_iv/`, `vol/` (the recorder's tape, decoded) and `candles/` (FYERS
candles of earlier sessions, for trend history).

- **TEST** (16 sessions with a usable tape): 11-04 (11:59 to 15:17), 11-05 (10:21 to 12:46),
  11-06, 11-09 (from 10:38), 11-11, 11-12, 11-13, 12-07 (from 11:49), 12-08, 12-09, 12-10,
  12-11, 12-14, 12-15, 12-16, 12-17.
- **DESIGN**: 12-18 and 12-21 were looked at while the engine was built and reviewed. Reported
  separately, never in TEST.
- 11-10 and 11-16 to 12-01 have no usable tape (feed down); left out.
- **FORWARD**: every session recorded from 12-22 on, added by re-running the same code.

No depth or flow file exists for these days, so the order-flow part is absent and the score
renormalizes over the parts with data, exactly as live when a file is missing. The order-flow
part is tested alone on FORWARD days once 40 sessions have `flow/` files.

## Readings

The engine's reading as of every 15 minutes from 09:45 (09:45, 10:00, ... 15:15), per index
(NIFTY: nearest weekly expiry; BANKNIFTY: nearest monthly), computed with only:

- bars that started before the as-of time (chain and vol rows stamped at or before it; the
  engine already moves chain rows back one minute),
- earlier sessions' candles (`engine.load_hist`, which drops the day itself),
- engine history rows (closing PCR, realized-vol percentiles) of earlier replay sessions only.

A reading at T is used only when the session's future has bars for at least 30 minutes before T
and its last bar before T started within 5 minutes of T (a late start or a feed gap skips the
time, it is never filled).

From each reading: the score value s and its label (neutral when |s| < 0.15).

## Call and outcome

- **Call**: sign(s) when |s| >= 0.15 (label not neutral); otherwise no call.
- **Outcome**: the near-month future's move from the as-of time T to T + h, each price the close
  of the last 1-minute bar that started before that time, which must have started within 5
  minutes of it; h = 15, 30, 60 minutes; T + h <= 15:30. A zero move is not counted.
- **Non-overlapping**: for horizon h only T = 09:45 + k x h.

## Primary test (6 tests, Holm at 5 %)

Per index (NIFTY, BANKNIFTY) x h (15, 30, 60): one-sided binomial test of the hit rate of the
calls against B = max(share of up outcomes, share of down outcomes) over the same calls (the
better of always-up and always-down, chosen in hindsight).

A test PASSES only if all hold on TEST:

1. Holm-adjusted p < 0.05.
2. At least 200 calls. Fewer = "not enough calls yet": re-run with FORWARD days, not a pass.
3. Hit rate above the momentum baseline on the same calls (the sign of the future's move over
   the h minutes before T).
4. Day-block bootstrap (10,000 resamples of sessions, seed 20261222): hit - B > 0 in at least
   95 % of resamples.
5. Mean points per call (call x move) above the round-trip cost floor of 5 bp of the future's
   price at T (STT alone since 2026-04-01, config/charges.toml; brokerage and slippage excluded,
   so the real cost is higher).

If nothing passes, the tab keeps the score as a description and says "no edge in replay"
with the hit rate, B and n. If a test passes, the tab shows its replay hit rate next to the
score; still not a trade signal.

## Reported for every test

For TEST, DESIGN and all days: calls n, hit rate with Wilson 95 % interval, B, momentum hit
rate on the same calls, precision of bull calls and of bear calls, recall of up and of down
moves (calls in that direction / all as-of points with that outcome), false-bull and false-bear
rates, share of as-of points with a call, mean points per call, cost floor, hits per session.

## Exploratory (Holm within each family; never a pass)

- **E1 parts**: each score part's own direction (|part score| >= 0.15) at each h, per index.
- **E2 timeframes**: each timeframe's trend direction (1, 3, 5, 15, 30, 60 minutes, daily) at
  each h, per index: hit rate, precision, recall, false bull and bear.
- **E3 regimes**: hit rate of the score by realized-vol tercile (`rv_15m` of vol at T; terciles
  over TEST), trend day vs range day (|close - open| >= 0.5 x the future's session range; known
  only after the day, a description), morning (T before 12:30) vs afternoon, near expiry
  (<= 2 days) vs not.
- **E4 conflicts**: readings where a lower timeframe runs against a higher one ("pullback"):
  share where the higher timeframe's direction holds over the next 60 minutes; readings with a
  structure break: share where the break's direction holds.
- **E5 turns**: hindsight swings of the future (zigzag, reversal >= 0.25 % of price for NIFTY,
  0.35 % for BANKNIFTY): delay from each swing's extreme to the first 15-minute reading whose
  score sign matches the new leg, and the share of legs caught before they ended.
- **E6 baselines on file**: the multi-timeframe study (research/mtf/results/trials.csv: 0 of 80
  pass, best about 55 % vs 53.7 % base) and the live OI rule D (RESULTS_LIVE.md: 52 % / 56 %
  vs always-up 54 % / 56 %), quoted next to the engine's numbers.

## Outputs

`research/oi/study_engine.py` writes `RESULTS_ENGINE.md`, `results/engine_replay.csv` (every
reading: day, T, index, score, label, each part, each timeframe's direction, outcomes) and
`results/engine_tests.csv` (every test above).

## Addendum, 2026-12-22: the order-flow test

Written after the results above (RESULTS_ENGINE.md) and before any order-flow outcome was
computed. It replaces the sentence "The order-flow part is tested alone on FORWARD days once 40
sessions have `flow/` files".

What changed: the recorder's tapes of earlier sessions were still on the server, so their depth
and order flow were decoded and pushed the same evening (altair-data d707245). Order flow
matches the bars' volume on every one of those days. Nobody has compared it with what prices did
next; the study code refuses to until the 40th session.

- **Rules**, both frozen as in main b473219 (config sha 1db1b2a5):
  1. *flow part*: the score's order-flow part alone (trades' buyer/seller side, order-flow
     imbalance and the 5-level book of the near future over 5 minutes, plus calls vs puts bought
     at the money);
  2. *score with flow*: the whole score as the live tab computes it. Order flow also names the
     actor in the OI classes, so this is not the score tested above.
  Each calls when |value| >= 0.15.
- **Sessions**: the first 40 with at least 60 minutes of trades and of book rows for both near
  futures, from 2026-11-04 on, without the DESIGN days. Backfilled days count: neither rule
  changed after they were decoded. On 2026-12-22 there are 17.
- **Readings, outcomes, baselines, PASS rule**: as above. 12 tests (2 rules x 2 indices x 15, 30,
  60 minutes), Holm over the 12. The backfilled sessions and those from 12-22 on are also shown
  separately, never as tests.
- **One look**: `study_engine.py --data D --flow` prints only the session count until there are 40,
  then runs once on those 40. More days afterwards need a new pre-registration.
- **Change guard**: the golden test (ops/linux/tests/test_engine.py) now covers a reading with
  order flow. Any change of either rule before the run fails CI and voids this addendum.
