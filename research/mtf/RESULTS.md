# Multi-timeframe trend classification: results (2026-12-22)

Pre-registered in HYPOTHESES.md (commit 39d1d85, pushed before the run). Code study.py; every
number below is in results/trials.csv, regimes.csv, reversals.csv.

**0 of 80 candidates pass** (20 candidates x 2 indices x 2 horizons). No single timeframe and no
combination classifies NIFTY or BANKNIFTY direction better than always-up/always-down out of sample.

| | NIFTY 15 min | NIFTY 60 min | BANKNIFTY 15 min | BANKNIFTY 60 min |
|---|---|---|---|---|
| holdout decision points | ~11,000 | ~2,750 | ~11,000 | ~2,750 |
| best single TF (holdout acc / base) | D 51.5% / 52.1% | 15-60/D 52.7% / 53.3% | 1m fade 52.8% / 50.9% | D 52.2% / 51.3% |
| best combination | F(60\|D) 52.3% / 52.0% | U{15,60,D} 55.0% / 53.7% | U{1,5,15} fade 53.1% / 51.2% | F(15\|D) 52.6% / 52.9% |
| blind average of all 7 | 50.8% / 51.4% | 53.6% / 53.0% | 50.8% / 50.8% | 49.0% / 51.7% |

- Holdout = 2022-01 .. 2023-12 (Drive futures minute bars), dev 2019-11 .. 2021-12, fresh = FYERS
  recorder 2026 (26 days, 17-98 calls per candidate: too few to confirm anything, reported only).
- The only Holm-significant result: BANKNIFTY 1-min classifier, FADED, 15-min horizon: 52.8%
  (Wilson 51.9-53.7%) vs 50.9%, Holm p 0.003. It fails the fresh check (52.5% vs 54.5%). It is the
  same snap-back already found in RESULTS_HIT80 (sharp 1-min moves revert) and is ~1-2 points per
  call, below futures costs.
- Adding timeframes: unanimity sets cut coverage by half to 80% and move accuracy by -2.6..+2.4
  points; none of the gains clears its own confidence interval. The blind average is never the best.
- Noise vs delay (holdout reversals = 0.5% zig-zag turns of the 1-min future): the 1-min classifier
  flips toward 96-99% of turns within ~13-14 min, the 60-min one toward 44-50% after 44-50 min.
  Short TFs see every turn and every false turn; long TFs miss half and arrive late. Neither
  converts into accuracy.
- By day type (classified AFTER the day, so not usable live): trend-following candidates reach
  53-63% on trend days and fall to 45-49% on sideways days; the average across days is ~51%.
  The value of a trend label depends on knowing the day type in advance, which nothing here does.

## What this means for the engine
- Accuracy baseline to protect: always-up/always-down on the same points (51-54%). Nothing beats it.
- The multi-timeframe view is shown as DESCRIPTION (per-TF label, score, conflict, pullback vs
  structure break), never as a forecast, and never averaged blindly.
- Any new configuration is run through this same script and must pass the HYPOTHESES.md rule
  before it is shown as a call.
