# The 30-minute direction call on FYERS's OI history: results

Pre-registered in HYPOTHESES_LIVE.md (addendum of 2026-12-22, before this data was read). FYERS history with open interest: the stitched near-month future and the options still listed on 2026-12-22. The 19 days already used are left out.

**Verdict: no test passes.**

Test A (futures half): 228 sessions, 2025-12-22 to 2026-12-04. Test B (whole call): 78 sessions, 2026-08-03 to 2026-12-04.

| Test | Index | Rule | Days | Calls | Right | Always up or down | p | Holm p | 1st half | 2nd half | Points per call |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | NIFTY | futures half F | 220 | 1263 | 47.8% | 51.9% | 0.942 | 1.000 | 47.8% | 47.9% | -0.3 |
| A | BANKNIFTY | futures half F | 218 | 1246 | 49.4% | 50.2% | 0.665 | 1.000 | 47.8% | 51.2% | +3.1 |
| B | NIFTY | whole call D = sign(F + W) | 62 | 487 | 49.1% | 50.7% | 0.675 | 1.000 | 44.3% | 52.5% | -0.6 |
| B | BANKNIFTY | whole call D = sign(F + W) | 69 | 487 | 52.0% | 50.7% | 0.207 | 0.829 | 53.1% | 51.3% | +8.4 |
| A | NIFTY | momentum (baseline) | 228 | 2504 | 50.2% | 51.6% | 0.429 | - | 49.2% | 51.2% | +0.8 |
| A | BANKNIFTY | momentum (baseline) | 228 | 2503 | 49.5% | 51.8% | 0.684 | - | 50.5% | 48.6% | +2.3 |
| A | NIFTY | always up (baseline) | 228 | 2506 | 48.4% | 51.6% | 0.943 | - | 47.7% | 49.2% | -0.8 |
| A | BANKNIFTY | always up (baseline) | 228 | 2504 | 48.2% | 51.8% | 0.962 | - | 47.7% | 48.8% | +0.1 |
| B | NIFTY | futures half F | 75 | 439 | 48.3% | 52.4% | 0.777 | - | 45.5% | 51.8% | +0.7 |
| B | BANKNIFTY | futures half F | 76 | 418 | 51.7% | 52.6% | 0.262 | - | 48.7% | 55.3% | +9.0 |
| B | NIFTY | options half W | 63 | 622 | 49.8% | 50.8% | 0.548 | - | 46.9% | 52.2% | -1.1 |
| B | BANKNIFTY | options half W | 72 | 623 | 51.5% | 50.6% | 0.235 | - | 51.9% | 51.3% | +5.1 |
| B | NIFTY | momentum (baseline) | 78 | 854 | 52.8% | 51.4% | 0.054 | - | 50.1% | 55.5% | +2.9 |
| B | BANKNIFTY | momentum (baseline) | 78 | 857 | 48.7% | 52.7% | 0.794 | - | 46.4% | 50.9% | +3.3 |
| B | NIFTY | always up (baseline) | 78 | 856 | 48.6% | 51.4% | 0.804 | - | 45.9% | 51.3% | -0.8 |
| B | BANKNIFTY | always up (baseline) | 78 | 857 | 47.3% | 52.7% | 0.949 | - | 44.1% | 50.5% | -0.9 |

## Selling an option on the call (one lot, 30 minutes)

Up call: the ATM put sold; down call: the ATM call sold; bought back 30 minutes later. Rupees.

| Index | Trades | Gross | Net | Net per trade | 1st half | 2nd half | Without the call (half put, half call) | Right | Right needed to break even |
|---|---|---|---|---|---|---|---|---|---|
| NIFTY | 307 | 23,527 | -62,360 | -203 | -43,985 | -18,375 | -71,573 | 51.8% | 63.2% |
| BANKNIFTY | 248 | 66,660 | -16,153 | -65 | -24,372 | 8,219 | -94,517 | 52.4% | 55.2% |

## Does FYERS's history give the same readings as the recorder

The first test's days, where the option contract is the same:

| Index | Reading | Calls | Same |
|---|---|---|---|
| NIFTY | F | 160 | 93.1% |
| NIFTY | W | 33 | 100.0% |
| NIFTY | D | 33 | 93.9% |
| BANKNIFTY | F | 160 | 93.1% |
| BANKNIFTY | W | 99 | 100.0% |
| BANKNIFTY | D | 99 | 92.9% |

Every call: altair-data fyers_oi/calls/live_fyers_calls.csv.gz (the script writes it to results/).
