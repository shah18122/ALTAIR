# Inferred participants and abnormality flags: results

Pre-registration: research/oi/HYPOTHESES_FLOWS.md (committed before this run). Code: research/oi/study_flows.py.
Run 2026-12-17 15:06 IST; 2019-02-01 .. 2026-12-15.

**Verdict: No abnormality flag helped option selling (0 of 28): flags are information only.**

Unit: index points per day (both ATM legs, after costs), on the days the rule acts. PBO (CSCV, 16 blocks, 28 trials): 0.77.

| Flag | Rule | Index | Dev n | Dev mean | Holdout n | Holdout mean | t (NW) | Holm p | DSR |
|---|---|---|---|---|---|---|---|---|---|
| A1 | skip | BANKNIFTY | 97 | +1.78 | 61 | +17.80 | +1.04 | 1.00 | 0.20 |
| A1 | only | BANKNIFTY | 97 | -1.78 | 61 | -17.80 | -1.04 | 1.00 | 0.00 |
| A2 | skip | BANKNIFTY | 40 | -44.91 | 37 | +32.05 | +1.40 | 1.00 | 0.43 |
| A2 | only | BANKNIFTY | 40 | +44.91 | 37 | -32.05 | -1.40 | 1.00 | 0.00 |
| A3 | skip | BANKNIFTY | 58 | -5.76 | 62 | +33.80 | +0.79 | 1.00 | 0.08 |
| A3 | only | BANKNIFTY | 58 | +5.76 | 62 | -33.80 | -0.79 | 1.00 | 0.00 |
| A4 | skip | BANKNIFTY | 90 | +4.00 | 51 | -5.85 | -0.50 | 1.00 | 0.03 |
| A4 | only | BANKNIFTY | 90 | -4.00 | 51 | +5.85 | +0.50 | 1.00 | 0.13 |
| A5 | skip | BANKNIFTY | 63 | -22.27 | 64 | +11.40 | +0.74 | 1.00 | 0.12 |
| A5 | only | BANKNIFTY | 63 | +22.27 | 64 | -11.40 | -0.74 | 1.00 | 0.00 |
| A6 | skip | BANKNIFTY | 53 | -7.75 | 49 | +14.37 | +0.71 | 1.00 | 0.18 |
| A6 | only | BANKNIFTY | 53 | +7.75 | 49 | -14.37 | -0.71 | 1.00 | 0.01 |
| A0 | skip | BANKNIFTY | 317 | -15.75 | 252 | +16.09 | +1.21 | 1.00 | 0.00 |
| A0 | only | BANKNIFTY | 317 | +15.75 | 252 | -16.09 | -1.21 | 1.00 | 0.00 |
| A1 | skip | NIFTY | 97 | +0.77 | 61 | -2.12 | -0.43 | 1.00 | 0.02 |
| A1 | only | NIFTY | 97 | -0.77 | 61 | +2.12 | +0.43 | 1.00 | 0.08 |
| A2 | skip | NIFTY | 40 | -11.69 | 37 | +3.22 | +0.37 | 1.00 | 0.15 |
| A2 | only | NIFTY | 40 | +11.69 | 37 | -3.22 | -0.37 | 1.00 | 0.04 |
| A3 | skip | NIFTY | 58 | -1.19 | 62 | -1.62 | -0.10 | 1.00 | 0.04 |
| A3 | only | NIFTY | 58 | +1.19 | 62 | +1.62 | +0.10 | 1.00 | 0.05 |
| A4 | skip | NIFTY | 90 | -1.06 | 51 | -2.30 | -0.24 | 1.00 | 0.04 |
| A4 | only | NIFTY | 90 | +1.06 | 51 | +2.30 | +0.24 | 1.00 | 0.10 |
| A5 | skip | NIFTY | 76 | -0.18 | 62 | -10.70 | -2.21 | 1.00 | 0.00 |
| A5 | only | NIFTY | 76 | +0.18 | 62 | +10.70 | +2.21 | 0.38 | 0.57 |
| A6 | skip | NIFTY | 39 | +5.25 | 41 | -0.25 | -0.03 | 1.00 | 0.08 |
| A6 | only | NIFTY | 39 | -5.25 | 41 | +0.25 | +0.03 | 1.00 | 0.08 |
| A0 | skip | NIFTY | 313 | -1.94 | 258 | -0.69 | -0.15 | 1.00 | 0.00 |
| A0 | only | NIFTY | 313 | +1.94 | 258 | +0.69 | +0.15 | 1.00 | 0.00 |

## How often each flag fires and the straddle on the next day

| Flag | Index | Days flagged | Straddle after flag | Straddle other days |
|---|---|---|---|---|
| A1 | BANKNIFTY | 158 (8%) | -7.96 | +7.56 |
| A2 | BANKNIFTY | 77 (4%) | +7.93 | +6.21 |
| A3 | BANKNIFTY | 120 (6%) | -14.68 | +7.68 |
| A4 | BANKNIFTY | 141 (7%) | -0.43 | +6.81 |
| A5 | BANKNIFTY | 127 (7%) | +5.30 | +6.35 |
| A6 | BANKNIFTY | 102 (5%) | -2.87 | +6.80 |
| A0 | BANKNIFTY | 569 (30%) | +1.65 | +8.23 |
| A1 | NIFTY | 158 (8%) | +0.35 | +4.56 |
| A2 | NIFTY | 77 (4%) | +4.52 | +4.20 |
| A3 | NIFTY | 120 (6%) | +1.41 | +4.40 |
| A4 | NIFTY | 141 (7%) | +1.51 | +4.42 |
| A5 | NIFTY | 138 (7%) | +4.91 | +4.16 |
| A6 | NIFTY | 80 (4%) | -2.43 | +4.50 |
| A0 | NIFTY | 571 (30%) | +1.37 | +5.41 |

## Inferred participants, averages

- Client: intraday share of index options 97%, futures net offset by options 26% on average.
- DII: intraday share of index options -78%, futures net offset by options 39% on average.
- FII: intraday share of index options 98%, futures net offset by options 27% on average.
- Pro: intraday share of index options 99%, futures net offset by options 56% on average.
