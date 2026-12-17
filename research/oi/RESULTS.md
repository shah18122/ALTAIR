# OI positioning study: results

Pre-registration: research/oi/HYPOTHESES.md (committed before this run). Code: research/oi/study.py.
Run on 2026-12-17 14:07 IST. Sessions with signals: 2019-01-01 .. 2026-12-15, NIFTY 1961, BANKNIFTY 1960. Dev to 2022-12-31, holdout from 2023-01-01.

**Verdict: No OI or participant signal passed (0 of 52): information only, never a trade trigger.**

Pass needs all of: dev mean > 0, holdout mean > 0, Holm p < 0.05 over 52 trials, Deflated Sharpe > 0.95.

## Direction: next session open to close

Unit: net log return per trade, after 4 bp. PBO (CSCV, 16 blocks, full period, 26 trials): 0.61.

| Signal | Index | Dev n | Dev mean | Holdout n | Holdout mean | t (NW) | Holm p | DSR | Hit | IC |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | BANKNIFTY | 965 | +8.60 | 972 | -9.59 | -3.42 | 1.00 | 0.00 | 0.469 | -0.063 |
| P2 | BANKNIFTY | 949 | +0.61 | 972 | -2.91 | -1.27 | 1.00 | 0.00 | 0.493 | +0.017 |
| P3 | BANKNIFTY | 965 | +7.00 | 972 | -2.79 | -1.12 | 1.00 | 0.00 | 0.521 | +0.017 |
| P4 | BANKNIFTY | 965 | +0.84 | 972 | -6.54 | -2.55 | 1.00 | 0.00 | 0.484 | -0.047 |
| P5 | BANKNIFTY | 965 | -8.60 | 972 | -0.60 | -0.22 | 1.00 | 0.00 | 0.531 | +0.039 |
| F1 | BANKNIFTY | 389 | +5.66 | 339 | -16.27 | -3.15 | 1.00 | 0.00 | 0.428 | -0.102 |
| O1 | BANKNIFTY | 965 | +7.23 | 970 | -7.76 | -3.20 | 1.00 | 0.00 | 0.455 | -0.055 |
| O2 | BANKNIFTY | 949 | -2.86 | 972 | -0.88 | -0.35 | 1.00 | 0.00 | 0.497 | +0.024 |
| O3 | BANKNIFTY | 965 | -5.38 | 972 | -1.00 | -0.39 | 1.00 | 0.00 | 0.539 | +0.088 |
| O4 | BANKNIFTY | 965 | -6.08 | 972 | -3.23 | -1.29 | 1.00 | 0.00 | 0.498 | +0.041 |
| T1 | BANKNIFTY | 965 | -0.97 | 972 | -7.30 | -2.93 | 1.00 | 0.00 | 0.463 | -0.050 |
| T2 | BANKNIFTY | 965 | -1.79 | 970 | -5.70 | -2.20 | 1.00 | 0.00 | 0.461 | -0.030 |
| C1 | BANKNIFTY | 914 | +5.53 | 927 | -8.58 | -3.57 | 1.00 | 0.00 | 0.466 | -0.045 |
| P1 | NIFTY | 966 | +4.94 | 972 | -7.88 | -3.35 | 1.00 | 0.00 | 0.480 | -0.046 |
| P2 | NIFTY | 950 | +0.59 | 972 | -2.63 | -1.44 | 1.00 | 0.00 | 0.502 | +0.022 |
| P3 | NIFTY | 966 | +2.55 | 972 | -4.09 | -2.02 | 1.00 | 0.00 | 0.491 | +0.017 |
| P4 | NIFTY | 966 | +0.81 | 972 | -5.86 | -2.79 | 1.00 | 0.00 | 0.489 | -0.017 |
| P5 | NIFTY | 966 | -6.02 | 972 | -1.13 | -0.51 | 1.00 | 0.00 | 0.511 | +0.038 |
| F1 | NIFTY | 371 | -0.03 | 345 | -12.80 | -3.63 | 1.00 | 0.00 | 0.412 | -0.092 |
| O1 | NIFTY | 965 | -2.67 | 972 | -7.30 | -3.32 | 1.00 | 0.00 | 0.484 | -0.039 |
| O2 | NIFTY | 950 | -2.33 | 972 | -3.21 | -1.53 | 1.00 | 0.00 | 0.493 | +0.003 |
| O3 | NIFTY | 966 | +0.47 | 972 | -0.87 | -0.42 | 1.00 | 0.00 | 0.542 | +0.055 |
| O4 | NIFTY | 966 | -3.56 | 972 | -5.18 | -2.53 | 1.00 | 0.00 | 0.488 | -0.025 |
| T1 | NIFTY | 965 | -7.62 | 972 | -5.60 | -2.64 | 1.00 | 0.00 | 0.474 | -0.010 |
| T2 | NIFTY | 966 | -7.24 | 972 | -4.92 | -2.45 | 1.00 | 0.00 | 0.478 | -0.027 |
| C1 | NIFTY | 922 | -1.64 | 937 | -5.80 | -2.58 | 1.00 | 0.00 | 0.485 | -0.020 |

Direction means are in basis points.

## Option selling: which side (real NSE ATM option prices, next session open to close)

Unit: side edge in index points per day, chosen leg minus both-leg average. PBO (CSCV, 16 blocks, full period, 26 trials): 0.64.

| Signal | Index | Dev n | Dev mean | Holdout n | Holdout mean | t (NW) | Holm p | DSR |
|---|---|---|---|---|---|---|---|---|
| P1 | BANKNIFTY | 958 | +13.43 | 966 | -6.50 | -0.92 | 1.00 | 0.00 |
| P2 | BANKNIFTY | 942 | +8.58 | 966 | +4.33 | +0.71 | 1.00 | 0.04 |
| P3 | BANKNIFTY | 958 | +10.74 | 966 | +6.21 | +0.95 | 1.00 | 0.07 |
| P4 | BANKNIFTY | 958 | +5.33 | 966 | -2.98 | -0.46 | 1.00 | 0.00 |
| P5 | BANKNIFTY | 958 | -4.45 | 966 | +5.02 | +0.74 | 1.00 | 0.04 |
| F1 | BANKNIFTY | 386 | +15.44 | 337 | -23.53 | -1.84 | 1.00 | 0.00 |
| O1 | BANKNIFTY | 958 | +13.35 | 964 | -8.39 | -1.32 | 1.00 | 0.00 |
| O2 | BANKNIFTY | 942 | +0.90 | 966 | +11.97 | +1.84 | 1.00 | 0.26 |
| O3 | BANKNIFTY | 958 | -1.62 | 966 | -0.10 | -0.01 | 1.00 | 0.01 |
| O4 | BANKNIFTY | 958 | -4.56 | 966 | -2.60 | -0.40 | 1.00 | 0.00 |
| T1 | BANKNIFTY | 958 | +4.05 | 966 | -4.12 | -0.61 | 1.00 | 0.00 |
| T2 | BANKNIFTY | 958 | +2.58 | 965 | -0.17 | -0.02 | 1.00 | 0.01 |
| C1 | BANKNIFTY | 907 | +10.00 | 922 | -9.41 | -1.45 | 1.00 | 0.00 |
| P1 | NIFTY | 960 | +5.12 | 966 | -3.81 | -1.43 | 1.00 | 0.00 |
| P2 | NIFTY | 944 | +2.84 | 966 | +1.55 | +0.73 | 1.00 | 0.03 |
| P3 | NIFTY | 960 | +4.10 | 966 | -0.47 | -0.19 | 1.00 | 0.00 |
| P4 | NIFTY | 960 | +3.01 | 966 | -1.68 | -0.69 | 1.00 | 0.00 |
| P5 | NIFTY | 960 | -1.08 | 966 | +3.01 | +1.19 | 1.00 | 0.11 |
| F1 | NIFTY | 368 | +4.16 | 342 | -7.41 | -1.88 | 1.00 | 0.00 |
| O1 | NIFTY | 959 | +0.73 | 966 | -3.14 | -1.22 | 1.00 | 0.00 |
| O2 | NIFTY | 944 | -0.15 | 966 | +1.07 | +0.44 | 1.00 | 0.02 |
| O3 | NIFTY | 960 | +1.91 | 966 | +0.95 | +0.37 | 1.00 | 0.02 |
| O4 | NIFTY | 960 | -0.64 | 966 | -2.68 | -1.12 | 1.00 | 0.00 |
| T1 | NIFTY | 959 | -0.95 | 966 | -0.94 | -0.37 | 1.00 | 0.00 |
| T2 | NIFTY | 960 | -1.06 | 966 | -0.20 | -0.09 | 1.00 | 0.01 |
| C1 | NIFTY | 917 | +2.19 | 931 | -2.37 | -0.90 | 1.00 | 0.00 |

## Context

- BANKNIFTY: selling both ATM legs open to close averaged +3.19 points per leg after costs over 1947 sessions (dev +4.16, holdout +2.21).
- NIFTY: selling both ATM legs open to close averaged +2.09 points per leg after costs over 1949 sessions (dev +1.51, holdout +2.67).

Per-day signals, returns and option legs: results/signals_daily.csv.gz; every trial: results/trials.csv.
