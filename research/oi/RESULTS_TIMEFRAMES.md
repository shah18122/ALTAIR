# Option selling across holding periods, with and without OI: results

Pre-registered in HYPOTHESES_TIMEFRAMES.md (pushed before each run). NIFTY weekly and BANKNIFTY monthly, decided on the evening of t, sold at the open of t+1, one lot (NIFTY 65, BANKNIFTY 30), evenings 2019-02-01 .. 2026-12-16; dev to 2022-12-31, holdout after. Rupees per lot; gross = before costs, net = after costs (research/s1_straddle 2026 rates). Daily files: hold 1 is the open to the close of the same session, with nothing in between; a hold ends early at expiry (intrinsic value).

- **Run A (pre-registered): strikes fixed at the close of t: 0 of 290 pass** (PBO 0.55); OI adds value in 0 of 250 comparisons.
- **Variant B (added after run A): strikes picked at the open of t+1: 0 of 290 pass** (PBO 0.19); OI adds value in 0 of 250 comparisons.

Pass = net mean > 0 in dev and holdout, holdout Newey-West p < 0.05 after Holm over 290, Deflated Sharpe >= 0.95, PBO < 0.5. Variant B was added after seeing run A, so a pass there would be a lead for a paper trial, not proof.

## Run A (pre-registered): strikes fixed at the close of t

Sell every day: gross / net, Rs lakh per lot, 2019-02 .. 2026-12. Hold = sessions counted from the entry session; E = to expiry.

| NIFTY | hold 1 | hold 2 | hold 3 | hold 5 | hold E | 2023 on, net (hold 1..E) |
|---|---|---|---|---|---|---|
| straddle always | +3.67 / +0.07 | +1.93 / -0.04 | +2.46 / +1.09 | +0.27 / -0.27 | +0.25 / -0.30 | -0.01 +0.88 +1.36 -1.20 -1.20 |
| strangle always | +4.99 / +2.68 | +3.18 / +1.95 | +3.97 / +3.13 | +1.18 / +0.89 | +1.17 / +0.88 | +1.62 +1.58 +1.77 +0.45 +0.45 |
| put always | +0.66 / -1.11 | +0.68 / -0.28 | +2.88 / +2.21 | +2.03 / +1.75 | +2.02 / +1.75 | -1.38 -0.98 +0.62 -0.85 -0.85 |
| call always | +3.00 / +1.19 | +1.25 / +0.25 | -0.43 / -1.12 | -1.76 / -2.03 | -1.78 / -2.05 | +1.37 +1.86 +0.73 -0.35 -0.35 |

| BANKNIFTY | hold 1 | hold 2 | hold 3 | hold 5 | hold E | 2023 on, net (hold 1..E) |
|---|---|---|---|---|---|---|
| straddle always | +1.97 / -4.95 | +1.60 / -1.93 | +0.58 / -1.82 | +0.55 / -0.91 | -6.93 / -7.19 | -1.64 +0.19 +0.53 -0.19 -2.99 |
| strangle always | +1.94 / -1.03 | +0.95 / -0.55 | +0.26 / -0.76 | +1.52 / +0.91 | -5.07 / -5.17 | -0.47 -0.05 +0.37 +0.31 -3.16 |
| put always | +3.21 / -0.24 | +1.70 / -0.05 | +2.46 / +1.26 | +3.86 / +3.14 | -1.23 / -1.36 | -0.21 -0.90 +0.79 +0.99 -0.72 |
| call always | -1.24 / -4.71 | -0.09 / -1.88 | -1.88 / -3.09 | -3.31 / -4.05 | -5.69 / -5.82 | -1.44 +1.09 -0.26 -1.18 -2.27 |

Best 10 by holdout net:

| index | hold | rule | trades | gross | costs | net | 2023 on | worst | max DD | t | Holm p | DSR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NIFTY | 3 | P5 leg | 815 | +4.88 | +0.68 | +4.20 | +5.38 | -74,004 | -279,661 | 2.82 | 0.70 | 0.04 |
| BANKNIFTY | E | O3 leg | 94 | +4.53 | +0.13 | +4.40 | +4.46 | -290,932 | -411,330 | 2.25 | 1.00 | 0.02 |
| BANKNIFTY | E | O4 leg | 94 | +2.97 | +0.13 | +2.84 | +4.41 | -290,932 | -339,527 | 1.97 | 1.00 | 0.01 |
| BANKNIFTY | 5 | P4 leg | 411 | +5.80 | +0.71 | +5.08 | +3.81 | -116,927 | -310,392 | 1.84 | 1.00 | 0.06 |
| NIFTY | 2 | T2 leg | 1123 | +4.07 | +0.99 | +3.08 | +3.78 | -52,911 | -242,954 | 2.35 | 1.00 | 0.04 |
| BANKNIFTY | 5 | O2 leg | 408 | +1.35 | +0.71 | +0.63 | +3.73 | -116,256 | -380,660 | 1.72 | 1.00 | 0.00 |
| BANKNIFTY | 2 | O2 leg | 986 | +4.51 | +1.74 | +2.78 | +3.71 | -56,777 | -225,684 | 2.04 | 1.00 | 0.02 |
| NIFTY | 3 | straddle skip A0 | 645 | +5.33 | +0.98 | +4.35 | +3.30 | -48,501 | -117,602 | 1.90 | 1.00 | 0.08 |
| BANKNIFTY | 3 | O2 leg | 673 | +3.22 | +1.18 | +2.04 | +3.26 | -93,887 | -354,132 | 1.69 | 1.00 | 0.01 |
| NIFTY | 2 | P3 leg | 1123 | +4.54 | +0.97 | +3.57 | +3.20 | -52,911 | -197,591 | 1.72 | 1.00 | 0.07 |

Does OI help? Smallest p first (holdout net per trade minus the plain rule):

| index | hold | rule | vs plain, Rs/trade | Welch t | p | Holm p |
|---|---|---|---|---|---|---|
| NIFTY | 3 | P5 leg | +1,144 | 1.96 | 0.050 | 1.00 |
| BANKNIFTY | E | O3 leg | +12,954 | 1.92 | 0.056 | 1.00 |
| BANKNIFTY | E | O4 leg | +12,830 | 1.86 | 0.066 | 1.00 |
| BANKNIFTY | 2 | strangle short covering | +600 | 1.71 | 0.088 | 1.00 |
| BANKNIFTY | 1 | F1 leg | -693 | -1.67 | 0.096 | 1.00 |
| NIFTY | 2 | F1 leg | -1,040 | -1.63 | 0.104 | 1.00 |
| BANKNIFTY | 3 | straddle long build-up | -2,029 | -1.59 | 0.114 | 1.00 |
| BANKNIFTY | 2 | straddle short covering | +927 | 1.58 | 0.116 | 1.00 |

## Variant B (added after run A): strikes picked at the open of t+1

Sell every day: gross / net, Rs lakh per lot, 2019-02 .. 2026-12. Hold = sessions counted from the entry session; E = to expiry.

| NIFTY | hold 1 | hold 2 | hold 3 | hold 5 | hold E | 2023 on, net (hold 1..E) |
|---|---|---|---|---|---|---|
| straddle always | +11.71 / +8.21 | +8.72 / +6.79 | +6.59 / +5.26 | +4.19 / +3.65 | +4.16 / +3.63 | +5.47 +4.54 +3.70 +1.63 +1.63 |
| strangle always | +8.43 / +6.16 | +6.11 / +4.89 | +5.77 / +4.95 | +2.68 / +2.40 | +2.67 / +2.39 | +3.08 +2.55 +2.73 +0.91 +0.91 |
| put always | +3.92 / +2.18 | +3.53 / +2.58 | +4.62 / +3.96 | +3.76 / +3.50 | +3.76 / +3.50 | +1.13 +0.79 +1.64 +0.46 +0.46 |
| call always | +7.79 / +6.03 | +5.19 / +4.22 | +1.98 / +1.30 | +0.42 / +0.15 | +0.40 / +0.13 | +4.35 +3.75 +2.06 +1.17 +1.17 |

| BANKNIFTY | hold 1 | hold 2 | hold 3 | hold 5 | hold E | 2023 on, net (hold 1..E) |
|---|---|---|---|---|---|---|
| straddle always | +11.36 / +4.48 | +6.61 / +3.10 | +4.00 / +1.61 | +3.87 / +2.42 | -5.70 / -5.96 | +3.06 +2.19 +3.52 +1.56 -3.35 |
| strangle always | +4.41 / +1.65 | +2.24 / +0.81 | +0.79 / -0.17 | +2.22 / +1.63 | -5.71 / -5.80 | +1.43 +1.41 +1.62 +1.11 -3.21 |
| put always | +7.01 / +3.75 | +3.59 / +1.93 | +4.02 / +2.90 | +5.49 / +4.83 | -0.57 / -0.69 | +1.95 -0.03 +2.10 +2.00 -1.01 |
| call always | +4.35 / +0.72 | +2.61 / +0.75 | -0.08 / -1.35 | -1.45 / -2.24 | -4.79 / -4.93 | +1.11 +2.22 +1.42 -0.44 -2.34 |

Best 10 by holdout net:

| index | hold | rule | trades | gross | costs | net | 2023 on | worst | max DD | t | Holm p | DSR |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| NIFTY | 3 | P5 leg | 814 | +6.78 | +0.66 | +6.12 | +6.56 | -71,418 | -250,671 | 3.66 | 0.04 | 0.02 |
| NIFTY | 2 | T2 leg | 1123 | +7.45 | +0.96 | +6.48 | +5.58 | -50,689 | -138,260 | 3.45 | 0.08 | 0.08 |
| NIFTY | 1 | straddle always | 1938 | +11.71 | +3.50 | +8.21 | +5.47 | -67,036 | -111,984 | 3.94 | 0.01 | 0.41 |
| NIFTY | 3 | straddle skip A0 | 645 | +9.80 | +0.96 | +8.84 | +5.28 | -45,758 | -101,798 | 3.49 | 0.07 | 0.42 |
| BANKNIFTY | 1 | O2 leg | 1916 | +8.77 | +3.43 | +5.34 | +5.27 | -61,742 | -177,304 | 2.86 | 0.57 | 0.01 |
| NIFTY | 2 | P3 leg | 1123 | +7.68 | +0.96 | +6.72 | +5.05 | -50,689 | -177,288 | 2.72 | 0.87 | 0.10 |
| BANKNIFTY | 3 | O2 leg | 671 | +5.70 | +1.18 | +4.52 | +4.92 | -93,887 | -301,802 | 2.39 | 1.00 | 0.00 |
| BANKNIFTY | 5 | O2 leg | 407 | +4.42 | +0.72 | +3.70 | +4.88 | -107,713 | -284,182 | 2.31 | 1.00 | 0.00 |
| BANKNIFTY | 2 | O2 leg | 983 | +6.08 | +1.74 | +4.34 | +4.82 | -56,247 | -191,281 | 2.56 | 1.00 | 0.00 |
| NIFTY | 2 | straddle skip A0 | 810 | +7.05 | +1.30 | +5.76 | +4.57 | -46,293 | -109,512 | 2.98 | 0.40 | 0.09 |

Does OI help? Smallest p first (holdout net per trade minus the plain rule):

| index | hold | rule | vs plain, Rs/trade | Welch t | p | Holm p |
|---|---|---|---|---|---|---|
| NIFTY | 3 | P5 leg | +1,149 | 2.02 | 0.044 | 1.00 |
| BANKNIFTY | E | O3 leg | +12,774 | 1.95 | 0.053 | 1.00 |
| BANKNIFTY | 1 | F1 leg | -813 | -1.92 | 0.055 | 1.00 |
| BANKNIFTY | E | O4 leg | +12,721 | 1.92 | 0.057 | 1.00 |
| NIFTY | 2 | F1 leg | -1,281 | -1.84 | 0.066 | 1.00 |
| NIFTY | 1 | F1 leg | -566 | -1.77 | 0.077 | 1.00 |
| BANKNIFTY | E | F1 leg | +11,214 | 1.65 | 0.102 | 1.00 |
| BANKNIFTY | 3 | straddle long build-up | -1,574 | -1.57 | 0.118 | 1.00 |

Notes: NSE re-dates listed expiries now and then (holidays; the 2023-25 weekday changes); option_paths.py follows the contract under its new date. NSE's archive has no F&O file for 2021-03-30 or the weekend special sessions, so those days are skipped. For NIFTY, hold 5 and E are nearly the same: the weekly expiry usually comes within 5 sessions. Costs at 2x slippage are in the trials file (net_2x_slip).

Every trial: results/timeframes_trials.csv. Every trade: altair-data research/oi/study/timeframes_trades.csv.gz. Simulator > Backtest > oi_options runs any rule.
