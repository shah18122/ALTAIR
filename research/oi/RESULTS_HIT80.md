# Is any direction call right 80% of the time? Results

Pre-registered in HYPOTHESES_HIT80.md (committed before these numbers). Every setup: `results/hit80_trials.csv`. Made by `study_hit80.py`.

Intraday: 17 recorded sessions, first half 7 November sessions, second half 10 December sessions; right or wrong on the near-month future. Daily: 2019-02..2022 first half, 2023..2026-12-16 second half; next open to the close of day t+h.

**0 setups held above 80%** (second half at least 80% right and Holm p < 0.05 across all 0 setups that reached the second half).

## The ladder

| Step | Horizon | Setups | With enough first-half calls | 80%+ in the first half | Expected by luck | Held 80%+ | Their second half | Best real hit rate (60% family) |
|---|---|---|---|---|---|---|---|---|
| intraday | 1 min | 234 | 234 | 0 | 0.0 | 0 | - | 68% (STRONG_BASIS, last 1 min (opposite), NIFTY) |
| intraday | 5 min | 234 | 234 | 0 | 0.0 | 0 | - | none |
| intraday | 15 min | 234 | 226 | 0 | 0.2 | 0 | - | none |
| intraday | 30 min | 234 | 131 | 0 | 0.1 | 0 | - | none |
| intraday | 60 min | 234 | 102 | 0 | 0.1 | 0 | - | none |
| to the close | close | - | - | - | - | - | only 17 sessions: fewer than 20 calls per half, cannot be tested | - |
| daily | 1 session | 96 | 96 | 0 | 0.0 | 0 | - | none |
| daily | 2 sessions | 96 | 96 | 0 | 0.0 | 0 | - | none |
| daily | 3 sessions | 96 | 96 | 0 | 0.0 | 0 | - | none |
| daily | 5 sessions | 96 | 92 | 0 | 0.0 | 0 | - | none |
| daily | 10 sessions | 96 | 85 | 0 | 0.0 | 0 | - | none |
| daily | 20 sessions | 96 | 72 | 0 | 0.0 | 0 | - | none |

"Their second half" pools the second-half calls of the setups that were 80%+ right in the first half.
"Expected by luck" is how many coin-flip setups would look 80%+ right in the first half on the same numbers of calls, either way round.

## Rare setups

33 setups were 80%+ right in the first half on 5 to 19 (intraday) or 29 (daily) calls. Called the same way in the second half they were right 52% of 773 calls.

## What is real at any level (first half 60%+, Holm across that family)

| Step | Index | Setup | Horizon | First half | Second half | Chance level | Holm | Average move per call, second half |
|---|---|---|---|---|---|---|---|---|
| intraday | NIFTY | STRONG_BASIS, last 1 min (opposite) | 1 min | 61% of 456 | 68% of 720 | 50% | 1.45e-19 | +3.6 points |
| intraday | BANKNIFTY | STRONG_BASIS, last 1 min (opposite) | 1 min | 63% of 446 | 66% of 789 | 50% | 9.33e-17 | +9.6 points |
| intraday | BANKNIFTY | STRONG_BASIS, last 60 min (opposite) | 1 min | 60% of 346 | 61% of 677 | 50% | 1.77e-06 | +6.4 points |

A futures round trip costs at least 5 bp in STT alone since 2026-04-01 (config/charges.toml): about 13 NIFTY points or 32 BANKNIFTY points at today's levels, before brokerage and slippage.

## Best first-half setups at each horizon (enough calls) and what they did next

| Step | Horizon | Index | Setup | First half | Second half |
|---|---|---|---|---|---|
| intraday | 1 min | BANKNIFTY | STRONG_BASIS, last 1 min (opposite) | 63% of 446 | 66% of 789 |
| intraday | 1 min | NIFTY | STRONG_BASIS, last 1 min (opposite) | 61% of 456 | 68% of 720 |
| intraday | 1 min | BANKNIFTY | STRONG_BASIS, last 60 min (opposite) | 60% of 346 | 61% of 677 |
| intraday | 5 min | BANKNIFTY | TIME_0915 -> up | 67% of 36 | 43% of 81 |
| intraday | 5 min | NIFTY | STRONG_BASIS, last 30 min (opposite) | 66% of 65 | 54% of 146 |
| intraday | 5 min | NIFTY | LU, last 5 min -> up | 65% of 54 | 58% of 111 |
| intraday | 15 min | BANKNIFTY | LU, last 30 min -> up | 75% of 24 | 71% of 41 |
| intraday | 15 min | NIFTY | LU, last 5 min -> up | 71% of 21 | 51% of 37 |
| intraday | 15 min | BANKNIFTY | LB, last 60 min -> up | 70% of 40 | 59% of 34 |
| intraday | 30 min | BANKNIFTY | LB, last 60 min -> up | 70% of 20 | 67% of 15 |
| intraday | 30 min | BANKNIFTY | ORB | 69% of 29 | 47% of 55 |
| intraday | 30 min | BANKNIFTY | LB, last 30 min -> up | 68% of 25 | 50% of 22 |
| intraday | 60 min | BANKNIFTY | D, last 30 min | 73% of 22 | 39% of 44 |
| intraday | 60 min | BANKNIFTY | D, last 1 min | 71% of 21 | 49% of 45 |
| intraday | 60 min | NIFTY | PCR, last 60 min | 70% of 27 | 45% of 47 |
| daily | 1 session | BANKNIFTY | A2 -> down | 60% of 40 | 50% of 40 |
| daily | 1 session | BANKNIFTY | SB -> down | 60% of 185 | 45% of 177 |
| daily | 1 session | NIFTY | A1 -> down | 59% of 97 | 43% of 61 |
| daily | 2 sessions | BANKNIFTY | A4 -> up | 62% of 55 | 42% of 33 |
| daily | 2 sessions | NIFTY | BIGMOVE (opposite) | 61% of 77 | 60% of 30 |
| daily | 2 sessions | NIFTY | MONTH_START -> up | 60% of 93 | 48% of 94 |
| daily | 3 sessions | NIFTY | MONTH_START -> up | 68% of 47 | 56% of 48 |
| daily | 3 sessions | NIFTY | PCR_HI -> up | 65% of 55 | 56% of 34 |
| daily | 3 sessions | NIFTY | VIX_JUMP -> up | 65% of 79 | 50% of 40 |
| daily | 5 sessions | NIFTY | MONTH_START -> up | 68% of 47 | 50% of 48 |
| daily | 5 sessions | BANKNIFTY | A4 -> up | 65% of 31 | 60% of 20 |
| daily | 5 sessions | NIFTY | FII_HI -> up | 65% of 31 | 60% of 10 |
| daily | 10 sessions | BANKNIFTY | A6 -> up | 70% of 33 | 65% of 37 |
| daily | 10 sessions | NIFTY | VIX_JUMP -> up | 67% of 48 | 56% of 25 |
| daily | 10 sessions | NIFTY | SC -> up | 65% of 75 | 59% of 82 |
| daily | 20 sessions | BANKNIFTY | LB -> up | 74% of 39 | 51% of 39 |
| daily | 20 sessions | NIFTY | WED -> up | 69% of 42 | 65% of 43 |
| daily | 20 sessions | NIFTY | PRE_EXPIRY -> up | 67% of 43 | 70% of 43 |
