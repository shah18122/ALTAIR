# OBI option-sell stop study: BANKNIFTY result

6 FYERS tape day(s): 2026-11-04, 2026-11-05, 2026-11-09, 2026-11-11, 2026-11-12, 2026-11-13; trade types pooled: 4 of 4. Net of expenses, one lot.

| stop | trades | net Rs | Rs/trade | hit | worst trade | worst day | max DD | days better than S0 | P(better than S0) |
|---|---|---|---|---|---|---|---|---|---|
| S0 today: +25% or Rs 2,000 | 400 | -28,794 | -72 | 44% | -2,001 | -10,994 | 28,794 | - of 6 | - |
| S1 Rs 1,000 a trade | 426 | -60,365 | -142 | 38% | -1,000 | -17,898 | 60,365 | 2 of 6 | 0.07 |
| S2 no price stop | 384 | -20,932 | -55 | 43% | -5,160 | -11,440 | 20,932 | 3 of 6 | 0.90 |
| S3 premium 1.5x | 384 | -20,932 | -55 | 43% | -5,160 | -11,440 | 20,932 | 3 of 6 | 0.90 |
| S4 premium 2x | 384 | -20,932 | -55 | 43% | -5,160 | -11,440 | 20,932 | 3 of 6 | 0.90 |
| S5 future 2 sigma | 388 | -34,552 | -89 | 43% | -5,160 | -14,929 | 34,552 | 1 of 6 | 0.05 |
| S6 time stop 2 min | 533 | -80,902 | -152 | 38% | -3,428 | -22,685 | 81,544 | 1 of 6 | 0.01 |

PBO across the 7 stops (CSCV over days): 0.20.
Deflated Sharpe of the pick (7 trials): 0.00 -> NOT shown profitable: paper only.

**Recommended stop: S0 today: +25% or Rs 2,000.** No stop beats today's on the pre-registered tests (PBO 0.20). Rule 3: of the stops within one bootstrap SE (Rs 12,949) of the best net (S2 no price stop), the one with the smallest worst trade is S0 today: +25% or Rs 2,000.

Caveat: 6 day(s) is far too few to prove a stop; these days were range-bound, and trend days, where stops matter, are missing.
