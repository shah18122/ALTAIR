# Option-selling trade ideas by days to expiry: results

Addendum 3 of HYPOTHESES_TRADES.md, pushed before the first run. The official open, the price the daily-file backtest sells at, against what a sale at 09:16 gets, apart for 0-1 and 2 or more sessions left to expiry. Rs lakh for one lot unless said; dev = 2019-22, holdout = 2023 to 2026-12-24. Not blind: this holdout has been looked at many times. The live log is the fresh evidence.

- **NIFTY: shown.** Sell the 1-sd strangle at the open, buy back at the close; stop each leg at 2x its price; not on expiry day or the day before. At twice its slips: dev +1.18, holdout +1.02 over 563 trades (NW t 2.83, one-sided p 0.002). At its measured slips: holdout +1.12, 65% won, worst -13,826, max drawdown -20,878, t 3.15. On the daily files without them: +1.22.
- **BANKNIFTY: no trade.** The best rule in dev fails the holdout: Sell the 1-sd strangle at the open, hold to expiry; stop each leg at 2x its price. At twice its slips: dev +0.89, holdout +0.39 over 53 trades (NW t 0.57, one-sided p 0.285). At its measured slips: holdout +0.56, 48% won, worst -23,055, max drawdown -33,980, t 0.78. On the daily files without them: +0.75.
- The tab's idea until now, NIFTY ATM straddle every day: holdout +6.25 on the daily files, +2.02 at the measured slips, -2.24 at twice them.
- The tab's idea until now, BANKNIFTY 1-sd strangle every day: holdout +2.56 on the daily files, -0.47 at the measured slips, -3.80 at twice them.

## NIFTY: the pick by year and with worse entries

Net at the measured slips, Rs for one lot.

| 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|
| -1,440 | 8,296 | 36,304 | 83,205 | 41,824 | 11,534 | 34,110 | 25,360 |

Holdout, Rs lakh, with every entry lower again than measured by: 0% +1.12, 1% +0.90, 2% +0.69, 3% +0.48, 5% -0.06. The first minute's mean is known to about one standard error of the table below, so this is the risk that counts.

On the 16 FYERS days it trades: net 12,210, 12 won (daily files, same days: 10,508).

## The first minute

Mean over the FYERS days with every leg. *Put back* = the 09:16 price at the index level of the opening prints; *plain* = the 09:16 price itself. Both as a loss against the official open (minus = 09:16 was dearer). *Charged* = put back plus the spread over the costs' 0.25%, floored at 0; the rules below pay twice that.

| index | structure | sessions left | days | put back (s.e.) | plain (s.e.) | days dearer at the open | charged | stops | stop slip |
|---|---|---|---|---|---|---|---|---|---|
| NIFTY | ATM straddle | 0-1 | 7 | 7.0% (4.2%) | 4.0% (4.6%) | 5 | 7.0% | 5 | 2.8% |
| NIFTY | ATM straddle | 2+ | 16 | -0.7% (1.4%) | -0.8% (1.5%) | 9 | 0.0% | 3 | 1.1% |
| NIFTY | 1-sd strangle | 0-1 | 7 | 25.5% (10.1%) | 23.2% (11.1%) | 6 | 26.0% | 5 | 10.7% |
| NIFTY | 1-sd strangle | 2+ | 16 | -0.4% (3.5%) | -0.3% (3.5%) | 8 | 0.0% | 4 | 1.1% |
| NIFTY | strangle at the biggest OI walls | 0-1 | 6 | 1.3% (9.0%) | 14.8% (13.3%) | 3 | 1.7% | 3 | 4.2% |
| NIFTY | strangle at the biggest OI walls | 2+ | 15 | -8.6% (5.8%) | -18.1% (10.8%) | 5 | 0.0% | 4 | 1.1% |
| NIFTY | ATM put | 0-1 | 7 | 8.6% (4.0%) | -7.0% (11.8%) | 5 | 8.6% | 3 | 4.2% |
| NIFTY | ATM put | 2+ | 16 | -0.8% (1.3%) | -5.9% (5.9%) | 9 | 0.0% | 1 | 1.1% |
| NIFTY | ATM call | 0-1 | 7 | 4.8% (5.1%) | 16.7% (8.3%) | 5 | 4.8% | 2 | 4.2% |
| NIFTY | ATM call | 2+ | 16 | -0.6% (1.6%) | 0.3% (5.1%) | 8 | 0.0% | 2 | 1.1% |
| BANKNIFTY | ATM straddle | 0-1 | 1 | -0.8% (-) | -0.4% (-) | 0 | 7.6% (from NIFTY) | 1 | 3.1% |
| BANKNIFTY | ATM straddle | 2+ | 24 | 1.1% (1.1%) | 1.3% (1.1%) | 15 | 1.6% | 4 | 0.9% |
| BANKNIFTY | 1-sd strangle | 0-1 | 0 | - | - | - | 26.0% (from NIFTY) | 0 | 3.1% |
| BANKNIFTY | 1-sd strangle | 2+ | 29 | 1.9% (1.2%) | 2.3% (1.2%) | 17 | 2.5% | 5 | 0.9% |
| BANKNIFTY | strangle at the biggest OI walls | 0-1 | 0 | - | - | - | 1.8% (from NIFTY) | 0 | 3.1% |
| BANKNIFTY | strangle at the biggest OI walls | 2+ | 23 | -0.2% (2.0%) | 4.0% (2.0%) | 14 | 0.6% | 4 | 0.9% |
| BANKNIFTY | ATM put | 0-1 | 1 | -0.9% (-) | -11.5% (-) | 0 | 9.2% (from NIFTY) | 0 | 3.1% |
| BANKNIFTY | ATM put | 2+ | 24 | 0.5% (1.3%) | -4.3% (3.6%) | 12 | 1.0% | 1 | 0.9% |
| BANKNIFTY | ATM call | 0-1 | 1 | -0.7% (-) | 8.7% (-) | 0 | 5.4% (from NIFTY) | 1 | 3.1% |
| BANKNIFTY | ATM call | 2+ | 24 | 1.6% (1.0%) | 4.1% (2.8%) | 15 | 2.1% | 3 | 0.9% |

## NIFTY: every rule

Holdout net without slips, at the plain 09:16 price, at the measured slips and at twice them; the pick is made on dev at twice.

| rule | stop | hold | days | trades | no slips | plain | measured (t) | twice (t) | won | dev at twice | dev Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1-sd strangle | 2x | 1 | 2+ left | 563 | +1.22 | +1.12 | +1.12 (3.1) | +1.02 (2.8) | 64% | +1.18 | 1.37 |
| strangle at the biggest OI walls | 2x | E | all | 212 | +0.12 | +0.03 | +0.05 (0.3) | -0.02 (0.1) | 62% | +2.02 | 1.18 |
| 1-sd strangle | 2x | E | all | 220 | +1.73 | +1.54 | +1.54 (3.2) | +1.12 (2.1) | 57% | +1.27 | 1.08 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | E | all | 303 | +2.92 | +2.63 | +2.59 (1.7) | +1.81 (1.1) | 53% | +2.85 | 0.99 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | 2+ left | 187 | +0.50 | +0.29 | +0.32 (1.2) | +0.15 (0.5) | 56% | +0.57 | 0.94 |
| ATM put | none | E | all | 207 | +0.31 | +0.31 | +0.31 (0.3) | +0.31 (0.3) | 65% | +3.04 | 0.84 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | E | all | 207 | -0.50 | -0.50 | -0.50 (-0.3) | -0.50 (-0.3) | 64% | +2.48 | 0.59 |
| strangle at the biggest OI walls | none | E | all | 207 | +0.84 | +0.84 | +0.84 (0.7) | +0.84 (0.7) | 85% | +1.63 | 0.57 |
| 1-sd strangle | none | E | all | 207 | +0.96 | +0.96 | +0.96 (0.7) | +0.96 (0.7) | 75% | +1.48 | 0.48 |
| ATM straddle | 2x | E | all | 210 | +4.32 | +3.95 | +3.95 (2.7) | +3.52 (2.4) | 59% | +1.42 | 0.47 |
| 1-sd strangle | none | 1 | 2+ left | 563 | +1.06 | +1.06 | +1.06 (2.1) | +1.05 (2.0) | 72% | +0.80 | 0.44 |
| ATM straddle | none | E | all | 207 | +1.65 | +1.65 | +1.65 (0.6) | +1.65 (0.6) | 61% | +2.00 | 0.41 |
| ATM call | 2x | 1 | 2+ left | 563 | +1.76 | +1.49 | +1.66 (1.5) | +1.56 (1.4) | 59% | +0.61 | 0.35 |
| ATM put | 2x | E | all | 323 | +0.89 | +0.53 | +0.31 (0.3) | -0.24 (0.0) | 50% | +0.79 | 0.28 |
| strangle at the biggest OI walls | none | 1 | all | 978 | +0.89 | -0.13 | +0.77 (1.3) | +0.65 (1.1) | 64% | +0.50 | 0.27 |
| 1-sd strangle, only when IV >= RV | none | E | all | 98 | +1.76 | +1.46 | +1.46 (1.5) | +1.17 (1.2) | 86% | +0.51 | 0.25 |
| 1-sd strangle, only when IV >= RV | none | 1 | 2+ left | 187 | +0.35 | +0.20 | +0.22 (0.4) | +0.09 (0.1) | 67% | +0.30 | 0.18 |
| ATM straddle, only when IV >= RV | 2x | E | all | 98 | +3.21 | +2.66 | +2.65 (2.2) | +1.87 (1.5) | 55% | +0.65 | 0.16 |
| ATM straddle, only when IV >= RV | none | E | all | 98 | +4.35 | +4.12 | +4.08 (2.3) | +3.81 (2.1) | 64% | +0.40 | 0.08 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | 1 | 2+ left | 563 | +1.03 | +0.92 | +0.92 (1.0) | +0.81 (0.9) | 59% | +0.24 | 0.08 |
| 1-sd strangle, only when IV >= RV | 2x | E | all | 109 | +0.96 | +0.40 | +0.38 (0.9) | -0.04 (-0.1) | 39% | +0.13 | 0.07 |
| strangle at the biggest OI walls | 2x | 1 | all | 978 | +0.70 | -0.68 | +0.39 (0.7) | +0.07 (0.1) | 54% | +0.26 | 0.07 |
| ATM straddle | 2x | 1 | 2+ left | 563 | +1.73 | +1.47 | +1.47 (1.7) | +1.21 (1.4) | 61% | +0.37 | 0.05 |
| ATM straddle, only when IV >= RV | 2x | 1 | 2+ left | 187 | +1.28 | +1.18 | +1.18 (2.2) | +1.07 (2.0) | 63% | +0.17 | 0.01 |
| ATM put | none | 1 | 2+ left | 563 | -0.05 | -0.05 | -0.05 (0.0) | -0.05 (0.0) | 60% | +0.18 | -0.01 |
| ATM straddle, only when IV >= RV | none | 1 | 2+ left | 187 | +0.92 | +0.92 | +0.92 (1.1) | +0.92 (1.1) | 68% | -0.00 | -0.07 |
| ATM call | 2x | 1 | all | 978 | +4.87 | +0.37 | +3.23 (2.2) | +1.68 (1.1) | 58% | +0.01 | -0.09 |
| ATM call | none | 1 | all | 978 | +4.52 | +0.57 | +3.42 (2.1) | +2.33 (1.4) | 61% | +0.04 | -0.09 |
| strangle at the biggest OI walls | none | 1 | 2+ left | 563 | +0.36 | +0.35 | +0.35 (0.9) | +0.35 (0.9) | 58% | -0.09 | -0.11 |
| ATM call | 2x | E | all | 284 | +4.82 | +4.12 | +4.54 (2.7) | +4.18 (2.4) | 57% | -0.01 | -0.11 |
| ATM call | none | 1 | 2+ left | 563 | +1.83 | +1.66 | +1.83 (1.6) | +1.83 (1.6) | 60% | -0.27 | -0.15 |
| ATM straddle | none | 1 | 2+ left | 563 | +1.77 | +1.77 | +1.77 (1.8) | +1.77 (1.8) | 66% | -0.09 | -0.21 |
| strangle at the biggest OI walls | 2x | 1 | 2+ left | 563 | +0.17 | +0.11 | +0.11 (0.3) | +0.06 (0.1) | 54% | -0.12 | -0.23 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | 1 | 2+ left | 563 | +0.56 | +0.56 | +0.56 (0.5) | +0.56 (0.5) | 60% | -0.40 | -0.27 |
| ATM put | 2x | 1 | 2+ left | 563 | -0.03 | -0.19 | -0.19 (-0.1) | -0.34 (-0.3) | 59% | -0.24 | -0.27 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | all | 326 | +1.52 | -0.58 | -0.60 (-1.9) | -1.28 (-4.2) | 32% | -0.03 | -0.37 |
| ATM call | none | E | all | 207 | +1.33 | +1.26 | +1.33 (0.4) | +1.33 (0.4) | 66% | -1.04 | -0.44 |
| ATM put | none | 1 | all | 978 | +1.08 | +1.08 | -0.86 (-0.5) | -2.80 (-1.7) | 59% | -2.11 | -0.66 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | 1 | all | 977 | +3.18 | +3.18 | +1.39 (1.1) | -0.40 (-0.1) | 60% | -1.90 | -0.70 |
| ATM straddle, only when IV >= RV | none | 1 | all | 326 | +4.10 | +2.42 | +2.11 (1.8) | +0.13 (0.1) | 61% | -1.11 | -0.70 |
| 1-sd strangle, only when IV >= RV | none | 1 | all | 326 | +1.49 | -0.12 | -0.13 (-0.3) | -1.75 (-2.9) | 58% | -0.51 | -0.80 |
| ATM straddle, only when IV >= RV | 2x | 1 | all | 326 | +4.67 | +2.17 | +2.04 (2.6) | -0.92 (-1.1) | 52% | -1.25 | -0.83 |
| ATM straddle | none | 1 | all | 978 | +5.60 | +3.79 | +2.45 (1.7) | -0.71 (-0.6) | 59% | -2.20 | -0.93 |
| 1-sd strangle | none | 1 | all | 978 | +3.15 | +0.74 | +0.51 (0.7) | -2.14 (-3.0) | 62% | -0.99 | -0.97 |
| ATM put | 2x | 1 | all | 978 | +1.38 | +0.68 | -1.71 (-1.2) | -4.29 (-3.1) | 53% | -3.10 | -1.09 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | 1 | all | 977 | +3.01 | +2.43 | +0.06 (0.1) | -2.31 (-1.7) | 54% | -3.09 | -1.19 |
| ATM straddle | 2x | 1 | all | 978 | +6.25 | +3.46 | +2.02 (1.6) | -2.24 (-2.2) | 52% | -2.73 | -1.24 |
| 1-sd strangle | 2x | 1 | all | 978 | +2.89 | -0.61 | -0.91 (-2.1) | -6.49 (-12.9) | 37% | -4.71 | -4.86 |

## BANKNIFTY: every rule

Holdout net without slips, at the plain 09:16 price, at the measured slips and at twice them; the pick is made on dev at twice.

| rule | stop | hold | days | trades | no slips | plain | measured (t) | twice (t) | won | dev at twice | dev Sharpe |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1-sd strangle | 2x | E | all | 53 | +0.75 | +0.55 | +0.56 (0.8) | +0.39 (0.6) | 47% | +0.89 | 0.65 |
| ATM straddle, only when IV >= RV | 2x | E | all | 33 | -0.59 | -1.38 | -1.37 (-0.7) | -1.59 (-0.8) | 61% | +0.98 | 0.40 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | E | all | 88 | -1.07 | -1.72 | -1.76 (-0.7) | -2.68 (-1.1) | 45% | +1.27 | 0.37 |
| ATM straddle | 2x | E | all | 53 | +0.23 | -1.42 | -1.41 (-0.7) | -2.34 (-1.0) | 51% | +1.50 | 0.37 |
| 1-sd strangle, only when IV >= RV | 2x | E | all | 33 | +0.36 | +0.17 | +0.25 (0.5) | +0.12 (0.3) | 58% | +0.11 | 0.15 |
| ATM put | none | E | all | 46 | -1.01 | -1.07 | -1.11 (-0.2) | -1.21 (-0.2) | 72% | +0.07 | 0.12 |
| ATM put | 2x | E | all | 81 | -0.60 | -0.77 | -0.71 (-0.1) | -1.04 (-0.3) | 47% | -0.30 | 0.01 |
| strangle at the biggest OI walls | 2x | E | all | 52 | +2.90 | +1.55 | +2.80 (1.9) | +2.19 (1.5) | 63% | +0.31 | 0.00 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | 1 | 2+ left | 883 | +1.81 | +0.86 | +0.24 (0.1) | -1.33 (-0.8) | 52% | -1.81 | -0.32 |
| ATM straddle, only when IV >= RV | none | E | all | 30 | -2.00 | -2.27 | -2.25 (-0.7) | -2.49 (-0.8) | 63% | -2.68 | -0.33 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | 1 | 2+ left | 883 | +1.71 | +0.70 | +0.11 (0.1) | -1.49 (-0.9) | 52% | -1.76 | -0.34 |
| ATM call | 2x | E | all | 86 | +0.20 | -1.77 | -1.17 (-0.6) | -1.94 (-1.0) | 50% | -1.34 | -0.43 |
| 1-sd strangle, only when IV >= RV | none | E | all | 30 | -2.19 | -2.28 | -2.26 (-0.9) | -2.33 (-0.9) | 80% | -2.23 | -0.44 |
| ATM straddle | none | E | all | 46 | -3.35 | -3.79 | -3.74 (-0.9) | -4.13 (-1.0) | 59% | -3.45 | -0.48 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | E | all | 46 | -5.73 | -5.80 | -5.85 (-1.3) | -5.96 (-1.3) | 61% | -3.15 | -0.54 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | 2x | 1 | all | 977 | +3.28 | +2.07 | +0.68 (0.4) | -1.51 (-0.9) | 53% | -2.29 | -0.55 |
| strangle at the biggest OI walls | none | E | all | 46 | -2.14 | -2.64 | -2.20 (-0.5) | -2.26 (-0.6) | 67% | -3.54 | -0.58 |
| 1-sd strangle | none | E | all | 46 | -3.21 | -3.37 | -3.35 (-1.0) | -3.50 (-1.0) | 72% | -2.87 | -0.58 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | 2+ left | 265 | +1.09 | +0.46 | +0.58 (1.8) | +0.18 (0.6) | 60% | -0.35 | -0.59 |
| 1-sd strangle, only when IV >= RV | none | 1 | 2+ left | 265 | +1.04 | +0.50 | +0.63 (1.7) | +0.21 (0.7) | 62% | -0.51 | -0.60 |
| ATM call | none | E | all | 46 | -2.34 | -2.99 | -2.64 (-0.9) | -2.93 (-0.9) | 65% | -3.16 | -0.60 |
| ATM put | none | 1 | all | 978 | +1.94 | +1.06 | -0.15 (-0.1) | -2.24 (-1.1) | 56% | -2.67 | -0.62 |
| ATM put | none | 1 | 2+ left | 884 | +2.94 | +2.09 | +1.40 (0.8) | -0.13 (-0.1) | 55% | -2.40 | -0.66 |
| ATM put if EMA 9 > EMA 21, else ATM call (out) | none | 1 | all | 977 | +2.89 | +1.90 | +0.76 (0.5) | -1.36 (-0.7) | 54% | -2.91 | -0.66 |
| 1-sd strangle, only when IV >= RV | none | 1 | all | 297 | +0.76 | -0.21 | -0.09 (0.1) | -0.93 (-1.0) | 61% | -0.79 | -0.85 |
| ATM put | 2x | 1 | all | 978 | +2.94 | +1.77 | +0.36 (0.2) | -1.82 (-1.0) | 54% | -3.83 | -0.88 |
| ATM put | 2x | 1 | 2+ left | 884 | +2.77 | +1.81 | +1.18 (0.7) | -0.53 (-0.3) | 55% | -3.41 | -0.91 |
| 1-sd strangle, only when IV >= RV | 2x | 1 | all | 297 | +1.39 | +0.13 | +0.25 (0.8) | -0.20 (-0.5) | 54% | -0.60 | -0.94 |
| strangle at the biggest OI walls | none | 1 | all | 978 | +0.86 | -5.43 | +0.09 (0.3) | -0.69 (-0.4) | 61% | -2.52 | -1.03 |
| strangle at the biggest OI walls | 2x | 1 | all | 978 | +1.67 | -4.74 | +0.79 (0.9) | -0.14 (0.1) | 58% | -2.36 | -1.04 |
| strangle at the biggest OI walls | 2x | 1 | 2+ left | 884 | +1.25 | -4.75 | +0.43 (0.6) | -0.40 (-0.2) | 58% | -2.55 | -1.15 |
| strangle at the biggest OI walls | none | 1 | 2+ left | 884 | +0.87 | -5.13 | +0.13 (0.3) | -0.61 (-0.4) | 59% | -2.73 | -1.16 |
| ATM straddle, only when IV >= RV | none | 1 | 2+ left | 273 | +1.49 | -0.66 | -0.45 (-0.6) | -2.39 (-2.8) | 48% | -2.08 | -1.51 |
| ATM straddle, only when IV >= RV | none | 1 | all | 305 | +1.27 | -1.39 | -1.26 (-0.9) | -3.80 (-2.8) | 49% | -2.54 | -1.68 |
| ATM straddle, only when IV >= RV | 2x | 1 | all | 305 | +2.34 | -0.31 | -0.21 (-0.2) | -2.99 (-3.7) | 48% | -2.35 | -1.70 |
| ATM straddle, only when IV >= RV | 2x | 1 | 2+ left | 273 | +1.37 | -0.72 | -0.53 (-0.8) | -2.45 (-3.4) | 48% | -2.19 | -1.70 |
| ATM call | 2x | 1 | 2+ left | 884 | -0.05 | -8.81 | -4.12 (-2.3) | -8.22 (-4.5) | 47% | -7.00 | -1.75 |
| ATM call | none | 1 | 2+ left | 884 | -0.11 | -8.98 | -4.19 (-2.3) | -8.28 (-4.5) | 47% | -7.61 | -1.80 |
| ATM call | 2x | 1 | all | 978 | +1.79 | -8.48 | -2.65 (-1.4) | -7.45 (-4.0) | 49% | -7.48 | -1.84 |
| ATM call | none | 1 | all | 978 | +1.31 | -8.73 | -3.14 (-1.6) | -7.59 (-3.8) | 49% | -8.38 | -1.91 |
| 1-sd strangle | none | 1 | 2+ left | 861 | +1.47 | -0.72 | -0.44 (-0.7) | -2.36 (-3.9) | 53% | -3.61 | -2.18 |
| 1-sd strangle | 2x | 1 | 2+ left | 861 | +1.85 | -0.40 | -0.15 (-0.3) | -2.14 (-4.1) | 51% | -2.86 | -2.50 |
| 1-sd strangle | none | 1 | all | 955 | +1.54 | -1.34 | -1.13 (-1.1) | -3.79 (-4.1) | 53% | -4.58 | -2.52 |
| ATM straddle | none | 1 | all | 978 | +3.26 | -3.57 | -3.29 (-2.1) | -9.84 (-6.2) | 46% | -11.31 | -3.68 |
| 1-sd strangle | 2x | 1 | all | 955 | +2.56 | -0.68 | -0.47 (-0.9) | -3.80 (-7.0) | 46% | -4.59 | -3.80 |
| ATM straddle | none | 1 | 2+ left | 884 | +2.83 | -3.41 | -2.75 (-2.6) | -8.34 (-7.4) | 45% | -10.23 | -3.80 |
| ATM straddle | 2x | 1 | 2+ left | 884 | +2.72 | -3.63 | -2.99 (-3.0) | -8.61 (-8.2) | 45% | -10.68 | -4.02 |
| ATM straddle | 2x | 1 | all | 978 | +4.73 | -2.58 | -2.48 (-2.3) | -9.45 (-8.3) | 45% | -11.63 | -4.06 |

Every rule: results/trades_left.csv. Every FYERS day: results/trade_fills.csv.
