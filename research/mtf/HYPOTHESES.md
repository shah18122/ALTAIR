# Multi-timeframe trend classification: pre-registration (2026-12-22)

Written before any number was looked at. Code: study.py. Results: RESULTS.md.

## Question
Which timeframe (or combination) classifies NIFTY / BANKNIFTY direction most reliably, and does
adding timeframes ever lower accuracy? Same horizon and same scoring for every candidate.

## Data
- Near-month FUTURES 1-min bars, Drive ticks 2019-11-01 .. 2023-12-28 (project file
  drive-ticks/drive_ticks_bars.tar.gz). DEV = 2019-11 .. 2021-12, HOLDOUT = 2022-01 .. 2023-12.
- FRESH = the FYERS recorder's near-month future, altair-data bars/2026 (all recorded days).
- Tick-by-tick is not in these files (bars only); the FYERS tapes are on the server. Tick TF is
  untested here and stays untested until a server run.

## Target
sign(close(t+H) - close(t)) of the future; H = 15 min (primary), 60 min (secondary).
Decision points every H minutes from 09:30, last one so that t+H <= 15:29 (no overlap).
A zero move is dropped.

## Per-timeframe classifier (one formula, every TF)
TF in {1, 3, 5, 15, 30, 60 min, 1 day}; bars anchored at 09:15; only bars COMPLETE at t.
EMA9, EMA21, ATR14 on the TF's bars (intraday TFs run across days; daily uses days before t).
- z = clip((close - EMA21) / ATR14, -1, 1)
- m = sign(EMA9 - EMA21)
- st = market structure from confirmed fractal swings (2 bars each side): +1 if the last two swing
  highs AND lows are higher (HH + HL), -1 if both lower (LH + LL), else 0
- score s = 0.4 z + 0.3 m + 0.3 st in [-1, 1]
- label: strong bull s >= 0.6, bull >= 0.2, neutral |s| < 0.2, bear <= -0.2, strong bear <= -0.6
- call = sign(s) when |s| >= 0.2, else no call.
Way round (continuation vs fade) is chosen on DEV only, per candidate, then frozen.

## Combinations (fixed list)
- U: unanimity of a set: {1,5,15}, {5,15,60}, {15,60,D}, {3,15,60}, all seven
- F: lower-TF call only when the higher TF agrees: (1|15), (5|60), (15|60), (15|D), (60|D)
- M: majority vote of all seven (needs >= 4 same-sign calls)
- A: plain average of the seven scores, call when |avg| >= 0.2 (the "blind average", for contrast)
- H: hierarchy: 60m decides; a lower TF that disagrees marks a PULLBACK (reported, not a flip)
  unless the 60m structure itself has turned (st60 opposite to the 60m call), then CONFLICT (no call)

## Metrics (holdout, per index, per H)
Accuracy on calls with Wilson 95% CI, coverage, precision and recall for up and down calls,
false bullish rate (up calls that fell), false bearish rate, mean points per call, accuracy by
day regime (trend day |O-C|/(H-L) >= 0.5, sideways <= 0.25, high-vol = range/open in the top 20%
of DEV), reversal detection (zig-zag 0.5% turns on the 1-min future: share detected before the
next turn, median delay in minutes).

## Pass rule (the acceptance criteria)
A candidate passes when, on HOLDOUT: calls >= 200; accuracy > baseline with one-sided binomial
p < 0.05 after Holm over all candidates x 2 indices x 2 horizons, where baseline = the better of
always-up and always-down on the same decision points; and the same way round holds on FRESH
(accuracy >= baseline, sample reported). A combination is preferred to a single TF only if its
holdout accuracy is higher AND its Wilson lower bound is not below the single TF's point accuracy.
Production baseline: ALTAIR has no live trend classifier; the live direction call is OI-live "D"
(30 min, 52% NIFTY / 56% BANKNIFTY on 17 sessions vs always-up 54% / 56%, RESULTS_LIVE.md).
Nothing replaces anything unless it passes.
