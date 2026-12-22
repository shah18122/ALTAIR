# Unified engine replay test: results

Pre-registration: HYPOTHESES_ENGINE.md (pushed before this run). Engine frozen at 2a0fc9c. Data: altair-data bars/, chain_iv/, vol/, candles/. Code: study_engine.py.

Sessions: TEST 16, DESIGN 2, FORWARD 0. Readings: 740 (every 15 minutes from 09:45, both indices). Pre-registered and run without order-flow files (decoded later; order flow has its own test, study_engine.py --flow), so the flow part is absent and the score renormalizes over the other parts.

## Verdict

None of the 6 primary tests passes: the score stays a description, shown with "no edge in replay". The engine is not traded either way.

## Primary: the score's direction vs the future's move (TEST)

| Index | h | Calls | Hit (95% CI) | Always up/down | Momentum | Holm p | Bootstrap | Points/call | Cost | Verdict |
|---|---|---|---|---|---|---|---|---|---|---|
| NIFTY | 15m | 208 | 51.9% (45.2%-58.6%) | 53.4% | 52.4% | 1.000 | 30.0% | 1.3 | 12.8 | fails |
| NIFTY | 30m | 96 | 46.9% (37.2%-56.8%) | 61.5% | 52.1% | 1.000 | 0.0% | 0.4 | 12.8 | fails (and under 200 calls) |
| NIFTY | 60m | 45 | 57.8% (43.3%-71.0%) | 60.0% | 51.1% | 1.000 | 37.3% | -4.7 | 12.8 | fails (and under 200 calls) |
| BANKNIFTY | 15m | 189 | 51.9% (44.8%-58.9%) | 52.9% | 45.8% | 1.000 | 27.4% | 6.7 | 31.1 | fails (and under 200 calls) |
| BANKNIFTY | 30m | 96 | 55.2% (45.3%-64.8%) | 58.3% | 50.5% | 1.000 | 24.6% | 10.8 | 31.0 | fails (and under 200 calls) |
| BANKNIFTY | 60m | 42 | 47.6% (33.4%-62.3%) | 59.5% | 48.8% | 1.000 | 1.8% | -25.1 | 31.1 | fails (and under 200 calls) |

Hit = share of calls (|score| >= 0.15) the future then moved with. Always up/down = the better of the two over the same calls, in hindsight. Momentum = the sign of the move over the h minutes before. Bootstrap = share of 10,000 day resamples where hit beats always up/down. Points/call = call x move; cost = 5 bp of price (STT alone).

## The same on the design days, forward days and all days

| Set | Index | h | Calls | Hit (95% CI) | Always up/down | Momentum | Points/call |
|---|---|---|---|---|---|---|---|
| DESIGN | NIFTY | 15m | 20 | 55.0% (34.2%-74.2%) | 60.0% | 27.5% | -2.1 |
| DESIGN | NIFTY | 30m | 9 | 55.6% (26.7%-81.1%) | 55.6% | 61.1% | -8.5 |
| DESIGN | NIFTY | 60m | 4 | 25.0% (4.6%-69.9%) | 75.0% | 12.5% | -30.2 |
| DESIGN | BANKNIFTY | 15m | 28 | 57.1% (39.1%-73.5%) | 57.1% | 39.3% | 5.9 |
| DESIGN | BANKNIFTY | 30m | 12 | 58.3% (32.0%-80.7%) | 58.3% | 50.0% | 21.2 |
| DESIGN | BANKNIFTY | 60m | 5 | 40.0% (11.8%-76.9%) | 60.0% | 60.0% | -21.9 |
| ALL | NIFTY | 15m | 228 | 52.2% (45.7%-58.6%) | 52.2% | 50.2% | 1.0 |
| ALL | NIFTY | 30m | 105 | 47.6% (38.3%-57.1%) | 61.0% | 52.9% | -0.4 |
| ALL | NIFTY | 60m | 49 | 55.1% (41.3%-68.1%) | 61.2% | 48.0% | -6.8 |
| ALL | BANKNIFTY | 15m | 217 | 52.5% (45.9%-59.1%) | 51.6% | 44.9% | 6.6 |
| ALL | BANKNIFTY | 30m | 108 | 55.6% (46.2%-64.6%) | 58.3% | 50.5% | 12.0 |
| ALL | BANKNIFTY | 60m | 47 | 46.8% (33.3%-60.8%) | 57.4% | 50.0% | -24.8 |

## Precision, recall and false calls (TEST)

| Index | h | Share called | Bull precision | Bear precision | Up recall | Down recall | False bull | False bear |
|---|---|---|---|---|---|---|---|---|
| NIFTY | 15m | 64.6% | 55.0% | 48.5% | 35.1% | 31.8% | 32.5% | 29.8% |
| NIFTY | 30m | 63.6% | 58.0% | 34.8% | 34.1% | 24.2% | 31.8% | 35.3% |
| NIFTY | 60m | 66.2% | 66.7% | 47.6% | 44.4% | 31.2% | 25.0% | 30.6% |
| BANKNIFTY | 15m | 59.1% | 53.8% | 48.6% | 37.2% | 23.0% | 37.2% | 20.9% |
| BANKNIFTY | 30m | 63.2% | 61.0% | 45.9% | 42.4% | 25.4% | 34.3% | 23.5% |
| BANKNIFTY | 60m | 61.8% | 56.0% | 35.3% | 35.9% | 20.7% | 37.9% | 28.2% |

False bull = bull calls on down moves / all down moves (false bear likewise); recall = calls in the right direction / all moves that way, no-call points included.

## E1: each part alone (TEST, exploratory)

A part calls when |its score| >= 0.15.

| Index | h | Rule | Calls | Hit (95% CI) | Always up/down | Holm p |
|---|---|---|---|---|---|---|
| BANKNIFTY | 15m | delta | 166 | 44.0% (36.6%-51.6%) | 53.6% | 1.000 |
| BANKNIFTY | 15m | oi | 225 | 44.4% (38.1%-51.0%) | 51.6% | 1.000 |
| BANKNIFTY | 15m | pcr | 56 | 48.2% (35.7%-61.0%) | 53.6% | 1.000 |
| BANKNIFTY | 15m | sr | 267 | 52.4% (46.5%-58.3%) | 56.9% | 1.000 |
| BANKNIFTY | 15m | structure | 264 | 48.1% (42.1%-54.1%) | 54.9% | 1.000 |
| BANKNIFTY | 15m | volume_premium | 60 | 48.3% (36.2%-60.7%) | 58.3% | 1.000 |
| BANKNIFTY | 30m | delta | 76 | 56.6% (45.4%-67.1%) | 57.9% | 1.000 |
| BANKNIFTY | 30m | oi | 107 | 48.6% (39.3%-58.0%) | 57.0% | 1.000 |
| BANKNIFTY | 30m | pcr | 32 | 46.9% (30.9%-63.6%) | 56.2% | 1.000 |
| BANKNIFTY | 30m | sr | 122 | 46.7% (38.1%-55.5%) | 56.6% | 1.000 |
| BANKNIFTY | 30m | structure | 126 | 50.8% (42.2%-59.4%) | 55.6% | 1.000 |
| BANKNIFTY | 30m | volume_premium | 33 | 45.5% (29.8%-62.0%) | 60.6% | 1.000 |
| BANKNIFTY | 60m | delta | 32 | 50.0% (33.6%-66.4%) | 50.0% | 1.000 |
| BANKNIFTY | 60m | oi | 48 | 47.9% (34.5%-61.7%) | 58.3% | 1.000 |
| BANKNIFTY | 60m | pcr | 17 | 52.9% (31.0%-73.8%) | 58.8% | 1.000 |
| BANKNIFTY | 60m | sr | 52 | 55.8% (42.3%-68.4%) | 59.6% | 1.000 |
| BANKNIFTY | 60m | structure | 55 | 45.5% (33.0%-58.5%) | 58.2% | 1.000 |
| BANKNIFTY | 60m | volume_premium | 16 | 43.8% (23.1%-66.8%) | 68.8% | 1.000 |
| NIFTY | 15m | delta | 112 | 58.0% (48.8%-66.8%) | 56.2% | 1.000 |
| NIFTY | 15m | oi | 185 | 55.1% (47.9%-62.1%) | 51.9% | 1.000 |
| NIFTY | 15m | pcr | 211 | 52.1% (45.4%-58.8%) | 53.1% | 1.000 |
| NIFTY | 15m | sr | 265 | 47.2% (41.2%-53.2%) | 51.3% | 1.000 |
| NIFTY | 15m | structure | 270 | 51.1% (45.2%-57.0%) | 52.2% | 1.000 |
| NIFTY | 15m | volume_premium | 162 | 47.5% (40.0%-55.2%) | 61.1% | 1.000 |
| NIFTY | 30m | delta | 53 | 43.4% (31.0%-56.7%) | 50.9% | 1.000 |
| NIFTY | 30m | oi | 92 | 46.7% (36.9%-56.9%) | 53.3% | 1.000 |
| NIFTY | 30m | pcr | 93 | 39.8% (30.4%-49.9%) | 54.8% | 1.000 |
| NIFTY | 30m | sr | 124 | 46.8% (38.2%-55.5%) | 54.0% | 1.000 |
| NIFTY | 30m | structure | 130 | 48.5% (40.0%-57.0%) | 57.7% | 1.000 |
| NIFTY | 30m | volume_premium | 82 | 51.2% (40.6%-61.7%) | 57.3% | 1.000 |
| NIFTY | 60m | delta | 22 | 63.6% (43.0%-80.3%) | 54.5% | 1.000 |
| NIFTY | 60m | oi | 40 | 60.0% (44.6%-73.7%) | 55.0% | 1.000 |
| NIFTY | 60m | pcr | 44 | 50.0% (35.8%-64.2%) | 52.3% | 1.000 |
| NIFTY | 60m | sr | 56 | 58.9% (45.9%-70.8%) | 50.0% | 1.000 |
| NIFTY | 60m | structure | 56 | 55.4% (42.4%-67.6%) | 50.0% | 1.000 |
| NIFTY | 60m | volume_premium | 39 | 53.8% (38.6%-68.4%) | 56.4% | 1.000 |

## E2: each timeframe's trend (TEST, exploratory)

A timeframe calls when its label is bull or bear.

| Index | h | Rule | Calls | Hit (95% CI) | Always up/down | Holm p |
|---|---|---|---|---|---|---|
| BANKNIFTY | 15m | 15m | 285 | 48.1% (42.3%-53.9%) | 55.1% | 1.000 |
| BANKNIFTY | 15m | 1d | 196 | 51.0% (44.1%-57.9%) | 51.0% | 1.000 |
| BANKNIFTY | 15m | 1m | 293 | 47.4% (41.8%-53.2%) | 54.3% | 1.000 |
| BANKNIFTY | 15m | 30m | 270 | 50.0% (44.1%-55.9%) | 54.4% | 1.000 |
| BANKNIFTY | 15m | 3m | 289 | 47.1% (41.4%-52.8%) | 55.0% | 1.000 |
| BANKNIFTY | 15m | 5m | 283 | 46.3% (40.6%-52.1%) | 54.8% | 1.000 |
| BANKNIFTY | 15m | 60m | 249 | 49.4% (43.2%-55.6%) | 54.6% | 1.000 |
| BANKNIFTY | 30m | 15m | 135 | 49.6% (41.3%-58.0%) | 56.3% | 1.000 |
| BANKNIFTY | 30m | 1d | 93 | 49.5% (39.5%-59.4%) | 50.5% | 1.000 |
| BANKNIFTY | 30m | 1m | 140 | 52.1% (43.9%-60.2%) | 56.4% | 1.000 |
| BANKNIFTY | 30m | 30m | 128 | 51.6% (43.0%-60.0%) | 53.9% | 1.000 |
| BANKNIFTY | 30m | 3m | 136 | 47.8% (39.6%-56.1%) | 58.1% | 1.000 |
| BANKNIFTY | 30m | 5m | 133 | 46.6% (38.4%-55.1%) | 57.1% | 1.000 |
| BANKNIFTY | 30m | 60m | 118 | 53.4% (44.4%-62.1%) | 55.9% | 1.000 |
| BANKNIFTY | 60m | 15m | 60 | 50.0% (37.7%-62.3%) | 55.0% | 1.000 |
| BANKNIFTY | 60m | 1d | 42 | 52.4% (37.7%-66.6%) | 52.4% | 1.000 |
| BANKNIFTY | 60m | 1m | 64 | 50.0% (38.1%-61.9%) | 57.8% | 1.000 |
| BANKNIFTY | 60m | 30m | 57 | 43.9% (31.8%-56.7%) | 54.4% | 1.000 |
| BANKNIFTY | 60m | 3m | 61 | 41.0% (29.5%-53.5%) | 59.0% | 1.000 |
| BANKNIFTY | 60m | 5m | 60 | 40.0% (28.6%-52.6%) | 56.7% | 1.000 |
| BANKNIFTY | 60m | 60m | 54 | 42.6% (30.3%-55.8%) | 55.6% | 1.000 |
| NIFTY | 15m | 15m | 285 | 51.9% (46.1%-57.7%) | 53.0% | 1.000 |
| NIFTY | 15m | 1d | 196 | 49.5% (42.6%-56.4%) | 50.5% | 1.000 |
| NIFTY | 15m | 1m | 284 | 51.4% (45.6%-57.2%) | 53.5% | 1.000 |
| NIFTY | 15m | 30m | 294 | 48.0% (42.3%-53.7%) | 50.7% | 1.000 |
| NIFTY | 15m | 3m | 300 | 51.3% (45.7%-56.9%) | 53.0% | 1.000 |
| NIFTY | 15m | 5m | 295 | 53.9% (48.2%-59.5%) | 53.9% | 1.000 |
| NIFTY | 15m | 60m | 252 | 47.2% (41.1%-53.4%) | 51.6% | 1.000 |
| NIFTY | 30m | 15m | 131 | 50.4% (41.9%-58.8%) | 55.7% | 1.000 |
| NIFTY | 30m | 1d | 92 | 52.2% (42.1%-62.1%) | 52.2% | 1.000 |
| NIFTY | 30m | 1m | 138 | 49.3% (41.1%-57.5%) | 55.8% | 1.000 |
| NIFTY | 30m | 30m | 138 | 50.7% (42.5%-58.9%) | 53.6% | 1.000 |
| NIFTY | 30m | 3m | 140 | 50.0% (41.8%-58.2%) | 56.4% | 1.000 |
| NIFTY | 30m | 5m | 139 | 51.8% (43.6%-59.9%) | 56.8% | 1.000 |
| NIFTY | 30m | 60m | 118 | 51.7% (42.8%-60.5%) | 54.2% | 1.000 |
| NIFTY | 60m | 15m | 61 | 55.7% (43.3%-67.5%) | 50.8% | 1.000 |
| NIFTY | 60m | 1d | 42 | 47.6% (33.4%-62.3%) | 52.4% | 1.000 |
| NIFTY | 60m | 1m | 59 | 54.2% (41.7%-66.3%) | 50.8% | 1.000 |
| NIFTY | 60m | 30m | 62 | 56.5% (44.1%-68.1%) | 51.6% | 1.000 |
| NIFTY | 60m | 3m | 63 | 50.8% (38.8%-62.7%) | 52.4% | 1.000 |
| NIFTY | 60m | 5m | 61 | 55.7% (43.3%-67.5%) | 54.1% | 1.000 |
| NIFTY | 60m | 60m | 52 | 59.6% (46.1%-71.8%) | 51.9% | 1.000 |

## E3: the score by regime (TEST, exploratory)

Volatility terciles of rv_15m over TEST; trend day = |close - open| >= half the session's range (known only after the day).

| Index | h | Rule | Calls | Hit (95% CI) | Always up/down | Holm p |
|---|---|---|---|---|---|---|
| BANKNIFTY | 15m | afternoon | 106 | 50.9% (41.6%-60.3%) | 54.7% | 1.000 |
| BANKNIFTY | 15m | high vol | 94 | 57.4% (47.4%-67.0%) | 54.3% | 1.000 |
| BANKNIFTY | 15m | low vol | 33 | 42.4% (27.2%-59.2%) | 51.5% | 1.000 |
| BANKNIFTY | 15m | mid vol | 62 | 48.4% (36.4%-60.6%) | 53.2% | 1.000 |
| BANKNIFTY | 15m | morning | 83 | 53.0% (42.4%-63.4%) | 50.6% | 1.000 |
| BANKNIFTY | 15m | not near expiry | 189 | 51.9% (44.8%-58.9%) | 52.9% | 1.000 |
| BANKNIFTY | 15m | range day | 67 | 38.8% (28.0%-50.8%) | 61.2% | 1.000 |
| BANKNIFTY | 15m | trend day | 122 | 59.0% (50.1%-67.3%) | 60.7% | 1.000 |
| BANKNIFTY | 30m | afternoon | 45 | 55.6% (41.2%-69.1%) | 60.0% | 1.000 |
| BANKNIFTY | 30m | high vol | 56 | 55.4% (42.4%-67.6%) | 58.9% | 1.000 |
| BANKNIFTY | 30m | low vol | 11 | 36.4% (15.2%-64.6%) | 54.5% | 1.000 |
| BANKNIFTY | 30m | mid vol | 29 | 62.1% (44.0%-77.3%) | 62.1% | 1.000 |
| BANKNIFTY | 30m | morning | 51 | 54.9% (41.4%-67.7%) | 56.9% | 1.000 |
| BANKNIFTY | 30m | not near expiry | 96 | 55.2% (45.3%-64.8%) | 58.3% | 1.000 |
| BANKNIFTY | 30m | range day | 35 | 31.4% (18.6%-48.0%) | 57.1% | 1.000 |
| BANKNIFTY | 30m | trend day | 61 | 68.9% (56.4%-79.1%) | 67.2% | 1.000 |
| BANKNIFTY | 60m | afternoon | 18 | 50.0% (29.0%-71.0%) | 55.6% | 1.000 |
| BANKNIFTY | 60m | high vol | 28 | 57.1% (39.1%-73.5%) | 64.3% | 1.000 |
| BANKNIFTY | 60m | low vol | 2 | 0.0% (0.0%-65.8%) | 100.0% | 1.000 |
| BANKNIFTY | 60m | mid vol | 12 | 33.3% (13.8%-60.9%) | 58.3% | 1.000 |
| BANKNIFTY | 60m | morning | 24 | 45.8% (27.9%-64.9%) | 62.5% | 1.000 |
| BANKNIFTY | 60m | not near expiry | 42 | 47.6% (33.4%-62.3%) | 59.5% | 1.000 |
| BANKNIFTY | 60m | range day | 17 | 35.3% (17.3%-58.7%) | 64.7% | 1.000 |
| BANKNIFTY | 60m | trend day | 25 | 56.0% (37.1%-73.3%) | 76.0% | 1.000 |
| NIFTY | 15m | afternoon | 118 | 54.2% (45.3%-63.0%) | 52.5% | 1.000 |
| NIFTY | 15m | high vol | 42 | 64.3% (49.2%-77.0%) | 64.3% | 1.000 |
| NIFTY | 15m | low vol | 107 | 43.9% (34.9%-53.4%) | 53.3% | 1.000 |
| NIFTY | 15m | mid vol | 59 | 57.6% (44.9%-69.4%) | 57.6% | 1.000 |
| NIFTY | 15m | morning | 90 | 48.9% (38.8%-59.0%) | 54.4% | 1.000 |
| NIFTY | 15m | near expiry | 64 | 48.4% (36.6%-60.4%) | 54.7% | 1.000 |
| NIFTY | 15m | not near expiry | 144 | 53.5% (45.3%-61.4%) | 52.8% | 1.000 |
| NIFTY | 15m | range day | 97 | 42.3% (32.9%-52.2%) | 50.5% | 1.000 |
| NIFTY | 15m | trend day | 111 | 60.4% (51.1%-69.0%) | 56.8% | 1.000 |
| NIFTY | 30m | afternoon | 46 | 54.3% (40.2%-67.8%) | 56.5% | 1.000 |
| NIFTY | 30m | high vol | 22 | 45.5% (26.9%-65.3%) | 68.2% | 1.000 |
| NIFTY | 30m | low vol | 44 | 43.2% (29.7%-57.8%) | 56.8% | 1.000 |
| NIFTY | 30m | mid vol | 30 | 53.3% (36.1%-69.8%) | 63.3% | 1.000 |
| NIFTY | 30m | morning | 50 | 40.0% (27.6%-53.8%) | 66.0% | 1.000 |
| NIFTY | 30m | near expiry | 28 | 42.9% (26.5%-60.9%) | 57.1% | 1.000 |
| NIFTY | 30m | not near expiry | 68 | 48.5% (37.1%-60.2%) | 63.2% | 1.000 |
| NIFTY | 30m | range day | 45 | 33.3% (21.4%-47.9%) | 55.6% | 1.000 |
| NIFTY | 30m | trend day | 51 | 58.8% (45.2%-71.2%) | 66.7% | 1.000 |
| NIFTY | 60m | afternoon | 19 | 73.7% (51.2%-88.2%) | 63.2% | 1.000 |
| NIFTY | 60m | high vol | 12 | 41.7% (19.3%-68.0%) | 66.7% | 1.000 |
| NIFTY | 60m | low vol | 15 | 60.0% (35.7%-80.2%) | 53.3% | 1.000 |
| NIFTY | 60m | mid vol | 18 | 66.7% (43.7%-83.7%) | 61.1% | 1.000 |
| NIFTY | 60m | morning | 26 | 46.2% (28.8%-64.5%) | 57.7% | 1.000 |
| NIFTY | 60m | near expiry | 15 | 60.0% (35.7%-80.2%) | 60.0% | 1.000 |
| NIFTY | 60m | not near expiry | 30 | 56.7% (39.2%-72.6%) | 60.0% | 1.000 |
| NIFTY | 60m | range day | 24 | 41.7% (24.5%-61.2%) | 62.5% | 1.000 |
| NIFTY | 60m | trend day | 21 | 76.2% (54.9%-89.4%) | 57.1% | 1.000 |

## E4: conflicting timeframes (TEST, exploratory)

Every 15-minute reading, next 60 minutes (overlapping, so descriptive).

| Index | Reading | n | Holds (95% CI) | Always up/down |
|---|---|---|---|---|
| NIFTY | pullback: higher timeframe resumes | 51 | 41.2% (28.8%-54.8%) | 54.9% |
| NIFTY | structure break: break direction holds | 12 | 41.7% (19.3%-68.0%) | 50.0% |
| BANKNIFTY | pullback: higher timeframe resumes | 63 | 52.4% (40.3%-64.2%) | 63.5% |
| BANKNIFTY | structure break: break direction holds | 2 | 0.0% (0.0%-65.8%) | 100.0% |

## E5: turns (TEST, exploratory)

Hindsight swings of the future (reversal >= 0.25% NIFTY, 0.35% BANKNIFTY).

| Index | Legs | Caught before the leg ended | Median delay from the turn |
|---|---|---|---|
| NIFTY | 61 | 50.8% | 38 min |
| BANKNIFTY | 47 | 57.4% | 45 min |

## E6: baselines already on file

- Multi-timeframe trend study (research/mtf/RESULTS.md): 0 of 80 configurations beat always-up/down out of sample; best about 55% vs 53.7%.
- Live OI rule D (RESULTS_LIVE.md): 52% NIFTY / 56% BANKNIFTY vs always-up 54% / 56%.

## Per session (TEST, score, 15 minutes)

| Day | NIFTY calls | NIFTY hits | BANKNIFTY calls | BANKNIFTY hits |
|---|---|---|---|---|
| 2026-11-04 | 8 | 5 | 7 | 4 |
| 2026-11-05 | 7 | 6 | 6 | 5 |
| 2026-11-06 | 19 | 14 | 18 | 13 |
| 2026-11-09 | 11 | 6 | 14 | 10 |
| 2026-11-11 | 12 | 6 | 13 | 6 |
| 2026-11-12 | 13 | 5 | 17 | 10 |
| 2026-11-13 | 11 | 6 | 8 | 4 |
| 2026-12-07 | 9 | 5 | 5 | 1 |
| 2026-12-08 | 12 | 8 | 12 | 3 |
| 2026-12-09 | 11 | 3 | 9 | 1 |
| 2026-12-10 | 14 | 10 | 13 | 8 |
| 2026-12-11 | 13 | 6 | 18 | 11 |
| 2026-12-14 | 16 | 7 | 6 | 2 |
| 2026-12-15 | 16 | 5 | 12 | 4 |
| 2026-12-16 | 23 | 13 | 19 | 11 |
| 2026-12-17 | 13 | 3 | 12 | 5 |
