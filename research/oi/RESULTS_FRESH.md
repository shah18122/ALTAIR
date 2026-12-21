# Fresh vs squared positions from volume: results

Pre-registered in HYPOTHESES_FRESH.md (committed before these numbers). Every setup: `results/fresh_trials.csv`. Made by `study_hit80.py --fresh`.

17 recorded sessions: first half 7 November sessions, second half 10 December sessions; right or wrong on the near-month future.

## What the split shows

| Index | Day's OI change / day's volume, options | Same, future | Sessions |
|---|---|---|---|
| NIFTY | 0.7% | 4.4% | 13 |
| BANKNIFTY | 2.1% | 8.1% | 13 |

So on a typical day about this share of the volume built or closed positions overnight; the rest was opened and closed the same day.

## Verdict: **it passes the pre-registered sign test, but the gain is too small to use: pooled, the volume-checked calls were right 50% of the time and their twins 50%**

- 80% rule: 0 of 500 setups held above 80% (1 were 80%+ in the first half on 20 or more calls).
- Real at any level: 0 of the 41 setups that were 60%+ in the first half beat chance in the second half (Holm).
- Against their twins without volume (both with 20+ second-half calls): volume ahead in 99, behind in 72, level in 2; sign test p = 0.0465. Pooled second half: volume version right 50% of 102645 calls, twins 50% of 124970; median difference +0.2 points. The pairs share the same minutes across lookbacks and horizons, so they are not independent and the sign test overstates the evidence.
- The pre-registration lists 10 conditions but counted 9 (450 setups); all 10 listed were run (500 setups).

## Volume-checked setups next to their twins (second half, average over lookbacks and horizons)

| Setup | Twin | Pairs | Volume version right | Twin right |
|---|---|---|---|---|
| VLB | LB | 11 | 48% | 51% |
| VSB | SB | 15 | 49% | 50% |
| VSC | SC | 11 | 48% | 52% |
| VLU | LU | 12 | 54% | 51% |
| FRESH_PC | W | 50 | 50% | 50% |
| STRONG_FRESH_PC | STRONG_W | 24 | 50% | 50% |
| D_V | D | 50 | 50% | 50% |

## The ladder

| Horizon | Setups | With enough first-half calls | 80%+ in the first half | Expected by luck | Held 80%+ |
|---|---|---|---|---|---|
| 1 min | 100 | 99 | 0 | 0.0 | 0 |
| 5 min | 100 | 81 | 0 | 0.1 | 0 |
| 15 min | 100 | 53 | 0 | 0.1 | 0 |
| 30 min | 100 | 30 | 1 | 0.0 | 0 |
| 60 min | 100 | 20 | 0 | 0.0 | 0 |

## Best first-half setups at each horizon (enough calls) and what they did next

| Horizon | Index | Setup | First half | Second half |
|---|---|---|---|---|
| 1 min | NIFTY | VSB, last 60 min -> up | 62% of 104 | 30% of 23 |
| 1 min | BANKNIFTY | VSB, last 1 min -> up | 61% of 127 | 44% of 188 |
| 1 min | BANKNIFTY | VLU, last 15 min -> up | 60% of 106 | 49% of 71 |
| 5 min | BANKNIFTY | VSB, last 1 min -> up | 68% of 25 | 42% of 31 |
| 5 min | BANKNIFTY | VLB, last 5 min -> down | 67% of 24 | 50% of 12 |
| 5 min | NIFTY | VSB, last 5 min -> up | 66% of 32 | 47% of 30 |
| 15 min | BANKNIFTY | VCHURN, last 5 min -> up | 76% of 25 | 53% of 51 |
| 15 min | BANKNIFTY | VCHURN, last 30 min -> up | 69% of 26 | 54% of 52 |
| 15 min | BANKNIFTY | SQUARING, last 5 min -> up | 68% of 31 | 65% of 37 |
| 30 min | BANKNIFTY | BUILDING, last 15 min -> up | 81% of 26 | 51% of 45 |
| 30 min | BANKNIFTY | BUILDING, last 1 min -> up | 68% of 25 | 50% of 48 |
| 30 min | NIFTY | FRESH_PC, last 60 min | 65% of 55 | 50% of 94 |
| 60 min | NIFTY | D_V, last 60 min | 72% of 25 | 45% of 47 |
| 60 min | BANKNIFTY | FRESH_PC, last 1 min | 71% of 34 | 47% of 57 |
| 60 min | BANKNIFTY | D_V, last 1 min | 71% of 34 | 47% of 57 |
