# Live OI direction forecast: result

Pre-registration: research/oi/HYPOTHESES_LIVE.md (fixed before this run). Data: 17 recorded FYERS sessions (2026-11-04 to 2026-12-18), forecasts at 09:45, 10:15, ..., 14:45 for the next 30 minutes.

**Verdict: D does not pass: information only, not a signal.**

| Index | Rule | Calls | Right | p (one-sided) | Holm p | Nov | Dec |
|---|---|---|---|---|---|---|---|
| NIFTY | D = sign(F + W) | 130 | 52% | 0.331 | 0.331 | 52% | 52% |
| BANKNIFTY | D = sign(F + W) | 141 | 56% | 0.089 | 0.178 | 60% | 53% |
| NIFTY | F futures build-up | 104 | 55% | 0.189 | - | 54% | 55% |
| BANKNIFTY | F futures build-up | 79 | 54% | 0.250 | - | 57% | 53% |
| NIFTY | W put minus call OI | 164 | 51% | 0.469 | - | 48% | 52% |
| BANKNIFTY | W put minus call OI | 164 | 57% | 0.036 | - | 63% | 54% |
| NIFTY | momentum (baseline) | 164 | 51% | 0.407 | - | 60% | 46% |
| BANKNIFTY | momentum (baseline) | 164 | 48% | 0.759 | - | 52% | 45% |
| NIFTY | always up (baseline) | 168 | 54% | 0.158 | - | 60% | 50% |
| BANKNIFTY | always up (baseline) | 168 | 56% | 0.071 | - | 65% | 50% |

A coin is right 50% of the time. D passes only with Holm p < 0.05 and above 50% in November and in December.
Every live forecast is also logged and scored (data/research/oi/live/forecasts.csv); the OI live tab shows both.
